"""Download recovery interface and offline adapter for AP Cotton Detection System V2.0.

Clearly separates:
1. `DownloadAdapter`: Abstract interface for recovering exported tile products (10m and 20m).
2. `OfflineLocalFixtureRecoveryAdapter`: Strictly offline implementation that accepts an existing
   local staging/source file, copies into a `.part` temporary file in the destination directory,
   verifies completion, validates the raster via `validate_raster_product`, computes SHA-256,
   and atomically moves it to the final destination path. Never claims to be a live Google Drive download.
3. `GoogleDriveAuthenticatedAdapterStub`: Explicit boundary for future live Google Drive API
   downloads in an external user-authenticated session; raises or returns `BLOCKED` inside the
   offline sandbox without attempting any network connections.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Dict, Optional

from shapely.geometry.base import BaseGeometry

from config.settings import BandGroupConfig
from processing.raster.raster_validator import (
    compute_file_sha256,
    validate_raster_product,
)


class DownloadAdapter(ABC):
    """Abstract interface for recovering exported Sentinel-2 GeoTIFF products."""

    @abstractmethod
    def is_network_enabled(self) -> bool:
        """Return True only if live network downloads are enabled."""

    @abstractmethod
    def recover_product(
        self,
        tile_id: str,
        product_key: str,
        expected_filename: str,
        destination_dir: Path | str,
        tile_geom: BaseGeometry,
        tile_crs: str = "EPSG:4326",
        expected_crs: str = "EPSG:32644",
        band_config: Optional[BandGroupConfig] = None,
        expected_width_px: Optional[int] = None,
        expected_height_px: Optional[int] = None,
        expected_crs_transform: Optional[Sequence[float]] = None,
    ) -> Dict[str, Any]:
        """Recover, validate, and atomically stage a single tile product ('10m' or '20m')."""


class OfflineLocalFixtureRecoveryAdapter(DownloadAdapter):
    """Offline-only recovery adapter that stages from a local source directory or file mapping.

    Explicitly reports `source_type='LOCAL_OFFLINE_STAGE'` so it is never confused with a live
    Google Drive API download.
    """

    def __init__(
        self,
        staging_dir: Optional[Path | str] = None,
        explicit_file_map: Optional[Dict[str, Path | str]] = None,
    ) -> None:
        self.staging_dir = Path(staging_dir).resolve() if staging_dir else None
        self.explicit_file_map = {k: Path(v).resolve() for k, v in (explicit_file_map or {}).items()}

    def is_network_enabled(self) -> bool:
        return False

    def _resolve_source_file(self, tile_id: str, product_key: str, expected_filename: str) -> Optional[Path]:
        lookup_keys = [f"{tile_id}:{product_key}", expected_filename, tile_id]
        for key in lookup_keys:
            if key in self.explicit_file_map:
                candidate = self.explicit_file_map[key]
                if candidate.is_file():
                    return candidate
        if self.staging_dir and self.staging_dir.is_dir():
            candidate = self.staging_dir / expected_filename
            if candidate.is_file():
                return candidate
        return None

    def recover_product(
        self,
        tile_id: str,
        product_key: str,
        expected_filename: str,
        destination_dir: Path | str,
        tile_geom: BaseGeometry,
        tile_crs: str = "EPSG:4326",
        expected_crs: str = "EPSG:32644",
        band_config: Optional[BandGroupConfig] = None,
        expected_width_px: Optional[int] = None,
        expected_height_px: Optional[int] = None,
        expected_crs_transform: Optional[Sequence[float]] = None,
    ) -> Dict[str, Any]:
        dest_dir = Path(destination_dir).resolve()
        dest_dir.mkdir(parents=True, exist_ok=True)
        final_path = dest_dir / expected_filename

        src_file = self._resolve_source_file(tile_id, product_key, expected_filename)
        if src_file is None:
            return {
                "tile_id": tile_id,
                "product_key": product_key,
                "source_type": "LOCAL_OFFLINE_STAGE",
                "live_drive_download": False,
                "status": "BLOCKED",
                "download_status": "BLOCKED",
                "validation_status": "BLOCKED",
                "local_path": None,
                "file_size_bytes": None,
                "sha256": None,
                "validation": None,
                "error": f"No local staged file found for {expected_filename}",
            }

        # Copy into temporary file first, flush, verify size, validate, and atomically move
        fd, tmp_name = tempfile.mkstemp(prefix=f"{expected_filename}.", suffix=".part", dir=dest_dir)
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            shutil.copyfile(src_file, tmp_path)
            expected_size = src_file.stat().st_size
            actual_size = tmp_path.stat().st_size
            if actual_size != expected_size or actual_size <= 0:
                raise IOError(f"Incomplete copy: expected {expected_size} bytes, got {actual_size} bytes")

            validation = validate_raster_product(
                raster_path=tmp_path,
                product_key=product_key,
                tile_geom=tile_geom,
                tile_crs=tile_crs,
                expected_crs=expected_crs,
                band_config=band_config,
                expected_width_px=expected_width_px,
                expected_height_px=expected_height_px,
                expected_crs_transform=expected_crs_transform,
            )
            if not validation["passed"]:
                return {
                    "tile_id": tile_id,
                    "product_key": product_key,
                    "source_type": "LOCAL_OFFLINE_STAGE",
                    "live_drive_download": False,
                    "status": "FAILED",
                    "download_status": "DOWNLOADED",
                    "validation_status": "FAILED",
                    "local_path": None,
                    "file_size_bytes": actual_size,
                    "sha256": validation.get("sha256"),
                    "validation": validation,
                    "error": "; ".join(validation.get("errors", [])),
                }

            os.replace(tmp_path, final_path)
            final_sha256 = compute_file_sha256(final_path)
            validation["raster_path"] = str(final_path)

            return {
                "tile_id": tile_id,
                "product_key": product_key,
                "source_type": "LOCAL_OFFLINE_STAGE",
                "live_drive_download": False,
                "status": "VALIDATED",
                "download_status": "DOWNLOADED",
                "validation_status": "VALIDATED",
                "local_path": str(final_path),
                "file_size_bytes": int(final_path.stat().st_size),
                "sha256": final_sha256,
                "validation": validation,
                "error": None,
            }
        finally:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass


class GoogleDriveAuthenticatedAdapterStub(DownloadAdapter):
    """Explicit adapter boundary for authenticated Google Drive downloads.

    In the offline sandbox, network requests are strictly prohibited. This adapter clearly
    reports `BLOCKED` and does not attempt any outbound connections or OAuth refreshes.
    """

    def __init__(self, drive_folder: str = "AP_Cotton_V2_Sentinel2_Exports") -> None:
        self.drive_folder = drive_folder

    def is_network_enabled(self) -> bool:
        return False

    def recover_product(
        self,
        tile_id: str,
        product_key: str,
        expected_filename: str,
        destination_dir: Path | str,
        tile_geom: BaseGeometry,
        tile_crs: str = "EPSG:4326",
        expected_crs: str = "EPSG:32644",
        band_config: Optional[BandGroupConfig] = None,
        expected_width_px: Optional[int] = None,
        expected_height_px: Optional[int] = None,
        expected_crs_transform: Optional[Sequence[float]] = None,
    ) -> Dict[str, Any]:
        return {
            "tile_id": tile_id,
            "product_key": product_key,
            "source_type": "GOOGLE_DRIVE_API_OFFLINE_BLOCKED",
            "live_drive_download": False,
            "status": "BLOCKED",
            "download_status": "BLOCKED",
            "validation_status": "BLOCKED",
            "local_path": None,
            "file_size_bytes": None,
            "sha256": None,
            "validation": None,
            "error": (
                f"Live Google Drive download for {expected_filename} (folder={self.drive_folder!r}) "
                "is blocked inside the offline sandbox. Run in an external authenticated session."
            ),
        }
