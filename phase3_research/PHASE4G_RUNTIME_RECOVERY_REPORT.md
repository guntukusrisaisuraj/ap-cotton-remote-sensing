# Phase 4G — Local Python Runtime Recovery

**Status: RECOVERED.** The configured virtual environment was present and healthy. Phase 4F failed because its diagnostic used the global Windows Python app alias instead of the project's venv interpreter. No environment rebuild or dependency installation was needed.

## Root cause

`D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv` exists and contains a working Python interpreter. Phase 4F checked for `.venv` under `D:\AgriFieldNet_Project` and invoked `python`/`py` through the global Windows command aliases. Those commands failed at the system level before Python could start. The failure was an incorrect interpreter selection/path, not a broken venv, missing Requests package, or incorrect project working directory.

Use this explicit interpreter for project commands:

```powershell
& 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe' ...
```

The executable resolves its base interpreter from `C:\Users\User\AppData\Local\Python\pythoncore-3.12-64\python.exe`.

## Runtime and dependencies

- Venv: `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv` — present.
- Interpreter: `D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe`.
- Python version: **3.12.10**, 64-bit.
- Requests: **2.34.2**, imports from this venv's `Lib\site-packages`.
- Acquisition/regression dependencies verified: NumPy 2.5.4, Rasterio 1.5.2, Requests 2.34.2, joblib 1.6.0, scikit-learn 1.9.1, and pandas 3.1.0.
- `python -m pip check`: **No broken requirements found.**
- The neighboring `experimental_sentinel2_detection\requirements.txt` also lists `geopandas`, `shapely`, and `pytest`; these are not installed in this venv. They are not needed by the acquisition helper or the unittest suites run below. There is no separate `phase3_research` requirements file. No requirements file or installed package was changed.

## Offline tests

Ran from `phase3_research` using the explicit venv interpreter:

```powershell
& 'D:\AgriFieldNet_Project\Crop_Datasets\Cotton\fast_training\.venv\Scripts\python.exe' -m unittest discover -s tests -v
```

**33 tests passed** in 2.068 seconds. This includes the Phase 4D.1 CLI and ledger regressions, Phase 4C decoder and metered transport coverage, acquisition transport tests, and Phase 3 regressions. No test made a public request or downloaded imagery.

## Ledger validation

Validated through the acquisition helper's `read_ledger` with the expected default cap:

- Path: `phase3_research\unused\byte_ledger.json`
- Schema: `phase4_byte_ledger_v1`
- Limit: **2,147,483,648 bytes (2 GiB)**
- Accepted bytes: **0**
- Entries: **0**

Ledger validation passed. No acquisition run was started.

## Protection and outcome

- No network requests, Earth Search tests, imagery downloads, scene selection or acquisition occurred.
- HTTP transport, retries, TLS settings, scene limit and byte cap were not changed.
- No model, database, candidate ID, historical raster, dashboard, or requirements file was modified.
- Phase 4F **can now be attempted** in a separately authorized step by invoking Python through the explicit venv path above. This report does not execute Phase 4F or establish Earth Search reachability.

