🇵🇹 [Português](REPRODUCAO.md) | 🇬🇧 **English**

# Reproducing the project from scratch

This guide lists **every** data file, where it comes from, its license, and the exact order of commands to get the app running with current data.

## 0. Which data are needed (summary)

To reproduce the project **fully** (map with current fires, probabilities, MCE and validation) you need this data. None of it ships in the repository: it is obtained with the scripts or manually.

| Group | Data | Needed for | How to obtain | Account/key |
|---|---|---|---|---|
| **Required** | FIRMS fires, last 10 days | Map and everything else | Stage 1, automatic | `FIRMS_MAP_KEY` (free) |
| **Required** | UCDP GED + Candidate events | Recent conflict, validation label | Stage 2, automatic | `UCDP_ACCESS_TOKEN` (free, by email) |
| **Required** | GHS BUILT-S and POP rasters (~8 GB) | Urban and population density (stage 4 fails without them) | Stage 3, automatic | No |
| **Required** | WRI power plants | Infrastructure factor | Stage 3, automatic | No |
| **Required** | geoBoundaries boundaries | Oblast of each fire | Automatic | No |
| **Required for the MCE** | Airports, railways, ports (HOTOSM) | MCE infrastructure factors (0 without them) | **Manual** from HDX | No |
| Recommended | FIRMS baseline 2019–2021 | Separate industry and seasonal burning | Stage 1, automatic (first run) | `FIRMS_MAP_KEY` |
| Recommended | GDELT news, 30 days | Model feature | Stage 2, automatic | No |
| Recommended | OCHA raion boundaries | Service access by raion | Stage 4, automatic | No |
| Validation/recalibration only | FIRMS archive 2022–2025 + GDELT ~690 days | `validate_signature.py` | Automatic | `FIRMS_MAP_KEY` |
| Already included | AQLITY, service access (HeiGIT), calibrated model, MCE levels | Humanitarian tab, priority, probabilities | In the repository | — |
| Optional | ACLED (HDX xlsx or API) | ACLED module, off by default | Manual; see [ACLED_EN.md](ACLED_EN.md) | Institutional account for the API |
| Optional | LLM key (Anthropic/OpenAI/HF) | Natural-language questions | — | Paid/free key |

**Minimum to just open the app**: nothing. The repository ships a **demo sample** (34 fires from 10–19/12/2026, no ACLED), so the map, probabilities and MCE work straight away; the humanitarian tab uses the included data.
**Minimum to see current fires with probabilities**: both keys (FIRMS and UCDP), ~9 GB of disk and the 3 HOTOSM GeoJSON files; then `run_pipeline.py`.

## 1. Requirements

| Item | Version / note |
|---|---|
| Python | **3.11** (tested with 3.11 on Windows 11) |
| Packages | `requirements.txt` (required); `requirements-optional.txt` (smolagents/LiteLLM agent and GTWR) |
| Disk | ~10 GB free on the first run (GHS rasters ~8 GB + caches ~200 MB) |
| Network | HTTPS access to firms.modaps.eosdis.nasa.gov, ucdpapi.pcr.uu.se, data.gdeltproject.org, data.humdata.org, geoboundaries.org, github.com, jeodpp.jrc.ec.europa.eu, wri-dataportal-prod.s3.amazonaws.com |
| Keys | `FIRMS_MAP_KEY` and `UCDP_ACCESS_TOKEN` in `pipeline/.env` (see README, "Keys and credentials") |
| Email | An **email address of your own** to request the keys: FIRMS sends the key by email; the UCDP token is requested by email (days); ACLED (optional) requires an account with an email, institutional for the API |

## 2. All data files

Paths relative to the project root. "Redistributable" says whether the file may be published in a public repository.

