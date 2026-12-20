"""Motor compartilhado de avaliacao multicriterio (MCE/DWR)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from mce_engine.evidence import apply_calibration, load_calibration, model_predict


EARTH_RADIUS_KM = 6371.0088
# Desde 20/12/2026 o fator militar é a probabilidade calibrada de ataque
# (modelo validado em 2022–2025, ver docs/VALIDACAO_SIGNATURE.md).
CALIBRATION_PATH = Path(__file__).resolve().parent.parent / "data" / "signature_calibration.json"
# Limiares Baixo/Médio/Alto escolhidos com a validação 2022–2025
# (pipeline/calibrate_mce_levels.py). Sem ficheiro: limiares antigos.
LEVELS_PATH = Path(__file__).resolve().parent.parent / "data" / "mce_levels.json"
DEFAULT_LEVELS = {"medium": 0.4, "high": 0.7, "high_min_prob": None}


def load_levels(path=None):
    import json

    path = Path(path or LEVELS_PATH)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        medium, high = float(data["medium"]), float(data["high"])
        if 0 < medium < high <= 1:
            min_prob = data.get("high_min_prob")
            min_prob = float(min_prob) if min_prob is not None else None
            return {"medium": medium, "high": high, "high_min_prob": min_prob}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return dict(DEFAULT_LEVELS)
DEFAULT_PROJECTED_CRS = "EPSG:32636"

WEIGHTS = {
    "score_military": 0.35,
    "score_infra": 0.15,
    "score_airport": 0.10,
    "score_rail": 0.10,
    "score_port": 0.10,
    "score_frp": 0.10,
    "score_urban": 0.10,
}

FACTOR_LABELS = {
    "score_military": "Militar",
    "score_infra": "Energia",
    "score_airport": "Aeroporto",
    "score_rail": "Ferrovia",
    "score_port": "Porto",
    "score_frp": "Termico",
    "score_urban": "Urbano",
}


def calculate_dwr_score(distance_km, decay_factor):
    """Converte distancia em um score DWR limitado ao intervalo [0, 1]."""
    distance = np.asarray(distance_km, dtype=float)
    distance = np.maximum(distance, 0.0)
    return np.clip(np.exp(-distance / decay_factor), 0.0, 1.0)


def robust_log_score(values, upper_quantile=0.99):
    """Normaliza valores positivos com log1p e limite robusto por quantil."""
    series = pd.to_numeric(pd.Series(values), errors="coerce").fillna(0.0).clip(lower=0.0)
    upper = float(series.quantile(upper_quantile))
    if not np.isfinite(upper) or upper <= 0:
        return pd.Series(np.zeros(len(series)), index=series.index, dtype=float)
    clipped = series.clip(upper=upper)
    return (np.log1p(clipped) / np.log1p(upper)).clip(0.0, 1.0)


def _latlon_to_unit_xyz(coords):
    coords = np.asarray(coords, dtype=float)
    lat = np.radians(coords[:, 0])
    lon = np.radians(coords[:, 1])
    cos_lat = np.cos(lat)
    return np.column_stack(
        (cos_lat * np.cos(lon), cos_lat * np.sin(lon), np.sin(lat))
    )


def distance_to_nearest_point_km(source_coords, target_df):
    """Calcula distancia geodesica ao ponto mais proximo usando esfera terrestre."""
    source_coords = np.asarray(source_coords, dtype=float)
    if target_df is None or target_df.empty:
        return np.full(len(source_coords), np.inf), np.full(len(source_coords), -1)

    target_coords = target_df[["latitude", "longitude"]].to_numpy(dtype=float)
    source_xyz = _latlon_to_unit_xyz(source_coords)
    target_xyz = _latlon_to_unit_xyz(target_coords)
    _, indices = cKDTree(target_xyz).query(source_xyz, k=1)

    source_rad = np.radians(source_coords)
    target_rad = np.radians(target_coords[indices])
    delta_lat = target_rad[:, 0] - source_rad[:, 0]
    delta_lon = target_rad[:, 1] - source_rad[:, 1]
    haversine = (
        np.sin(delta_lat / 2.0) ** 2
        + np.cos(source_rad[:, 0])
        * np.cos(target_rad[:, 0])
        * np.sin(delta_lon / 2.0) ** 2
    )
    angular_distance = 2.0 * np.arcsin(np.sqrt(np.clip(haversine, 0.0, 1.0)))
    return EARTH_RADIUS_KM * angular_distance, indices


def distance_to_rail_lines_km(fires_df, railways_path, projected_crs=DEFAULT_PROJECTED_CRS):
    """Calcula distancia minima ate a geometria ferroviaria em CRS projetado."""
    if not Path(railways_path).exists() or fires_df.empty:
        return np.full(len(fires_df), np.inf)

    railways = gpd.read_file(railways_path)[["geometry"]].dropna()
    if railways.empty:
        return np.full(len(fires_df), np.inf)
    if railways.crs is None:
        railways = railways.set_crs("EPSG:4326")

    fire_points = gpd.GeoDataFrame(
        fires_df[["latitude", "longitude"]].copy(),
        geometry=gpd.points_from_xy(fires_df["longitude"], fires_df["latitude"]),
        crs="EPSG:4326",
    )
    railways_projected = railways.to_crs(projected_crs)
    fires_projected = fire_points.to_crs(projected_crs)
    nearest = gpd.sjoin_nearest(
        fires_projected,
        railways_projected,
        how="left",
        distance_col="distance_m",
    )
    distance_m = nearest.groupby(nearest.index)["distance_m"].min()
    return distance_m.reindex(fires_df.index).fillna(np.inf).to_numpy() / 1000.0


def military_score(df, calibration=None):
    """Fator militar do MCE.

    Com calibração (data/signature_calibration.json): probabilidade calibrada
    de o foco coincidir com um evento confirmado (mesma que
    Prob_Confirmacao_UCDP na app). Sem calibração: regra antiga
    exp(-UCDP_Dist_km / 15). Devolve (scores, fonte).
    """
    if calibration is None:
        # Produção: exatamente a mesma probabilidade que a app mostra
        # (compute_signature calcula FRP_Density/Persistence_Days antes do modelo).
        if load_calibration(CALIBRATION_PATH):
            from mce_engine.signature_engine import compute_signature

            prob = pd.to_numeric(compute_signature(df)["Prob_Confirmacao_UCDP"], errors="coerce")
            if prob.notna().any():
                return prob.fillna(0.0).clip(0.0, 1.0).to_numpy(), "probabilidade_calibrada"
        calibration = {}
    if calibration and "model" in calibration and "bins" in calibration:
        prob = apply_calibration(model_predict(df, calibration["model"]), calibration)
        return prob.clip(0.0, 1.0).to_numpy(), "probabilidade_calibrada"
    return calculate_dwr_score(df["UCDP_Dist_km"], 15), "distancia_ucdp"


def process_mce(
    events_df,
    power_plants_df,
    airports_df,
    ports_df,
    railways_path,
    calibration=None,
    levels=None,
):
    """Calcula scores normalizados, indice MCE e classificacao de risco.

    calibration: None lê data/signature_calibration.json; False força a
    regra antiga (distância UCDP); um dict usa essa calibração.
    """
    if events_df.empty:
        return events_df.copy()

    df = events_df.copy()
    fire_coords = df[["latitude", "longitude"]].to_numpy(dtype=float)

    # Regra antiga guardada para comparação (distância a qualquer UCDP, de qualquer ano).
    df["score_military_dist"] = calculate_dwr_score(df["UCDP_Dist_km"], 15)
    df["score_military"], df["score_military_source"] = military_score(df, {} if calibration is False else calibration)
    df["score_frp"] = robust_log_score(df["frp"], upper_quantile=1.0).to_numpy()
    df["score_urban"] = robust_log_score(
        df["Urban_Density"], upper_quantile=0.99
    ).to_numpy()

    dist_pp, pp_indices = distance_to_nearest_point_km(fire_coords, power_plants_df)
    df["dist_to_pp"] = dist_pp
    df["score_infra"] = calculate_dwr_score(dist_pp, 5)
    if power_plants_df is not None and not power_plants_df.empty:
        df["Nearest_PP_Name"] = power_plants_df.iloc[pp_indices]["name"].to_numpy()
    else:
        df["Nearest_PP_Name"] = pd.NA

    df["dist_to_airport"], _ = distance_to_nearest_point_km(fire_coords, airports_df)
    df["score_airport"] = calculate_dwr_score(df["dist_to_airport"], 5)

    df["dist_to_port"], _ = distance_to_nearest_point_km(fire_coords, ports_df)
    df["score_port"] = calculate_dwr_score(df["dist_to_port"], 5)

    df["dist_to_rail"] = distance_to_rail_lines_km(df, railways_path)
    df["score_rail"] = calculate_dwr_score(df["dist_to_rail"], 3)

    contribution_columns = []
    for score_column, weight in WEIGHTS.items():
        contribution_column = score_column.replace("score_", "contribution_")
        df[contribution_column] = df[score_column].clip(0.0, 1.0) * weight
        contribution_columns.append(contribution_column)

    df["mce_risk_index"] = df[contribution_columns].sum(axis=1).clip(0.0, 1.0)
    # Alias temporario para consumidores antigos. Novos usos devem preferir mce_risk_index.
    df["conflict_probability"] = df["mce_risk_index"]

    contribution_to_score = {
        column.replace("contribution_", "score_"): column
        for column in contribution_columns
    }
    main_contribution = df[contribution_columns].idxmax(axis=1)
    main_score = main_contribution.replace(
        {value: key for key, value in contribution_to_score.items()}
    )
    df["main_factor"] = main_score.map(FACTOR_LABELS)

    if levels is None:
        levels = load_levels()
    elif levels is False:
        levels = dict(DEFAULT_LEVELS)
    df["risk_level"] = pd.cut(
        df["mce_risk_index"],
        bins=[-np.inf, levels["medium"], levels["high"], np.inf],
        labels=["Baixo", "Médio", "Alto"],
        right=False,  # Médio: MCE >= medium; Alto: MCE >= high
    )
    # Regra de 20/12/2026: só é Alto com probabilidade de ataque >= high_min_prob
    # (0,30). Sem isso, a infraestrutura sozinha punha focos com ~2% em Alto.
    min_prob = levels.get("high_min_prob")
    if min_prob is not None and (df["score_military_source"] == "probabilidade_calibrada").all():
        weak = (df["risk_level"] == "Alto") & (df["score_military"] < min_prob)
        df.loc[weak, "risk_level"] = "Médio"
    return df


def cache_is_current(cache_path, input_paths: Iterable[Path]):
    cache = Path(cache_path)
    if not cache.exists():
        return False
    cache_mtime = cache.stat().st_mtime
    return all(
        not Path(path).exists() or Path(path).stat().st_mtime <= cache_mtime
        for path in input_paths
    )


def load_or_process_mce(
    cache_path,
    input_paths,
    events_df,
    power_plants_df,
    airports_df,
    ports_df,
    railways_path,
):
    """Carrega cache atual ou recalcula e grava o resultado MCE."""
    cache = Path(cache_path)
    if cache_is_current(cache, input_paths):
        cached = pd.read_parquet(cache)
        required = {"mce_risk_index", "risk_level", "main_factor"}
        if required.issubset(cached.columns):
            return cached

    result = process_mce(
        events_df,
        power_plants_df,
        airports_df,
        ports_df,
        railways_path,
    )
    cache.parent.mkdir(parents=True, exist_ok=True)
    result.to_parquet(cache, index=False)
    return result
