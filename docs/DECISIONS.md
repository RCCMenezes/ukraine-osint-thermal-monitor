🇵🇹 [Português](DECISOES.md) | 🇬🇧 **English**

# Project decisions (and why)

A record of method and data choices, including those **not** made. Figures come from the 2022–2025 validation (172,812 fires; training 2022–2024, test 2025; label UCDP ≤ 10 km and ±2 days; base rate 19.2%).

## Data

| Decision | Why | Evidence |
|---|---|---|
| Use FIRMS from 4 satellites (VIIRS NOAA-20, NOAA-21, SNPP; MODIS) | A fire seen by several satellites is more reliable; more coverage | `sensors` feature in the model |
| Keep the **pre-war 2019–2021 baseline** | Without it industrial fires and seasonal burning cannot be separated | Without the baseline, the top-500 fires drop from 82% to 51% confirmed (earlier test) |
| UCDP as the "confirmation" label | The only open, geocoded, dated source with a CC BY license | Limitation: fatal events only (see README) |
| Simulate UCDP's real delay (only events ≥ ~7 weeks old) | The model must not use events that would not yet exist on the fire's day | `conflict_lookback_days` = 90, lagged |
| Add GDELT as weak confirmation | Near-real-time news, free | AUC 0.886 → 0.895 |
| ACLED **out** of the published model | ACLED terms forbid model use without written permission | With ACLED: AUC 0.906 (see [ACLED_EN.md](ACLED_EN.md)) |
| ACLED as an **optional module, off** | Those with permission can turn it on | `use_acled` / `USE_ACLED` |
| Explosive-weapons incidents (Insecurity Insight) **not used** | 0 of 6,305 events have coordinates; the publisher censors them to protect people; only the oblast is given | Checked on 20/12/2026 |
| Attacks on health care (WHO SSA) **not used** | The public file has no location (date and type only) | 3,531 events, 0 with a location |
| Other Insecurity Insight files (health, education, SHCC) **not used** | Censored coordinates (0 or 1 with a point) | Only "Destruction and Devastation 2022" has 348 exact points, 2022 only |
| Hospitals and schools are **not** MCE "targets" | The MCE measures the fire's risk and must not suggest targets; services only enter humanitarian vulnerability | — |
| ACLED-free demo sample in the repository | Lets people see the app without keys; redistributable sources only | 34 fires; CC BY-SA 4.0 |

## Model and levels

| Decision | Why | Evidence |
|---|---|---|
| Logistic regression + isotonic calibration | Simple, explainable, honest probabilities | Test AUC 0.895 |
| Out-of-sample validation (test = last year) | Avoid optimistic numbers | see [VALIDACAO_SIGNATURE.md](VALIDACAO_SIGNATURE.md) |
| Compare new features **at the same number of fires** | Comparing rates in groups of different sizes is misleading | Entry rule: AUC +0.005 and precision not worse |
| MCE military factor = calibrated probability | It used to be just distance to UCDP | — |
| Low/Medium/High levels calibrated on data | The old thresholds (0.4/0.7) produced almost no High | Medium ≥ 0.180 (band ≥ 1.5× base); High ≥ 0.230 (≥ 55% confirmed) |
| High **only with attack probability ≥ 30%** | Without this rule, infrastructure-heavy fires with ~2% probability became High | High on the 2025 test: 58.9% confirmed |
| MCE infrastructure weights hand-picked | There is no label for "infrastructure damage" | Declared limitation |

## What this project does not claim

- That a fire is a strike. Current fires are **leads** for human verification.
- That it detects the physical signature of an explosion: context (proximity to recent conflict) matters more than the fire's heat (distance alone gives AUC 0.885).
- That the figures hold equally everywhere: occupied areas and winter have less data.