| File in `data/` | Source | Link | License / terms ([details](DATA_AND_LICENSES.md)) | Redistributable | Account/key | Required | How to obtain | Size | Period |
|---|---|---|---|---|---|---|---|---|---|
| `FIRMS_UKR.csv` | NASA FIRMS (VIIRS NOAA-20, NOAA-21, SNPP; MODIS) NRT | https://firms.modaps.eosdis.nasa.gov/api/area/ | Public domain / CC0 (HDX), acknowledgement requested | Yes | `FIRMS_MAP_KEY` | Yes | Stage 1 (`01_download_firms.py`) | ~5–500 KB | Last 10 days (`firms_days`) |
| `firms_baseline_cells.parquet` | NASA FIRMS VIIRS SNPP SP archive | same | same | Yes | `FIRMS_MAP_KEY` | Recommended | Stage 1 (`01b_firms_baseline.py`, first run only) | ~0.8 MB (raw cache ~16 MB) | 2019-01-01 to 2021-12-31 |
| `UCDP_Ukraine_2022_Plus.csv` | UCDP GED 26.1 + monthly Candidate | https://ucdp.uu.se/apidocs/ | CC BY 4.0 | Yes | `UCDP_ACCESS_TOKEN` | Yes | Stage 2 (`02_download_ucdp.py`) | ~4 MB | 2022-01-01 to ~7 weeks ago |
| `GDELT_Ukraine_Attacks.csv` | GDELT 1.0 Events | http://data.gdeltproject.org/events/index.html | Free use, cite The GDELT Project | Yes | No | Recommended (used by the model) | Stage 2 (`02c_download_gdelt.py`) | ~1 MB | Last 30 days (`gdelt_days`) |
| `GHS_BUILT_S_E2030_GLOBE_R2023A_54009_100_V1_0.tif` | JRC GHSL | `GHS_BUILT_ZIP_URL` in `.env.example` | Reuse with acknowledgement (© EU) | Yes (but large) | No | **Yes** (stage 4) | Stage 3 (zip download) or copied into `data/` or `data/_external/` | ~2 GB | Epoch 2030 (projection) |
| `GHS_POP_E2030_GLOBE_R2023A_54009_100_V1_0.tif` | JRC GHSL | `GHS_POP_ZIP_URL` | Reuse with acknowledgement (© EU) | Yes (large) | No | **Yes** (stage 4) | same | ~6.6 GB | Epoch 2030 |
| `ukraine_power_plants.parquet` | WRI Global Power Plant Database v1.3 | https://datasets.wri.org/dataset/globalpowerplantdatabase | CC BY 4.0 | Yes | No | Yes | Stage 3 (zip in `POWER_PLANTS_ZIP_URL`) → stage 4 filters Ukraine | ~30 KB | 2021 |
| `hotosm_ukr_airports_points_geojson.geojson` | HOTOSM / OpenStreetMap | https://data.humdata.org/dataset/hotosm_ukr_airports | ODbL | Yes (with OSM attribution) | No | Yes (MCE) | **Manual**: download the GeoJSON from HDX, extract and save with this name; or point `HOTOSM_AIRPORTS_URL` at the `.geojson` | ~1 MB | Current |
| `hotosm_ukr_railways_lines_geojson.geojson` | HOTOSM / OSM | https://data.humdata.org/dataset/hotosm_ukr_railways | ODbL | Yes | No | Yes (MCE) | same (`HOTOSM_RAILWAYS_URL`) | ~35 MB | Current |
| `hotosm_ukr_sea_ports_points_geojson.geojson` | HOTOSM / OSM | https://data.humdata.org/dataset/hotosm_ukr_sea_ports | ODbL | Yes | No | Yes (MCE) | same (`HOTOSM_PORTS_URL`) | ~90 KB | Current |
| `_downloads/geoboundaries/*` | geoBoundaries ADM0/1/2 UKR | https://www.geoboundaries.org/ | ADM0/ADM1: ODbL (OSM source); ADM2: public domain | Yes | No | Yes | Automatic (stage 1 and validation) | ~5 MB | — |
| `reference/ukr_adm2_ocha.geojson` | OCHA COD-AB Ukraine (2020 raions) | https://data.humdata.org/dataset/cod-ab-ukr | CC BY-IGO 3.0 | Yes | No | Recommended | Automatic (stage 4, `raion_context.py`) | ~1.8 MB (raw zip ~37 MB) | 2020 division |
| `ukraine_hrp_political_violence_events_and_fatalities_by_month-year_as-of-*.xlsx` | ACLED via HDX | https://data.humdata.org/dataset/ukraine-acled-conflict-data | ACLED terms: **do not redistribute** | **No** | No (public download on HDX) | Optional (context only; in the model only with the ACLED module on and ACLED permission; see [ACLED_EN.md](ACLED_EN.md)) | **Manual**: download from HDX into `data/` | ~0.65 MB | 2018 → ~1 week ago |
| `ukraine_hrp_civilian_targeting_events_and_fatalities_by_month-year_as-of-*.xlsx` | ACLED via HDX | same | same | **No** | No | Optional | **Manual** | ~0.64 MB | same |
| `ukraine_hrp_demonstration_events_by_month-year_as-of-*.xlsx` | ACLED via HDX | same | same | **No** | No | Optional (Risk Agent) | **Manual** | ~0.59 MB | same |
| `ukraine_acled_monthly.parquet` | the 3 xlsx above | — | derived from ACLED | **No** | — | Optional | Stage 4 | ~50 KB | same |
| `ACLED_Ukraine_Remote_Violence.csv` | ACLED API | https://acleddata.com/ | ACLED terms | **No** | `ACLED_EMAIL`/`ACLED_PASSWORD`, **institutional** account | Optional | `02b_download_acled.py` manually | — | 2022 → today |
| `aqlity_dataset-082024_022025.xlsx` | AQLITY Frontline Monitoring via HDX | https://data.humdata.org/dataset/ukraine | CC BY-IGO | Yes (**included**) | No | Optional (Humanitarian tab) | Included | ~0.3 MB | 08/2024–02/2025 |
| `reference/UKR_ADM2_access.csv` | HeiGIT Accessibility Indicators via HDX (the hospitals, primary care and education `*_wide.csv` files joined per raion) | https://data.humdata.org/dataset/ukraine-accessibility-indicators | CC BY-SA | Yes (**included**) | No | Optional (final priority) | Included | ~11 KB | — |
| `ukraine_analytics_osint.parquet`, `oblast_summary_osint.parquet` | generated (demo sample included) | — | CC BY-SA 4.0 (sample) | Yes (**sample included**, no ACLED) | — | Yes (app) | Stage 4 | <100 KB | — |
| `ukraine_mce_results_v3.parquet` / `_v5.parquet` | generated | — | — | — | — | Yes (cache) | Stage 5 / app | <100 KB | — |
| `signature_calibration.json` | generated | — | MIT | Yes (**included**) | — | Recommended | `validate_signature.py` | ~5 KB | 2022–2025 validation |
| `mce_levels.json` | generated | — | MIT | Yes (**included**) | — | Recommended | `calibrate_mce_levels.py` | ~1 KB | same |
| `validation_events.parquet` + `_downloads/firms_validation`, `_downloads/gdelt` | generated | — | — | — | `FIRMS_MAP_KEY` | Validation only | `validate_signature.py` | ~17 MB + ~30 MB | 48 windows 2022–2025 |
| Explosive-weapons attacks / attacks on health care | Insecurity Insight; WHO SSA (via HDX) | see [DECISIONS.md](DECISIONS.md) | CC BY-SA / CC BY | Yes | No | **Not used** (no exact coordinates) | — | — | — |

