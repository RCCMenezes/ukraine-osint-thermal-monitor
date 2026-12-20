🇵🇹 [Português](DADOS_E_LICENCAS.md) | 🇬🇧 **English**

# Data and licenses

Licenses checked on 20/12/2026 on each source's official page or in the HDX metadata (shown in the "License" column). The **code** in this repository is under [MIT](../LICENSE); third-party data is **not**.

Rule followed: the repository only includes **small** files whose license allows redistribution; everything else is obtained with the pipeline scripts or manually (see [REPRODUCTION.md](REPRODUCTION.md)).

| Dataset | Source | License (where checked) | In the repo? | Why | How to get it | Citation required |
|---|---|---|---|---|---|---|
| VIIRS/MODIS fires (NRT and archive) | NASA FIRMS / LANCE | Public domain / no restrictions (CC0) — NASA FIRMS HDX metadata ([HDX](https://data.humdata.org/dataset/nasa-firms-active-fire-europe-viirs)); NASA open data policy | **No** | Changes daily; obtained with the free key | Stage 1 (`FIRMS_MAP_KEY`) | Acknowledgement requested by NASA ([FIRMS citation page](https://www.earthdata.nasa.gov/data/projects/lance#ed-firms-citation)) — see [ATRIBUICOES.md](../ATRIBUICOES.md) |
| UCDP GED + Candidate | Uppsala Conflict Data Program | **CC BY 4.0** ([ucdp.uu.se/downloads](https://ucdp.uu.se/downloads/): "free of charge and licensed under CC BY 4.0") | **No** | API needs a token; regenerable | Stage 2 (`UCDP_ACCESS_TOKEN`) | Yes: GED and Candidate publications |
| GDELT 1.0 Events | The GDELT Project | Free use and redistribution with citation ([gdeltproject.org/about](https://www.gdeltproject.org/about.html)) | **No** | Regenerable without a key | Stage 2 (`02c`) | Yes: "The GDELT Project" + link |
| ACLED by raion/month (HDX xlsx) and ACLED API | ACLED | **Own, restrictive terms** ([acleddata.com/terms-of-use](https://acleddata.com/terms-of-use/), EULA): no direct access to the data; derivatives only if "transformative" and not reverse-engineerable; **using the data to train/test AI/ML models requires written consent** | **No** (neither xlsx nor parquet files with ACLED columns) | ACLED terms | Manual, HDX ([dataset](https://data.humdata.org/dataset/ukraine-acled-conflict-data)); optional module, see [ACLED_EN.md](ACLED_EN.md) | Yes: "ACLED, accessed on <date>. www.acleddata.com." |
| GHSL BUILT-S and POP 2030, 100 m | European Commission, JRC | Reuse authorised with acknowledgement of the source, "© European Union, 1995-2025" ([ghsl.jrc.ec.europa.eu/datasets](https://ghsl.jrc.ec.europa.eu/datasets.php)) | **No** | ~8 GB | Stage 3 (URLs in `.env.example`) | Yes: cite the GHSL dataset |
| Global Power Plant Database v1.3 | World Resources Institute | **CC BY 4.0** ([datasets.wri.org](https://datasets.wri.org/dataset/globalpowerplantdatabase)) | **No** | Regenerable | Stage 3 | Yes: WRI |
| Airports, railways, ports | HOTOSM / OpenStreetMap | **ODbL 1.0** (HDX metadata) | **No** | Railways ~35 MB; ODbL requires share-alike of derived databases | Manual (HDX) or `HOTOSM_*_URL` | Yes: "© OpenStreetMap contributors" |
| ADM0/ADM1 boundaries | geoBoundaries (OSM source) | **ODbL 1.0** (geoBoundaries API, `boundaryLicense`) | **No** | Downloaded automatically | Automatic | Yes: geoBoundaries + © OpenStreetMap contributors |
| ADM2 boundaries | geoBoundaries (Wikimedia source) | **Public domain** (geoBoundaries API) | **No** | Automatic | Automatic | Recommended: geoBoundaries |
| Raion boundaries (2020) | OCHA COD-AB | **CC BY-IGO 3.0** (HDX metadata) | **No** | ~37 MB; automatic | Automatic (stage 4) | Yes: OCHA |
| AQLITY Frontline Monitoring (SLAC) | AQLITY | **CC BY-IGO 3.0** (HDX metadata, dataset [ukraine](https://data.humdata.org/dataset/ukraine)) | **Yes** (`data/aqlity_dataset-082024_022025.xlsx`, 0.3 MB) | Small, license allows, manual download | Included | Yes: AQLITY |
| Access to hospitals, primary care and schools | HeiGIT (Accessibility Indicators) | **CC BY-SA** (HDX metadata) | **Yes** (`data/reference/UKR_ADM2_access.csv`, 11 KB) — this file stays under **CC BY-SA** | Small, license allows | Included | Yes: HeiGIT |
| Explosive-weapons incidents (Ukraine, 2020–2026) | Insecurity Insight | **CC BY-SA** (HDX metadata); caveat: incidents not verified nor exhaustive | **No** | **Assessed and not used**: 0 of 6,305 events have coordinates (censored; oblast only) — see [DECISIONS.md](DECISIONS.md) | HDX, [dataset](https://data.humdata.org/dataset/ukraine-data-on-attacks-on-aid-operations-education-health-and-protection) | Yes: Insecurity Insight |
| Attacks on health care (SSA) | World Health Organization | **CC BY** (HDX metadata) | **No** | **Assessed and not used**: no location (date and type only) — see [DECISIONS.md](DECISIONS.md) | HDX, [dataset](https://data.humdata.org/dataset/ukraine-who-ssa) | Yes: WHO SSA |
| Demo sample (`data/ukraine_analytics_osint.parquet`, `data/oblast_summary_osint.parquet`) | This project, derived from FIRMS, UCDP, GDELT, GHSL, WRI, OCHA, geoBoundaries, HeiGIT | Inherits the sources' licenses; since it contains HeiGIT columns (CC BY-SA), the file is distributed under **CC BY-SA 4.0** | **Yes** (34 fires, ~30 KB) | So the app opens with a map without keys; **no ACLED columns** | Included; the pipeline replaces it | Yes: all listed sources ([ATRIBUICOES.md](../ATRIBUICOES.md)) |
| Calibrated model (`signature_calibration.json`) and levels (`mce_levels.json`) | This project | MIT | **Yes** | Small; **trained without ACLED** (see note) | Included / `validate_signature.py` | — |

## Note on ACLED

ACLED's terms (EULA, AI/ML section) forbid using ACLED content as training or test data for models without written consent. Therefore:

- the model published in this repository (`data/signature_calibration.json`) was **trained without the ACLED features** (`"use_acled": false` in `pipeline/config.json`);
- the code to use ACLED by raion remains in the repository (`pipeline/raion_context.py`), but is **off by default**. Only turn it on if you have ACLED's permission for that use — instructions in [ACLED_EN.md](ACLED_EN.md);
- no file containing ACLED data or columns is published.

The app's Risk Agent uses the ACLED xlsx files only to display context (events by oblast and month), if the user downloads them.

## Note on share-alike

HOTOSM/OSM files (ODbL) and `UKR_ADM2_access.csv` (CC BY-SA) require derived works of that data to be shared under the same license. The included `UKR_ADM2_access.csv` keeps CC BY-SA; the OSM files are not included.
