"""Enriquecimento dos focos FIRMS, partilhado pela etapa 4 e pela validação.

Extraído de 04_prepare_analytics.py (19/12/2026) para que a validação
histórica (validate_signature.py) use exatamente as mesmas regras.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer

from mce_engine.evidence import baseline_flags, corroboration, gdelt_context, ucdp_context
from mce_engine.mce_core import distance_to_nearest_point_km
from raion_context import raion_context

CLASS_CHOICES = [
    "🔥 Conflito - Área Urbana",
    "🔥 Conflito - Campo de Batalha",
    "🏭 Incêndio/Indústria Urbana",
    "🌾 Fogo Agrícola/Florestal",
]


def resolve_data_file(data_dir, legacy_data_dir, filename):
    for candidate in (data_dir / filename, legacy_data_dir / filename):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"{filename} ausente. Execute a etapa 3 ou revise legacy_data_dir.")


def sample_raster(events, raster_path):
    with rasterio.open(raster_path) as source:
        transformer = Transformer.from_crs("EPSG:4326", source.crs, always_xy=True)
        xs, ys = transformer.transform(events["longitude"].to_numpy(), events["latitude"].to_numpy())
        values = []
        for sample in source.sample(zip(xs, ys)):
            value = float(sample[0])
            if not np.isfinite(value) or value < 0 or (source.nodata is not None and value == source.nodata):
                value = 0.0
            values.append(value)
        return values


def acled_as_events(acled, max_geo_precision=2):
    """Põe o ACLED no formato que ucdp_context espera (só locais precisos)."""
    if acled is None or acled.empty:
        return None
    a = acled.copy()
    if "geo_precision" in a:
        a = a[pd.to_numeric(a["geo_precision"], errors="coerce").fillna(3) <= max_geo_precision]
    return pd.DataFrame(
        {
            "latitude": pd.to_numeric(a["latitude"], errors="coerce"),
            "longitude": pd.to_numeric(a["longitude"], errors="coerce"),
            "date_start": a["event_date"],
            "date_end": a["event_date"],
            "best": pd.to_numeric(a.get("fatalities", 0), errors="coerce"),
        }
    ).dropna(subset=["latitude", "longitude"])


def enrich(fires, ucdp, plants, built_path, population_path, config,
           baseline_cells=None, lag_days=0, acled=None, acled_lag_days=0, gdelt=None, raion_ref=None):
    fires = fires.copy()
    fires["acq_date"] = pd.to_datetime(fires["acq_date"])
    fires = fires.sort_values(["acq_date", "acq_time"]).reset_index(drop=True)
    fires["Fire_ID"] = [f"fire_{index:05d}" for index in range(len(fires))]
    coords = fires[["latitude", "longitude"]].to_numpy()

    # Distância a qualquer evento UCDP (mantida: o MCE usa-a no score_military).
    distances, _ = distance_to_nearest_point_km(coords, ucdp[["latitude", "longitude"]])
    fires["UCDP_Dist_km"] = distances

    # Novo: contexto UCDP com tempo; Is_Conflict passa a exigir evento recente.
    context = ucdp_context(
        fires,
        ucdp,
        lookback_days=config.get("conflict_lookback_days", 90),
        lag_days=lag_days,
        conflict_km=config["conflict_distance_km"],
        match_km=config.get("match_distance_km", 10.0),
        match_days=config.get("match_days", 2),
    )
    if "date_start" in ucdp:
        fires = fires.join(context)
    else:  # CSV UCDP antigo, sem datas: regra antiga só por distância
        fires["Is_Conflict"] = distances <= config["conflict_distance_km"]
        fires = fires.join(context.drop(columns="Is_Conflict"))

    # ACLED (opcional): ataques sem mortos e ~1 semana de atraso.
    acled_events = acled_as_events(acled)
    if acled_events is not None and not acled_events.empty:
        actx = ucdp_context(
            fires,
            acled_events,
            lookback_days=config.get("conflict_lookback_days", 90),
            lag_days=acled_lag_days,
            conflict_km=config["conflict_distance_km"],
            match_km=config.get("match_distance_km", 10.0),
            match_days=config.get("match_days", 2),
        )
        actx = actx.rename(
            columns={
                "UCDP_Recent_Dist_km": "ACLED_Recent_Dist_km",
                "Is_Conflict": "ACLED_Is_Conflict",
                "UCDP_Match": "ACLED_Match",
                "UCDP_Covered": "ACLED_Covered",
                "UCDP_Match_Deaths": "ACLED_Match_Deaths",
            }
        )
        fires = fires.join(actx)
        fires["Is_Conflict"] = fires["Is_Conflict"].astype(bool) | fires["ACLED_Is_Conflict"].astype(bool)

    # Raion (opcional): ACLED HDX do mês anterior + acesso a hospitais/escolas.
    if raion_ref is not None:
        fires = fires.join(raion_context(fires, raion_ref))

    # GDELT (opcional): confirmação fraca por notícias, separada do UCDP/ACLED.
    if gdelt is not None and not gdelt.empty:
        fires = fires.join(
            gdelt_context(fires, gdelt, km=config.get("match_distance_km", 10.0), days=config.get("match_days", 2))
        )

    fires = fires.join(corroboration(fires, km=config.get("corroboration_km", 1.0)))
    fires = fires.join(
        baseline_flags(
            fires,
            baseline_cells,
            min_months=config.get("baseline_industrial_min_months", 12),
            min_years=config.get("baseline_seasonal_min_years", 2),
        )
    )

    pp_distance, pp_index = distance_to_nearest_point_km(coords, plants[["latitude", "longitude"]])
    fires["Dist_to_PP_km"] = pp_distance
    fires["Nearest_PP_Name"] = plants.iloc[pp_index]["name"].to_numpy() if len(plants) else ""

    fires["Urban_Density"] = sample_raster(fires, built_path)
    fires["Population_Density"] = sample_raster(fires, population_path)
    fires["Zone_Type"] = np.where(
        fires["Urban_Density"] > config["urban_threshold"], "Zona Urbana", "Zona Rural/Aberta"
    )
    urban = fires["Zone_Type"] == "Zona Urbana"
    conditions = [
        fires["Is_Conflict"] & urban,
        fires["Is_Conflict"] & ~urban,
        ~fires["Is_Conflict"] & urban,
        ~fires["Is_Conflict"] & ~urban,
    ]
    fires["Classification"] = np.select(conditions, CLASS_CHOICES, default="Outro")
    return fires