Where the large files live: `pipeline/config.json` → `source_root` and `legacy_data_dir` (default `data/_external`). Stage 3 looks there for the zips/rasters before downloading.

## 3. Step by step, from zero to the app

```powershell
# 1. Code and dependencies
git clone https://github.com/RCCMenezes/ukraine-osint-thermal-monitor.git
cd ukraine-osint-thermal-monitor
py -3.11 -m pip install -r requirements.txt

# 2. Keys
copy pipeline\.env.example pipeline\.env
notepad pipeline\.env          # fill in FIRMS_MAP_KEY and UCDP_ACCESS_TOKEN

# 3. Manual data
#    - 3 HOTOSM GeoJSON files (airports, railways, ports) -> data\ with the names in the table
#    - (optional) 3 ACLED xlsx from HDX -> data\

# 4. Full pipeline (stages 1–5)
py -3.11 pipeline\run_pipeline.py

# 5. Validation, model calibration and MCE levels
py -3.11 pipeline\validate_signature.py
py -3.11 pipeline\calibrate_mce_levels.py

# 6. Tests
py -3.11 -m pytest -q

# 7. App
py -3.11 app.py                # or double-click iniciar_app.bat
```

Steps 4–5 are what `atualizar_dados.bat` does.

If you already have `signature_calibration.json` and `mce_levels.json` (shipped in the repository), step 5 is optional: the app uses the included calibration. The included model uses GDELT and does **not** use ACLED. If you turn on the ACLED module (`"use_acled": true` in `pipeline/config.json` or `USE_ACLED=1` in `.env`; only with ACLED permission for model use, see [ACLED_EN.md](ACLED_EN.md)), run step 5 to recalibrate.

