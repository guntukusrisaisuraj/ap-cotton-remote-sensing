"""Optional Sentinel download script — DISABLED BY DEFAULT."""
ENABLE_DOWNLOAD = False
if not ENABLE_DOWNLOAD:
    raise SystemExit('Download disabled by default. Set ENABLE_DOWNLOAD = True after reviewing scene_availability_manifest.csv.')
