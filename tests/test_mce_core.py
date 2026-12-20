import numpy as np
import pandas as pd

from mce_engine.mce_core import (
    calculate_dwr_score,
    distance_to_nearest_point_km,
    process_mce,
    robust_log_score,
)


def test_dwr_is_bounded_and_decreases():
    scores = calculate_dwr_score([0, 5, 10], 5)
    assert np.all((scores >= 0) & (scores <= 1))
    assert scores[0] == 1
    assert scores[0] > scores[1] > scores[2]


def test_robust_log_score_is_bounded():
    scores = robust_log_score([0, 10, 100, 10000], upper_quantile=0.75)
    assert scores.min() == 0
    assert scores.max() == 1
    assert np.all((scores >= 0) & (scores <= 1))


def test_geodesic_point_distance():
    targets = pd.DataFrame({"latitude": [0.0], "longitude": [0.0]})
    distances, indices = distance_to_nearest_point_km([[0.0, 1.0]], targets)
    assert indices.tolist() == [0]
    assert 111.0 < distances[0] < 112.0


def test_complete_mce_is_bounded_and_classified(tmp_path):
    events = pd.DataFrame(
        {
            "latitude": [48.0, 49.0],
            "longitude": [31.0, 32.0],
            "UCDP_Dist_km": [0.0, 30.0],
            "frp": [1.0, 100.0],
            "Urban_Density": [0.0, 10000.0],
        }
    )
    infrastructure = pd.DataFrame(
        {"latitude": [48.0], "longitude": [31.0], "name": ["Test"]}
    )
    result = process_mce(
        events,
        infrastructure,
        infrastructure[["latitude", "longitude"]],
        infrastructure[["latitude", "longitude"]],
        tmp_path / "missing_railways.geojson",
        calibration=False,
    )
    assert result["mce_risk_index"].between(0, 1).all()
    assert (result["score_military"] == result["score_military_dist"]).all()
    assert result["risk_level"].notna().all()
    assert result["main_factor"].notna().all()


def test_military_factor_uses_calibrated_probability(tmp_path):
    events = pd.DataFrame(
        {
            "latitude": [48.0, 49.0], "longitude": [31.0, 32.0],
            "UCDP_Dist_km": [0.0, 30.0], "UCDP_Recent_Dist_km": [1.0, 200.0],
            "frp": [1.0, 100.0], "Urban_Density": [0.0, 10000.0],
        }
    )
    calibration = {
        "model": {"features": ["conflict"], "mean": [0.0], "std": [1.0], "coef": [10.0], "intercept": 0.0},
        "bins": [{"lo": 0.0, "hi": 0.9, "rate_calibrated": 0.05}, {"lo": 0.9, "hi": 1.0, "rate_calibrated": 0.6}],
    }
    infrastructure = pd.DataFrame({"latitude": [48.0], "longitude": [31.0], "name": ["Test"]})
    result = process_mce(
        events, infrastructure, infrastructure[["latitude", "longitude"]], infrastructure[["latitude", "longitude"]],
        tmp_path / "missing_railways.geojson", calibration=calibration,
    )
    assert result["score_military"].tolist() == [0.6, 0.05]
    assert (result["score_military_source"] == "probabilidade_calibrada").all()


def test_risk_levels_follow_config_and_fallback(tmp_path):
    import json
    from mce_engine.mce_core import load_levels

    good = tmp_path / "levels.json"
    good.write_text(json.dumps({"medium": 0.175, "high": 0.225}), encoding="utf-8")
    assert load_levels(good) == {"medium": 0.175, "high": 0.225, "high_min_prob": None}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"medium": 0.5, "high": 0.2}), encoding="utf-8")
    assert load_levels(bad) == {"medium": 0.4, "high": 0.7, "high_min_prob": None}
    assert load_levels(tmp_path / "missing.json") == {"medium": 0.4, "high": 0.7, "high_min_prob": None}

    events = pd.DataFrame(
        {"latitude": [48.0, 49.0, 50.0], "longitude": [31.0, 32.0, 33.0], "UCDP_Dist_km": [0.0, 30.0, 500.0],
         "frp": [1.0, 100.0, 1.0], "Urban_Density": [0.0, 10000.0, 0.0]}
    )
    infra = pd.DataFrame({"latitude": [48.0], "longitude": [31.0], "name": ["Test"]})
    result = process_mce(events, infra, infra[["latitude", "longitude"]], infra[["latitude", "longitude"]],
                         tmp_path / "missing_railways.geojson", calibration=False, levels={"medium": 0.1, "high": 0.3})
    expected = ["Alto" if v >= 0.3 else "Médio" if v >= 0.1 else "Baixo" for v in result["mce_risk_index"]]
    assert result["risk_level"].astype(str).tolist() == expected


def test_high_requires_minimum_attack_probability(tmp_path):
    events = pd.DataFrame(
        {"latitude": [48.0, 48.0], "longitude": [31.0, 31.0], "UCDP_Dist_km": [0.0, 0.0],
         "UCDP_Recent_Dist_km": [1.0, 200.0], "frp": [1.0, 1.0], "Urban_Density": [10000.0, 10000.0]}
    )
    calibration = {
        "model": {"features": ["conflict"], "mean": [0.0], "std": [1.0], "coef": [10.0], "intercept": 0.0},
        "bins": [{"lo": 0.0, "hi": 0.9, "rate_calibrated": 0.05}, {"lo": 0.9, "hi": 1.0, "rate_calibrated": 0.6}],
    }
    infra = pd.DataFrame({"latitude": [48.0], "longitude": [31.0], "name": ["Test"]})
    result = process_mce(events, infra, infra[["latitude", "longitude"]], infra[["latitude", "longitude"]],
                         tmp_path / "missing_railways.geojson", calibration=calibration,
                         levels={"medium": 0.05, "high": 0.1, "high_min_prob": 0.3})
    assert result["risk_level"].astype(str).tolist() == ["Alto", "Médio"]
