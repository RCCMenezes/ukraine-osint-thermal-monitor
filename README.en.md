🇵🇹 [Português](README.md) | 🇬🇧 **English**

# Ukraine OSINT + Humanitarian Intelligence

![Python 3.11](https://img.shields.io/badge/python-3.11-blue.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)
![Tests: 30](https://img.shields.io/badge/tests-30%20passing-brightgreen.svg)
![Dash](https://img.shields.io/badge/Dash-Plotly-informational.svg)

An open-source intelligence (OSINT) dashboard that cross-references **satellite-detected fires** over Ukraine with **conflict data, news, infrastructure and humanitarian vulnerability**. It separates ordinary fires (agricultural, forest, industrial) from those with **signs of being caused by strikes**, gives each fire a **probability validated on 2022–2025 data**, and ranks them by priority.

![OSINT spatial panel](docs/img/app_screenshot.png)

> [!WARNING]
> **Ethics notice and limitations**
> - Results are **leads to verify, not proof**. A 60% probability means that, in the past, 6 out of 10 similar fires coincided with a confirmed event, and 4 did not.
> - The reference used (UCDP) only records events **with fatalities**; news (GDELT) has approximate locations; occupied areas have less coverage.
> - All data comes from **public sources**. The project is intended for **research, data journalism and humanitarian work**. Do not use the results for decisions affecting people without independent verification, nor for military or targeting purposes.

The app interface and the code comments are in Portuguese.

---

## Contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Data sources](#data-sources)
- [Model, validation and limitations](#model-validation-and-limitations)
- [Data needed to reproduce](#data-needed-to-reproduce)
- [Keys and credentials](#keys-and-credentials)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Updating the data](#updating-the-data)
- [Tests](#tests)
- [Repository layout](#repository-layout)
- [Further documentation](#further-documentation)
- [License and attributions](#license-and-attributions)

---

## What it does

For every fire detected by NASA satellites (VIIRS and MODIS) in the last 10 days, the app computes:

1. **Attack probability** (`Prob_Confirmacao_UCDP`): the historical rate at which similar fires coincided with a confirmed conflict event within 10 km and ±2 days. It comes from a logistic model trained and validated on 2022–2025.
2. **Signature class**: 🎯 likely strike, 🏭 permanent emitter (already burning before the war), 🌾 likely agricultural burning, etc.
3. **MCE risk index** (`mce_risk_index`): combines the attack probability with proximity to critical infrastructure (power plants, airports, railways, ports), fire intensity and urban density. Low / Medium / High levels calibrated on historical data.
4. **Humanitarian vulnerability**: basic services (AQLITY) and access to hospitals and schools per raion (district).
5. **Final priority** = 60% MCE + 40% humanitarian vulnerability.

| Tab | Content |
|---|---|
| 🛰️ OSINT Espacial | Fire map with 4 modes (Classic, Probabilistic MCE, Final Priority, Signature), filters, per-point report and CSV export |
| 🏥 Humanitário AQLITY | Humanitarian vulnerability by settlement (AQLITY frontline monitoring) |
| 🧠 Motor Analítico | Natural-language questions about the data (optional agent; without a key, a deterministic engine) |
| ⚠️ Agente de Risco | Fire ranking by risk with ACLED context by oblast and month |
| 📊 Validação | Calibration chart and historical validation report |

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        F[NASA FIRMS<br/>4 satellites]
        B[FIRMS archive<br/>2019–2021]
        U[UCDP GED<br/>+ Candidate]
        G[GDELT<br/>news]
        A[ACLED by raion<br/>HDX, optional]
        R[GHS, power plants,<br/>HOTOSM, OCHA]
        H[AQLITY +<br/>service access]
    end
    F --> P1[01 FIRMS +<br/>baseline]
    B --> P1
    U --> P2[02 UCDP / GDELT]
    G --> P2
    R --> P3[03 reference]
    P1 --> P4[04 enrichment]
    P2 --> P4
    P3 --> P4
    A --> P4
    P4 --> V[validation +<br/>calibration]
    V --> M[logistic model<br/>+ isotonic]
    P4 --> S[signature]
    M --> S
    S --> MCE[MCE/DWR<br/>+ levels]
    MCE --> APP[app.py<br/>Dash :8090]
    H --> APP
```

1. **Pipeline** (`pipeline/`): downloads and prepares the data in `data/` (stages 1–5, `run_pipeline.py`).
2. **Enrichment** (`pipeline/enrich.py`, `pipeline/raion_context.py`, `mce_engine/evidence.py`): for each fire computes recent conflict (UCDP events in the previous 90 days), same-period confirmation, number of satellites, pre-war baseline, nearby GDELT news, ACLED events in the raion in the previous month (optional), urban and population density, distance to power plants.
3. **Validation and calibration** (`pipeline/validate_signature.py`): rebuilds 48 historical windows (days 10–19 of every month in 2022–2025), fits the model on the training years, tests it on the last year and writes `data/signature_calibration.json`. `pipeline/calibrate_mce_levels.py` writes the level thresholds (`data/mce_levels.json`).
4. **Signature** (`mce_engine/signature_engine.py`): applies the model and calibration, classifies each fire and writes human-readable evidence (`Signature_Evidence`).
5. **MCE** (`mce_engine/mce_core.py`): weighted linear combination with distance-decay functions (DWR); the "military" factor is the calibrated probability.
6. **App** (`app.py`): Dash + Plotly, port 8090.

## Data sources

| Source | Provides | Access |
|---|---|---|
| [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/) | VIIRS (NOAA-20, NOAA-21, SNPP) and MODIS fires; 2019–2021 archive | Free key |
| [UCDP GED + Candidate](https://ucdp.uu.se/apidocs/) | Conflict events with fatalities, dated and geolocated | Free token, requested by email |
| [GDELT 1.0](https://www.gdeltproject.org/) | Geolocated fighting/attack news (weak confirmation) | Open |
| [ACLED via HDX](https://data.humdata.org/dataset/ukraine-acled-conflict-data) | Events by raion and month (optional) | Manual download; not redistributable; model use only with permission |
| [GHSL (JRC)](https://ghsl.jrc.ec.europa.eu/) | Built-up surface and population, 100 m | Open (~8 GB) |
| [Global Power Plant Database](https://datasets.wri.org/dataset/globalpowerplantdatabase) | Power plants | Open |
| [HOTOSM via HDX](https://data.humdata.org/organization/hot) | Airports, railways, ports (OpenStreetMap) | Open (ODbL) |
| [OCHA COD-AB](https://data.humdata.org/dataset/cod-ab-ukr) | Raion boundaries (2020) | Automatic |
| [geoBoundaries](https://www.geoboundaries.org/) | ADM0–2 boundaries | Automatic |
| [AQLITY via HDX](https://data.humdata.org/dataset/ukraine) | Frontline humanitarian monitoring | Included (CC BY-IGO) |
| [HeiGIT Accessibility via HDX](https://data.humdata.org/dataset/ukraine-accessibility-indicators) | Access to hospitals, primary care and schools by raion | Included (CC BY-SA) |

Full list, with exact links, licenses, sizes and what happens if each file is missing: **[docs/REPRODUCTION.md](docs/REPRODUCTION.md)**.

## Model, validation and limitations

### Model

Logistic regression on standardised features, followed by isotonic calibration. Main features:

- proximity to UCDP events in the previous 90 days (simulating the real publication delay);
- (optional, off by default) ACLED events in the raion in the previous month;
- GDELT fighting/attack news within 10 km and ±2 days;
- pre-war baseline (2019–2021): cells that burned in ≥ 12 months are **industrial emitters**; those that burned in the same season in ≥ 2 years are **seasonal burning**;
- number of satellites, nearby detections, persistence, intensity (FRP), day/night, urban and population density, proximity to power plants.

### Validation

172,812 fires from 2022–2025 (days 10–19 of every month, 3 archive sensors). Training on 2022–2024, **test on 2025** (out of sample). Label: UCDP event within 10 km and ±2 days. Base rate: 19.2%.

| Measure (2025 test) | Value |
|---|---|
| Model AUC | **0.895** |
| AUC using only distance to recent conflict | 0.885 |
| AUC of the old rule (distance to any UCDP event) | 0.820 |
| Top 100 most suspicious fires confirmed | 90% |
| Top 500 most suspicious fires confirmed | 87% |
| Fires with probability ≥ 40% (🎯 mark) | 10,955, 60.7% confirmed |

MCE risk levels on the 2025 test (Medium ≥ 0.180; High ≥ 0.230 **and** probability ≥ 30%):

| Level | Share of fires | Confirmed |
|---|---:|---:|
| Low | 63.7% | 8.5% |
| Medium | 17.3% | 26.6% |
| High | 19.0% | 58.9% |

These figures are for the **published model, trained without ACLED data** (ACLED's terms forbid using it to train models without permission). With the ACLED raion features, in an installation with permission, the test AUC rises to ~0.906. ACLED is an **optional module, off by default**, that each user can turn on with their own access: see [docs/ACLED_EN.md](docs/ACLED_EN.md).

Details in [docs/VALIDACAO_SIGNATURE.md](docs/VALIDACAO_SIGNATURE.md), [docs/NIVEIS_MCE.md](docs/NIVEIS_MCE.md) (Portuguese, generated) and in the 📊 Validação tab.

### What this project does and does not do

**It does:**
- rank fires by how similar their context is to fires that coincided with confirmed conflict events in the past;
- separate fires that already existed before the war (industry, seasonal burning);
- show the evidence for each fire (recent conflict, satellites, news, baseline) for human verification;
- honestly measure its own error on years the model has not seen.

**It does not:**
- confirm strikes: current fires are **unconfirmed**, they are leads;
- identify the weapon, the perpetrator or the target;
- see the impact itself: the satellite sees heat, not explosions;
- cover areas without sources well (occupied territories, areas without journalists).

### Limitations

- **Incomplete and somewhat circular label**: "confirmation" is a nearby UCDP event; UCDP only records events **with fatalities** and lags ~7 weeks. Strikes without casualties count as "unconfirmed". And since the strongest feature is proximity to *earlier* UCDP events, the model partly learns that "where there was conflict, there will be conflict".
- **Context dominates the thermal signature**: distance to recent conflict alone gives AUC 0.885; the fire's own features (FRP, night, number of satellites) add little. The model mostly detects "fire where there is war".
- **GDELT is noisy and city-centred**: news is placed at the centre of the city mentioned; in Kyiv and other large cities this inflates the signal.
- **Little winter data and short windows**: validation uses 10 days per month; winter has far fewer fires, so December–February results are less solid.
- **Occupied areas** have less UCDP/GDELT coverage.
- In the MCE, the infrastructure weights are still hand-picked; the Low/Medium/High levels were calibrated, the weights were not.

## Data needed to reproduce

The repository **does not ship the full fire and conflict data** (only a small demo sample): it is obtained with the scripts. In short:

- **Required**: NASA FIRMS fires (free key), UCDP events (free token), GHS rasters (~8 GB, automatic), WRI power plants and geoBoundaries boundaries (automatic), and the 3 HOTOSM GeoJSON files for airports, railways and ports (**manual** from HDX).
- **Recommended**: FIRMS 2019–2021 baseline, GDELT news, OCHA boundaries (automatic).
- **Already included**: AQLITY, service access (HeiGIT), calibrated model and MCE levels.
- **Optional**: ACLED (module off by default) and an LLM key.

Full table (each file, link, license, size, period, how to obtain it and what happens if it is missing): **[docs/REPRODUCTION.md](docs/REPRODUCTION.md)**.

## Keys and credentials

> **You need an email address of your own to obtain the keys.** No source issues a key without one:
> - **NASA FIRMS** (`FIRMS_MAP_KEY`): enter your email in the form and the key arrives **by email** within minutes.
> - **UCDP** (`UCDP_ACCESS_TOKEN`): the token is requested **by email** from the UCDP team, with a short description of the use; replies take days.
> - **ACLED** (optional): a myACLED account registered with an email; the API only works with an **institutional** email (university, NGO, journalism). See [docs/ACLED_EN.md](docs/ACLED_EN.md).
> - **Anthropic / OpenAI / Hugging Face** (optional): an account with an email on each provider's site.
>
> The email is yours and stays between you and the provider: **do not write it in code, in a shared `.env` or in commits** (set git to use GitHub's private `…@users.noreply.github.com` address).

Keys live in **`pipeline/.env`** (copy from [`pipeline/.env.example`](pipeline/.env.example)). That file is in `.gitignore` and **must never be committed**.

| Variable | Used for | Required? | How to get it |
|---|---|---|---|
| `FIRMS_MAP_KEY` | Fires (stage 1), 2019–2021 archive and validation windows | **Yes**, to update data | Free; requested with your email and sent by email: https://firms.modaps.eosdis.nasa.gov/api/map_key/ |
| `UCDP_ACCESS_TOKEN` | UCDP events (stage 2), validation reference | **Yes**, to update data | Requested by email: https://ucdp.uu.se/apidocs/ (reply within days) |
| `UCDP_API_VERSION` | UCDP GED version (e.g. `26.1`) | Yes (pre-filled) | — |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `HF_TOKEN` | Natural-language agent (Motor Analítico, Agente de Risco) | No; **one** is enough. Without any, deterministic engine | https://console.anthropic.com/ · https://platform.openai.com/api-keys · https://huggingface.co/settings/tokens |
| `USE_ACLED` | Turns on the optional ACLED module (`0` by default) | No | see [docs/ACLED_EN.md](docs/ACLED_EN.md) |
| `ACLED_EMAIL` / `ACLED_PASSWORD` | Event-level ACLED (`02b_download_acled.py`, manual) | No. Only works with an **institutional** myACLED account (personal "Open" accounts have no API access) | https://acleddata.com/ · [docs/ACLED_EN.md](docs/ACLED_EN.md) |
| `GHS_*_ZIP_URL`, `POWER_PLANTS_ZIP_URL`, `HOTOSM_*_URL` | Where to download reference data (stage 3) | No (the example has public URLs) | see [docs/REPRODUCTION.md](docs/REPRODUCTION.md) |

**Without any key** the app still opens with whatever data is in `data/`; it just cannot update it.

- Never put keys in code, in `config.json` or in documentation.
- If a key is exposed by mistake, revoke it on the provider's site and create a new one.

## Installation

Requires **Python 3.11** (Windows, macOS or Linux).

```powershell
git clone https://github.com/RCCMenezes/ukraine-osint-thermal-monitor.git
cd ukraine-osint-thermal-monitor
py -3.11 -m pip install -r requirements.txt
py -3.11 -m pip install -r requirements-optional.txt   # optional: agent and GTWR
copy pipeline\.env.example pipeline\.env               # then fill in the keys
```

On macOS/Linux use `python3.11` instead of `py -3.11` and `cp` instead of `copy`.

## Quick start

**Windows**: double-click **`iniciar_app.bat`**. It starts the app in a minimised window "Ucrania OSINT app" and opens http://127.0.0.1:8090; if it is already running, it just opens the browser. Closing the minimised window stops the app.

Manually: `py -3.11 app.py` and open http://127.0.0.1:8090.

The repository only ships a **demo sample** (34 fires from 10–19/12/2026, no ACLED data), so the app opens straight away with a map, probabilities and MCE, without keys. For current data, generate it as described below (the sample is replaced).

## Updating the data

**Windows**: double-click **`atualizar_dados.bat`**, which runs in order:

1. `pipeline/run_pipeline.py` — stages 1–5;
2. `pipeline/validate_signature.py` — 2022–2025 validation and model calibration;
3. `pipeline/calibrate_mce_levels.py` — MCE level thresholds.

Manually:

```powershell
py -3.11 pipeline\run_pipeline.py                  # stages 1–5
py -3.11 pipeline\run_pipeline.py --from-stage 4   # enrichment + MCE only
py -3.11 pipeline\validate_signature.py            # validation + calibration
py -3.11 pipeline\calibrate_mce_levels.py          # MCE levels
```

The first full run takes **1–3 hours** and downloads ~9 GB (mostly the GHS rasters). Later runs take minutes (pipeline) plus 20–40 min (validation). The optional ACLED raion files must be downloaded **manually**. Step by step, timings and checks: [docs/REPRODUCTION.md](docs/REPRODUCTION.md).

## Tests

```powershell
py -3.11 -m pytest -q
```

30 tests; they need no downloaded data and no keys.

## Repository layout

```text
app.py                     Dash app (port 8090)
iniciar_app.bat            Windows launcher
atualizar_dados.bat        full data update (Windows)
mce_engine/
  evidence.py              baseline, corroboration, UCDP/GDELT context, model
  signature_engine.py      signature classes and probability
  mce_core.py              MCE/DWR and risk levels
pipeline/
  run_pipeline.py          runs stages 1–5
  01_download_firms.py     multi-satellite FIRMS (+ firms_api.py)
  01b_firms_baseline.py    2019–2021 pre-war baseline
  02_download_ucdp.py      UCDP GED + Candidate
  02b_download_acled.py    ACLED API (optional, institutional account)
  02c_download_gdelt.py    GDELT
  03_reference_data.py     GHS, power plants, HOTOSM
  04_prepare_analytics.py  enrichment (enrich.py, raion_context.py)
  05_build_mce.py          MCE cache
  validate_signature.py    historical validation and calibration
  calibrate_mce_levels.py  MCE Low/Medium/High levels
  analysis_agent.py        risk agent
  import_agent.py          import agent
  config.json              parameters (no secrets)
  .env.example             environment variable template
data/                      data (generated; see data/README.md)
docs/                      documentation
tests/                     pytest tests
```

## Further documentation

| Document | Content |
|---|---|
| [docs/REPRODUCTION.md](docs/REPRODUCTION.md) | Reproduce from scratch: files, links, licenses, commands, timings, checks |
| [docs/DATA_AND_LICENSES.md](docs/DATA_AND_LICENSES.md) | License of each dataset, what is included and why |
| [docs/DECISIONS.md](docs/DECISIONS.md) | All data and method decisions, with the reasons (including data assessed and not used) |
| [docs/ACLED_EN.md](docs/ACLED_EN.md) | Optional ACLED module: what it adds, access, how to enable, terms |
| [ATRIBUICOES.md](ATRIBUICOES.md) | Citations requested by each source (PT/EN) |
| [data/README.md](data/README.md) | Files in `data/` (PT) |
| [pipeline/README.md](pipeline/README.md) | Pipeline stages (PT) |
| [docs/METODOLOGIA_SIGNATURE.md](docs/METODOLOGIA_SIGNATURE.md) | Signature classes (PT) |
| [docs/VALIDACAO_SIGNATURE.md](docs/VALIDACAO_SIGNATURE.md) | Validation results (PT, generated) |
| [docs/METODOLOGIA_MCE_DWR.md](docs/METODOLOGIA_MCE_DWR.md) | MCE/DWR index (PT) |
| [docs/NIVEIS_MCE.md](docs/NIVEIS_MCE.md) | MCE risk levels (PT, generated) |

## License and attributions

The **code** is under the [MIT](LICENSE) license. **Third-party data** is not covered by it: each source has its own terms (see [docs/DATA_AND_LICENSES.md](docs/DATA_AND_LICENSES.md)). The included `data/reference/UKR_ADM2_access.csv` is CC BY-SA (HeiGIT) and `data/aqlity_*.xlsx` is CC BY-IGO (AQLITY). ACLED data cannot be redistributed and is not included. Citations: [ATRIBUICOES.md](ATRIBUICOES.md).

Data from: NASA FIRMS; UCDP (Uppsala Conflict Data Program); The GDELT Project; ACLED (Armed Conflict Location & Event Data Project, www.acleddata.com) via HDX; European Commission JRC (GHSL); World Resources Institute (Global Power Plant Database); © OpenStreetMap contributors via HOTOSM (ODbL); OCHA (COD-AB); geoBoundaries; AQLITY (CC BY-IGO); HeiGIT (Accessibility Indicators, CC BY-SA). Basemap © OpenStreetMap contributors © CARTO.
