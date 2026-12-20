"""Testes das evidências novas (linha de base, sensores, UCDP com datas, calibração)."""

import numpy as np
import pandas as pd

from mce_engine.evidence import (
    apply_calibration,
    attack_score,
    baseline_flags,
    build_baseline_cells,
    corroboration,
    gdelt_context,
    ucdp_context,
)
from mce_engine.signature_engine import INDUSTRIAL_CLASS, compute_signature


def _archive():
    rows = []
    # célula "industrial": fogo todos os meses de 2019–2021
    for year in (2019, 2020, 2021):
        for month in range(1, 13):
            rows.append({"latitude": 47.10, "longitude": 37.50, "acq_date": f"{year}-{month:02d}-15"})
    # célula "agrícola": só em agosto, nos 3 anos
    for year in (2019, 2020, 2021):
        rows.append({"latitude": 49.00, "longitude": 32.00, "acq_date": f"{year}-08-10"})
    return pd.DataFrame(rows)


def test_baseline_industrial_and_seasonal():
    cells = build_baseline_cells(_archive())
    fires = pd.DataFrame(
        {
            "latitude": [47.104, 49.001, 50.0],  # vizinhança 3x3 apanha o jitter
            "longitude": [37.497, 32.002, 30.0],
            "acq_date": ["2026-03-01", "2026-08-20", "2026-08-20"],
        }
    )
    flags = baseline_flags(fires, cells, min_months=12, min_years=2)
    assert flags["Baseline_Industrial"].tolist() == [True, False, False]
    assert flags["Baseline_Seasonal"].tolist() == [False, True, False]
    assert flags.loc[0, "Baseline_Months"] == 36


def test_corroboration_counts_distinct_sensors():
    fires = pd.DataFrame(
        {
            "latitude": [48.0, 48.003, 48.5],
            "longitude": [35.0, 35.002, 35.0],
            "acq_date": ["2026-12-10", "2026-12-11", "2026-12-10"],
            "source_dataset": ["VIIRS_NOAA20_NRT", "VIIRS_NOAA21_NRT", "VIIRS_NOAA20_NRT"],
        }
    )
    out = corroboration(fires, km=1.0, days=1)
    assert out["N_Sensors"].tolist() == [2, 2, 1]


def test_ucdp_context_uses_only_past_and_respects_lag():
    ucdp = pd.DataFrame(
        {
            "latitude": [48.0, 48.0],
            "longitude": [35.0, 35.0],
            "date_start": ["2024-05-01", "2024-06-10"],
            "date_end": ["2024-05-01", "2024-06-10"],
            "best": [3, 5],
        }
    )
    fires = pd.DataFrame({"latitude": [48.01], "longitude": [35.0], "acq_date": ["2024-06-11"]})
    ctx = ucdp_context(fires, ucdp, lookback_days=90, gap_days=3, conflict_km=15, match_km=10, match_days=2)
    assert bool(ctx.loc[0, "Is_Conflict"])  # evento de maio, no passado
    assert bool(ctx.loc[0, "UCDP_Match"])  # evento de 10/06, mesmo período
    assert ctx.loc[0, "UCDP_Match_Deaths"] == 5
    # com 60 dias de atraso o evento de maio ainda não estaria publicado
    lagged = ucdp_context(fires, ucdp, lookback_days=90, gap_days=3, lag_days=60, conflict_km=15)
    assert not bool(lagged.loc[0, "Is_Conflict"])


def test_ucdp_not_covered_when_fire_after_last_event():
    ucdp = pd.DataFrame({"latitude": [48.0], "longitude": [35.0], "date_start": ["2026-10-31"], "date_end": ["2026-10-31"]})
    fires = pd.DataFrame({"latitude": [48.0], "longitude": [35.0], "acq_date": ["2026-12-15"]})
    ctx = ucdp_context(fires, ucdp)
    assert not bool(ctx.loc[0, "UCDP_Covered"])


