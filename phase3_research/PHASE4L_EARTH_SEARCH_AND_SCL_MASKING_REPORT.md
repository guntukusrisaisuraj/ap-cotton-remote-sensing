# Phase 4L — Earth Search Integration and SCL Masking

## Status

**Metadata discovery and SCL masking are implemented and pass offline tests. The implementation has not been live-tested. Phase 4D imagery acquisition remains blocked pending a compatible common-grid window plan and a separately authorized live discovery/acquisition run.** No network request, asset request, scene acquisition, or imagery download was made in Phase 4L.

The prior Phase 4D final audit says no Phase 4K success response/report exists in the project area. Accordingly, the Phase 4K success claim is not independently verified here. The implemented request follows the conservative Phase 4J request candidate that omits `sortby`; it must not be described as live-accepted by Earth Search.

## Implemented and tested offline

### Earth Search metadata discovery

Added `phase4_stac_discovery.py`, separate from the COG asset transport. It uses the Phase 4J request:

- `POST https://earth-search.aws.element84.com/v1/search`
- Collection `sentinel-2-l2a`
- AP bbox `[76.7, 12.6, 84.8, 19.2]`
- Date interval `2026-06-01T00:00:00Z/2026-11-04T23:59:59Z`
- `eo:cloud_cover < 30`, page limit 100, with no `sortby`
- Connect/read timeout `(10, 30)` seconds, TLS verification enabled, adapter retries disabled, redirects disabled

Discovery makes one metadata POST per execution. It validates the FeatureCollection, collection, unique safe scene IDs, item datetimes, cloud metadata, geographic bbox and polygon intersection, and HTTPS hrefs for required reflectance and SCL assets. It does not fetch item assets. Selection is deterministic and capped at 12. The local manifest is written atomically, refuses overwrite, and carries a content hash. Resume validation checks the saved query and scene metadata without repeating discovery. `attach_windows()` / `--windows-json` adds externally prepared integer source-window offsets without changing the acquisition byte ledger.

The acquisition runner validates a discovery manifest before initializing the run ledger and rejects a selected scene without explicit source pixel offsets. Existing capped metered range transport remains responsible for every COG window byte.

### SCL masking and inference propagation

Added `phase4_scene_processing.py` and recorded the existing feature-schema policy explicitly: retain SCL classes **4, 5, 6**; exclude all other classes, including cloud 8/9/10, shadow 3, cirrus, snow and nodata. Each reflectance band combines the SCL mask with its own source mask/nodata. Exact CRS, affine transform and dimensions must match; missing/invalid grids or mismatches raise an error and no resampling occurs.

Masked arrays feed all seven configured index calculations, temporal statistics, the AP feature matrix, and the existing RF inference helper. The existing RF helper uses only the saved model’s declared `B2`, `B3`, `B4`, `B8` features and passes valid pixels only. It writes separate preliminary classification/probability rasters with nodata masks and model SHA/provenance tags. The existing model is loaded for inference only; no training or artifact change occurs. Probabilities are explicitly marked uncalibrated and not AP validated. Per-band/per-scene records include valid/invalid/nodata counts, SCL class counts, cloud/shadow/cirrus statistics, percentages, CRS and grid metadata.

## Implemented but not live-tested

- The STAC endpoint, collection identifier, filtering behavior, asset keys and actual Earth Search response structure were not contacted or verified.
- Actual public COG headers, layouts, native grids, compression and asset href compatibility remain unverified.
- No real scene manifest, output raster, new temporal stack or new model prediction was produced.

## Remaining blocker

The existing pilot source audit shows native grid differences among bands: B2/B3/B4/B8 use 20 m grids while B5/B8A/B11/B12/SCL use 40 m grids in those saved windows. Current Phase 4L masking correctly rejects such mismatches. Standard Sentinel-2 L2A assets also have differing native resolutions, so a plain 64×64 source window across all assets will not automatically produce a common grid. An explicitly specified, scientifically accepted alignment/asset strategy is required before real scenes can pass strict grid validation. No resampling was added to work around this.

Discovery checks only metadata for TIFF/HTTPS asset presence; actual COG compatibility is still checked through the Phase 4C decoder and metered range path. Discovery reads one STAC page (up to 100 results); pagination and repeated-footprint optimization are not implemented. The metadata response itself is not charged to the imagery response-body ledger; the 2 GiB ledger still governs accepted COG range response-body bytes.

## Tests and protected state

- Phase 3/4 offline suite: **52 passed** (includes 12 Phase 4L mocked/local tests).
- The tests cover no-sort request construction, one-call mocked discovery, STAC filtering, geometry intersection, malformed responses/timeouts, no asset GET, scene cap, manifest hash/resume, configured SCL classes, nodata, strict grid rejection, index/temporal masks, actual existing RF inference on synthetic masked arrays, and inference output masks.
- Acquisition limit remains **12 scenes**; byte cap remains **2,147,483,648 bytes**.
- Persistent ledger `unused/byte_ledger.json`: schema valid, accepted bytes **0**, entries **0**, limit **2,147,483,648**.
- Protected model/database/raster/dashboard hashes are recorded in `prototype_v1/reports/PROTOTYPE_V1_PROTECTED_HASHES_BEFORE.json` and `...AFTER.json`; all 10 protected artifact hashes matched. The master dashboard was separately backed up before the intentional prototype integration.
- No public network request, scene download, or remote asset access occurred.

## Next separately authorized stage

Metadata-only discovery command (one request; do not run until the next stage is authorized):

```powershell
Set-Location 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\phase3_research'
& 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe' '.\phase4_stac_discovery.py' --output '.\outputs\phase4_stac_manifest.json' --limit 12
```

After a compatible common-grid plan and local source-window JSON are established, prepare a separate manifest:

```powershell
& 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe' '.\phase4_stac_discovery.py' --resume-manifest '.\outputs\phase4_stac_manifest.json' --windows-json '.\outputs\source_windows.json' --output '.\outputs\phase4_acquisition_manifest.json' --limit 12
```

Only once grid compatibility is resolved and acquisition is separately authorized, the capped runner command is:

```powershell
& 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe' '.\phase4_acquisition.py' --manifest '.\outputs\phase4_acquisition_manifest.json' --out '.\outputs\phase4_acquisition_run' --limit 12 --byte-cap 2147483648
```

The acquisition command is **not ready to execute yet** while the native-grid compatibility blocker remains.
