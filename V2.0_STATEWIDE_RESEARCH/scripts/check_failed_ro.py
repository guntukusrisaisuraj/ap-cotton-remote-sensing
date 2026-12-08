import collections, csv, pathlib, sqlite3
ROOT = pathlib.Path(r"D:\AgriFieldNet_Project\Crop_Datasets\Cotton\ap_cotton_master_system\V2.0_STATEWIDE_RESEARCH")
man = {(r["cell_id"], r["seasonal_window"]): (r["wave_id"], r["seasonal_window"]) for r in csv.DictReader((ROOT / "data/task376_statewide_master_acquisition/MASTER_STATEWIDE_ACQUISITION_MANIFEST.csv").open())}
c = sqlite3.connect(f"file:{ROOT / 'data/task375_wave1_acquisition/task375_wave1_queue.sqlite'}?mode=ro", uri=True)
rows = c.execute("SELECT cell_id, window, attempt_count, reserved_bytes, last_error FROM queue_jobs WHERE status='FAILED'").fetchall()
w3_tot = c.execute("SELECT status, COUNT(*) FROM queue_jobs WHERE window='W3' GROUP BY status").fetchall()
c.close()
by_ws = collections.Counter(man.get((r[0], r[1]), ("UNK", r[1])) for r in rows)
by_err = collections.Counter((r[4] or "")[:100] for r in rows)
by_att = collections.Counter(r[2] for r in rows)
leaked = sum(r[3] for r in rows)
rdir = ROOT / "data/task376_statewide_master_acquisition/rasters"
tmps = len(list(rdir.rglob("*.tmp")))
print("TOTAL_FAILED:", len(rows))
print("BY_WAVE_SEASON:", dict(by_ws))
print("BY_ATTEMPTS:", dict(by_att))
print("LEAKED_RESERVED_BYTES:", leaked, "TMP_FILES:", tmps)
print("W3_STATUS:", dict(w3_tot))
print("TOP_ERRORS:", by_err.most_common(10))