def test_attack_score_bounds_and_baseline_penalty():
    df = pd.DataFrame(
        {
            "UCDP_Recent_Dist_km": [0.0, 0.0],
            "Baseline_Industrial": [False, True],
            "FRP_Density": [50.0, 50.0],
            "Persistence_Days": [1, 1],
            "N_Sensors": [3, 3],
            "daynight": ["N", "N"],
            "Urban_Density": [50.0, 50.0],
        }
    )
    score, _ = attack_score(df)
    assert score.between(0, 1).all()
    assert score.iloc[0] > score.iloc[1]


def test_apply_calibration_maps_bins():
    calibration = {"bins": [{"lo": 0.0, "hi": 0.5, "rate_calibrated": 0.02}, {"lo": 0.5, "hi": 1.0, "rate_calibrated": 0.30}]}
    probs = apply_calibration(pd.Series([0.1, 0.7, 1.0]), calibration)
    assert np.allclose(probs, [0.02, 0.30, 0.30])
    assert apply_calibration(pd.Series([0.5]), None).isna().all()


def test_signature_marks_industrial_baseline():
    df = pd.DataFrame(
        {
            "latitude": [47.1],
            "longitude": [37.5],
            "acq_date": ["2026-12-10"],
            "frp": [30.0],
            "Is_Conflict": [True],
            "Baseline_Industrial": [True],
            "UCDP_Match": [False],
            "UCDP_Covered": [False],
        }
    )
    out = compute_signature(df)
    assert out.loc[0, "Signature_Class"] == INDUSTRIAL_CLASS
    assert "Attack_Score" in out and "Prob_Confirmacao_UCDP" in out


def test_gdelt_context_weak_confirmation():
    gdelt = pd.DataFrame(
        {
            "latitude": [48.02, 50.45],
            "longitude": [35.0, 30.52],
            "event_date": ["2026-12-12", "2026-12-14"],
            "num_articles": [7, 40],
        }
    )
    fires = pd.DataFrame(
        {"latitude": [48.0, 46.0, 48.0], "longitude": [35.0, 33.0, 35.0], "acq_date": ["2026-12-11", "2026-12-11", "2026-12-20"]}
    )
    ctx = gdelt_context(fires, gdelt, km=10, days=2)
    assert ctx["GDELT_Match"].tolist() == [True, False, False]
    assert ctx.loc[0, "GDELT_N_Articles"] == 7
    assert ctx["GDELT_Covered"].tolist() == [True, True, False]


def test_raion_context_uses_previous_month_and_access():
    import sys
    from pathlib import Path as _P
    sys.path.insert(0, str(_P(__file__).resolve().parents[1] / "pipeline"))
    import geopandas as gpd
    from shapely.geometry import box
    from raion_context import raion_context

    ref = {
        "boundaries": gpd.GeoDataFrame(
            {"Raion_Pcode": ["UA0001"], "Raion_Name": ["Teste"]}, geometry=[box(30, 50, 31, 51)], crs="EPSG:4326"
        ),
        "monthly": pd.DataFrame(
            {
                "Raion_Pcode": ["UA0001", "UA0001"],
                "month": pd.PeriodIndex(["2026-11", "2026-12"], freq="M"),
                "pv_events": [12, 99], "pv_fatalities": [3, 9], "civ_events": [4, 9], "civ_fatalities": [1, 9],
            }
        ),
        "access": pd.DataFrame(
            {"Raion_Pcode": ["UA0001"], "Raion_No_Hospital_30min": [0.2], "Raion_No_PHC_30min": [0.1], "Raion_No_School_5km": [0.3]}
        ),
    }
    fires = pd.DataFrame({"latitude": [50.5, 45.0], "longitude": [30.5, 30.0], "acq_date": ["2026-12-15", "2026-12-15"]})
    ctx = raion_context(fires, ref)
    assert ctx.loc[0, "Raion_PV_Events_M1"] == 12  # novembro, não dezembro
    assert ctx.loc[0, "Raion_No_Hospital_30min"] == 0.2
    assert pd.isna(ctx.loc[1, "Raion_Pcode"])
