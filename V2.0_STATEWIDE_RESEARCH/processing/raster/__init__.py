"""Raster validation and download recovery package for AP Cotton V2.0."""
from .raster_validator import (
    RasterValidationError,
    compute_file_sha256,
    calculate_expected_dimensions,
    validate_raster_product,
    validate_tile_dual_products,
)
from .download_adapter import (
    DownloadAdapter,
    OfflineLocalFixtureRecoveryAdapter,
    GoogleDriveAuthenticatedAdapterStub,
)

__all__ = [
    "RasterValidationError",
    "compute_file_sha256",
    "calculate_expected_dimensions",
    "validate_raster_product",
    "validate_tile_dual_products",
    "DownloadAdapter",
    "OfflineLocalFixtureRecoveryAdapter",
    "GoogleDriveAuthenticatedAdapterStub",
]
