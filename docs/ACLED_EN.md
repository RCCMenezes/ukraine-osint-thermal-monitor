🇵🇹 [Português](ACLED.md) | 🇬🇧 **English**

# ACLED module (optional, off by default)

[ACLED](https://acleddata.com/) (Armed Conflict Location & Event Data Project) records political violence events, including strikes without fatalities that UCDP does not record. In this project ACLED is an **optional module**: the code is in the repository, **the data is not**, and it ships **turned off**. Each user can turn it on with their own access.

> [!CAUTION]
> **ACLED terms.** ACLED's [terms of use](https://acleddata.com/terms-of-use/) (EULA) **forbid redistributing the data** and **forbid using it to train or test AI/machine-learning models without ACLED's written permission**. When this module is on, ACLED data goes into this project's validation and model training. **The user is solely responsible for having that permission.** Do not publish files containing ACLED data or columns (xlsx, parquet, CSV exports).

## What ACLED adds

Results of our validation (172,812 fires from 2022–2025; tested on 2025, out of sample; label UCDP ≤ 10 km and ±2 days), run on a local installation:

| Measure (2025 test) | Without ACLED (published model) | With ACLED by raion |
|---|---:|---:|
| AUC | 0.895 | **0.906** |
| Top 100 most suspicious fires confirmed | 90% | **96%** |
| Top 500 most suspicious fires confirmed | 87% | **92.4%** |
| Same 10,955 highest-probability fires | 60.7% | **62.5%** |

The features are the number of political-violence and civilian-targeting events in the fire's **raion** (district) in the **previous month** (`raion_pv`, `raion_civ`). They measure conflict intensity in the district, not the exact impact location. The improvement is real but modest.

When on, the module also shows:
- in each fire's report, `ACLED_raion_mes_anterior=N eventos (M contra civis)`;
- in the ⚠️ Agente de Risco tab, ACLED context by oblast and month.

## ACLED access levels

| myACLED account | How to get it | What it gives |
|---|---|---|
| **Open** (personal email) | Free registration | Dashboards and aggregated data; **no individual events and no API** |
| **Research** (institutional email: university, NGO, journalism) | Register with an institutional email, approved by ACLED | Individual geocoded events and API |
| Commercial / public-sector licenses | Contact ACLED | As per contract |

Registration: https://acleddata.com/ → *Register* / myACLED. Without an account, the monthly per-raion aggregates are on HDX (option A).

## Getting the data

### Option A — monthly per-raion aggregates on HDX (no account)

1. Open https://data.humdata.org/dataset/ukraine-acled-conflict-data
2. Download the three xlsx files:
   - `ukraine_hrp_political_violence_events_and_fatalities_by_month-year_as-of-<date>.xlsx`
   - `ukraine_hrp_civilian_targeting_events_and_fatalities_by_month-year_as-of-<date>.xlsx`
   - `ukraine_hrp_demonstration_events_by_month-year_as-of-<date>.xlsx`
3. Put them in `data/` (keep the names). If several dates exist, the pipeline uses the latest.

### Option B — individual events through the API (Research account)

1. In `pipeline/.env` fill in `ACLED_EMAIL` and `ACLED_PASSWORD` (never in code or git; `.env` is in `.gitignore`).
2. Run manually:
   ```powershell
   py -3.11 pipeline\02b_download_acled.py
   ```
   It writes `data/ACLED_Ukraine_Remote_Violence.csv`. The script never prints the credentials.

## Turning the module on

Either of (`.env` wins):

- `pipeline/config.json`: `"use_acled": true`
- `pipeline/.env`: `USE_ACLED=1`

Then **recalibrate the model** so the ACLED features are included:

```powershell
py -3.11 pipeline\run_pipeline.py --from-stage 4
py -3.11 pipeline\validate_signature.py
py -3.11 pipeline\calibrate_mce_levels.py
```

Validation prints `Módulo ACLED: ligado` and a "with raion vs without raion" section in `docs/VALIDACAO_SIGNATURE.md`; the features only enter the model if they improve the result.

To turn it off: `"use_acled": false` / `USE_ACLED=0` and rerun the three commands (or restore the repository's `data/signature_calibration.json`).

## With the module off

The pipeline and app work normally: they do not read the ACLED xlsx or API, the published model uses no ACLED features, and the Risk Agent shows "ACLED context not available".

## Citation (if you use it)

> ACLED, accessed on <date>. www.acleddata.com.

State the filters and transformations applied (see [ACLED's attribution policy](https://acleddata.com/attributionpolicy)).