## 4. Expected times

| Step | First run | Later runs |
|---|---|---|
| Stage 1 – FIRMS 10 days, 4 satellites | ~1 min | ~1 min |
| Stage 1 – 2019–2021 baseline (~220 requests) | 15–30 min | skipped (seconds) |
| Stage 2 – UCDP (GED + Candidate) | 3–10 min | 3–10 min |
| Stage 2 – GDELT 30 days | ~1 min | seconds (cache) |
| Stage 3 – GHS (~8 GB), power plants, HOTOSM | 20–90 min (network) | seconds |
| Stage 4 – enrichment | 1–2 min | 1–2 min |
| Stage 5 – MCE | <1 min | <1 min |
| Validation (FIRMS archive for 48 windows + GDELT ~690 days) | 40–70 min | 15–30 min |
| MCE levels | 2–5 min | 2–5 min |
| App start-up | 5–15 s | 5–15 s |

## 5. What happens if a file is missing

| Missing | Effect |
|---|---|
| `pipeline/.env` / FIRMS or UCDP keys | The pipeline stops with a clear message at that stage. The app opens with existing data. |
| `FIRMS_UKR.csv` | Stage 4 fails; no new fires. |
| `firms_baseline_cells.parquet` | No "permanent emitter"/"seasonal burning" classes; the model loses its pre-war features (less reliable probabilities). |
| `UCDP_Ukraine_2022_Plus.csv` | Stage 4 fails. |
| `GDELT_Ukraine_Attacks.csv` | No weak confirmation; the model sees "no news" and underestimates. |
| GHS rasters | **Stage 4 fails** (urban/population density are required). |
| `ukraine_power_plants.parquet` | Stage 4 fails (stage 3 recreates it). |
| `hotosm_*.geojson` | The MCE treats distances as infinite (infrastructure factors = 0). |
| OCHA boundaries (no network) | Raion context switched off with a warning; no service-access data. |
| ACLED xlsx | Risk Agent without ACLED context; the evidence shows no raion ACLED events. The published model does not depend on them. |
| `aqlity_*.xlsx` | The Humanitarian tab shows a notice; vulnerability comes only from service access. |
| `UKR_ADM2_access.csv` | Vulnerability from AQLITY only. |
| `ukraine_analytics_osint.parquet` | App opens without fires (empty map). |
| `signature_calibration.json` | Heuristic score, no calibrated probability; the MCE falls back to UCDP distance. |
| `mce_levels.json` | Levels with the old 0.4/0.7 thresholds. |
| Agent keys | Deterministic engine (no free natural language). |

## 6. Checking that the reproduction worked

1. `py -3.11 -m pytest -q` → **30 passed**.
2. The end of stage 4 prints something like `Analytics: N eventos preparados; ...` and stage 5 `MCE: N eventos; faixa 0.0x–0.6x`.
3. `validate_signature.py` prints, and writes to `docs/VALIDACAO_SIGNATURE.md`, figures close to:
   - ~170,000 fires; base rate ~19%;
   - test AUC (last year) **~0.895** (without ACLED); old rule ~0.82;
   - "Com GDELT" with a higher AUC than "Sem GDELT".
   Values change slightly as UCDP is updated.
4. `calibrate_mce_levels.py` writes thresholds near Medium ~0.18 and High ~0.23, with High ~59% confirmed on the test year.
5. App at http://127.0.0.1:8090: the 📊 Validação tab shows the calibration chart; in Signature mode the 🎯/🏭/🌾 classes appear.
