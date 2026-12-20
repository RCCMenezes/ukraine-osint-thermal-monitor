"""Evidências extra para os focos FIRMS (19/12/2026).

Quatro peças, todas funções puras sobre DataFrames (testáveis sem rede):

1. Linha de base pré-guerra (2019–2021): células de ~1 km que ardiam em
   muitos meses antes da invasão são emissores permanentes (indústria,
   queima de gás); as que ardiam todos os anos na mesma época são
   queimadas agrícolas recorrentes.
2. Confirmação cruzada entre satélites: quantos sensores distintos viram
   fogo a <= 1 km e +-1 dia do foco.
3. Contexto de conflito com tempo: distância ao evento UCDP mais próximo
   nos 90 dias ANTES do foco (respeitando o atraso de publicação do UCDP).
4. Coincidência UCDP no mesmo período (<= 10 km, +-2 dias): é o rótulo
   usado na validação, e em produção só existe quando o UCDP já cobre a
   data do foco.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

EARTH_RADIUS_KM = 6371.0088
GRID_DEG = 0.01

# Pesos do Attack_Score (somam 1). Heurísticos: a calibração (validação
# 2024–2025) é que diz quanto vale cada nível de score.
SCORE_WEIGHTS = {
    "conflict": 0.30,
    "not_baseline": 0.15,
    "frp": 0.15,
    "isolated": 0.10,
    "infra": 0.10,
    "corroboration": 0.10,
    "night": 0.10,
}


# ---------------------------------------------------------------- util
def _xyz(lat, lon):
    lat = np.radians(np.asarray(lat, dtype=float))
    lon = np.radians(np.asarray(lon, dtype=float))
    c = np.cos(lat)
    return np.column_stack((c * np.cos(lon), c * np.sin(lon), np.sin(lat)))


def _chord(km):
    return 2.0 * np.sin(km / (2.0 * EARTH_RADIUS_KM))


def _chord_to_km(chord):
    return 2.0 * EARTH_RADIUS_KM * np.arcsin(np.clip(np.asarray(chord) / 2.0, 0, 1))


def cell_index(lat, lon, grid=GRID_DEG):
    lat = pd.to_numeric(pd.Series(lat), errors="coerce").to_numpy()
    lon = pd.to_numeric(pd.Series(lon), errors="coerce").to_numpy()
    return np.round(lat / grid).astype("int64"), np.round(lon / grid).astype("int64")


# ------------------------------------------------- 1. linha de base
def build_baseline_cells(archive: pd.DataFrame, grid=GRID_DEG) -> pd.DataFrame:
    """Agrega o arquivo FIRMS pré-guerra por célula.

    Devolve: cell_lat, cell_lon, n_months (meses distintos com fogo),
    n_years, seas_01..seas_12 (nº de anos com fogo no mês m +-1).
    """
    if archive.empty:
        cols = ["cell_lat", "cell_lon", "n_months", "n_years"] + [f"seas_{m:02d}" for m in range(1, 13)]
        return pd.DataFrame(columns=cols)
    dates = pd.to_datetime(archive["acq_date"])
    clat, clon = cell_index(archive["latitude"], archive["longitude"], grid)
    tmp = pd.DataFrame({"cell_lat": clat, "cell_lon": clon, "year": dates.dt.year, "month": dates.dt.month})
    tmp = tmp.drop_duplicates()
    keys = ["cell_lat", "cell_lon"]
    # tmp já tem (célula, ano, mês) únicos: o tamanho do grupo = meses distintos.
    base = tmp.groupby(keys).agg(n_months=("month", "size"), n_years=("year", "nunique"))
    for month in range(1, 13):
        window = {((month - 2) % 12) + 1, month, (month % 12) + 1}
        sel = tmp[tmp["month"].isin(window)]
        base[f"seas_{month:02d}"] = sel.groupby(keys)["year"].nunique()
    return base.fillna(0).astype("int64").reset_index()


def baseline_flags(fires, cells, min_months=12, min_years=2, grid=GRID_DEG):
    """Junta a cada foco o máximo da vizinhança 3x3 de células da linha de base."""
    out = pd.DataFrame(index=fires.index)
    if fires.empty or cells is None or cells.empty:
        out["Baseline_Months"] = 0
        out["Baseline_Season_Years"] = 0
        out["Baseline_Industrial"] = False
        out["Baseline_Seasonal"] = False
        return out
    clat, clon = cell_index(fires["latitude"], fires["longitude"], grid)
    months = pd.to_datetime(fires["acq_date"]).dt.month.to_numpy()
    lookup = cells.set_index(["cell_lat", "cell_lon"])
    n_months = np.zeros(len(fires), dtype="int64")
    n_season = np.zeros(len(fires), dtype="int64")
    for dlat in (-1, 0, 1):
        for dlon in (-1, 0, 1):
            idx = pd.MultiIndex.from_arrays([clat + dlat, clon + dlon])
            sub = lookup.reindex(idx)
            nm = sub["n_months"].fillna(0).to_numpy(dtype="int64")
            seas = np.zeros(len(fires), dtype="int64")
            for month in range(1, 13):
                mask = months == month
                if mask.any():
                    seas[mask] = sub[f"seas_{month:02d}"].fillna(0).to_numpy(dtype="int64")[mask]
            n_months = np.maximum(n_months, nm)
            n_season = np.maximum(n_season, seas)
    out["Baseline_Months"] = n_months
    out["Baseline_Season_Years"] = n_season
    out["Baseline_Industrial"] = n_months >= min_months
    out["Baseline_Seasonal"] = (n_season >= min_years) & ~out["Baseline_Industrial"]
    return out


# ---------------------------------------- 2. confirmação cruzada
def corroboration(fires, km=1.0, days=1):
    """Nº de sensores distintos (e de deteções) a <= km e +-days do foco."""
    out = pd.DataFrame(index=fires.index)
    if fires.empty:
        out["N_Sensors"] = pd.Series(dtype="int64")
        out["N_Detections_Nearby"] = pd.Series(dtype="int64")
        return out
    sensor = (
        fires["source_dataset"].astype(str)
        if "source_dataset" in fires
        else fires.get("satellite", pd.Series("?", index=fires.index)).astype(str)
    ).to_numpy()
    dates = pd.to_datetime(fires["acq_date"]).to_numpy("datetime64[D]").astype("int64")
    tree = cKDTree(_xyz(fires["latitude"], fires["longitude"]))
    neighbours = tree.query_ball_point(_xyz(fires["latitude"], fires["longitude"]), _chord(km))
    n_sensors = np.empty(len(fires), dtype="int64")
    n_det = np.empty(len(fires), dtype="int64")
    for i, nb in enumerate(neighbours):
        nb = np.asarray(nb)
        nb = nb[np.abs(dates[nb] - dates[i]) <= days]
        n_sensors[i] = len(set(sensor[nb]))
        n_det[i] = len(nb)
    out["N_Sensors"] = n_sensors
    out["N_Detections_Nearby"] = n_det
    return out


# ------------------------------------ 3 e 4. UCDP no espaço-tempo
def _prepare_ucdp(ucdp):
    if ucdp is None or ucdp.empty or "date_start" not in ucdp:
        return None
    u = ucdp.dropna(subset=["latitude", "longitude", "date_start"]).copy()
    u["d0"] = pd.to_datetime(u["date_start"]).to_numpy("datetime64[D]").astype("int64")
    end = u["date_end"] if "date_end" in u else u["date_start"]
    u["d1"] = pd.to_datetime(end).fillna(pd.to_datetime(u["date_start"])).to_numpy("datetime64[D]").astype("int64")
    return u


def ucdp_context(fires, ucdp, lookback_days=90, gap_days=3, lag_days=0,
                 conflict_km=15.0, match_km=10.0, match_days=2):
    """Calcula, para cada foco:

    UCDP_Recent_Dist_km  distância ao evento UCDP mais próximo com data em
                         [d - lookback, fim], fim = min(d - gap, último UCDP,
                         d - lag). Só usa o passado e respeita o atraso.
    Is_Conflict          UCDP_Recent_Dist_km <= conflict_km.
    UCDP_Match           há evento a <= match_km com datas a +-match_days.
    UCDP_Covered         o UCDP já cobre d + match_days (senão UCDP_Match
                         não é informativo: falta de dados, não ausência).
    """
    out = pd.DataFrame(index=fires.index)
    out["UCDP_Recent_Dist_km"] = np.inf
    out["UCDP_Match"] = False
    out["UCDP_Covered"] = False
    out["UCDP_Match_Deaths"] = 0.0
    u = _prepare_ucdp(ucdp)
    if fires.empty or u is None or u.empty:
        out["Is_Conflict"] = False
        return out
    last = int(u["d1"].max())
    fdates = pd.to_datetime(fires["acq_date"]).to_numpy("datetime64[D]").astype("int64")
    fxyz = _xyz(fires["latitude"], fires["longitude"])
    uxyz = _xyz(u["latitude"], u["longitude"])
    d0 = u["d0"].to_numpy()
    d1 = u["d1"].to_numpy()
    best = (
        pd.to_numeric(u["best"], errors="coerce").fillna(0).to_numpy()
        if "best" in u
        else np.zeros(len(u))
    )
    recent = np.full(len(fires), np.inf)
    match = np.zeros(len(fires), dtype=bool)
    deaths = np.zeros(len(fires))
    for day in np.unique(fdates):
        rows = np.where(fdates == day)[0]
        end = min(day - gap_days, last, day - lag_days)
        sel = (d0 >= day - lookback_days) & (d0 <= end)
        if sel.any():
            dist, _ = cKDTree(uxyz[sel]).query(fxyz[rows], k=1)
            recent[rows] = _chord_to_km(dist)
        msel = (d1 >= day - match_days) & (d0 <= day + match_days)
        if msel.any():
            tree = cKDTree(uxyz[msel])
            hits = tree.query_ball_point(fxyz[rows], _chord(match_km))
            mbest = best[msel]
            for r, h in zip(rows, hits):
                if h:
                    match[r] = True
                    deaths[r] = float(mbest[h].sum())
    out["UCDP_Recent_Dist_km"] = recent
    out["Is_Conflict"] = recent <= conflict_km
    out["UCDP_Match"] = match
    out["UCDP_Covered"] = fdates + match_days <= last
    out["UCDP_Match_Deaths"] = deaths
    return out


# ------------------------------------------ GDELT (confirmação fraca)
def gdelt_context(fires, gdelt, km=10.0, days=2):
    """Notícias GDELT de combate/ataque a <= km e +-days de cada foco.

    GDELT_Match         há pelo menos um evento GDELT;
    GDELT_N_Events      nº de eventos; GDELT_N_Articles soma de artigos;
    GDELT_Near_Dist_km  distância ao evento GDELT mais próximo no período;
    GDELT_Covered       o GDELT já cobre d + days.
    É uma confirmação FRACA (notícias, localização aproximada) e nunca se
    mistura com a confirmação UCDP/ACLED.
    """
    out = pd.DataFrame(index=fires.index)
    out["GDELT_Match"] = False
    out["GDELT_N_Events"] = 0
    out["GDELT_N_Articles"] = 0
    out["GDELT_Near_Dist_km"] = np.inf
    out["GDELT_Covered"] = False
    if fires.empty or gdelt is None or gdelt.empty:
        return out
    g = gdelt.dropna(subset=["latitude", "longitude", "event_date"])
    gd = pd.to_datetime(g["event_date"]).to_numpy("datetime64[D]").astype("int64")
    last = int(gd.max())
    gxyz = _xyz(g["latitude"], g["longitude"])
    arts = pd.to_numeric(g.get("num_articles", 1), errors="coerce").fillna(1).to_numpy()
    fdates = pd.to_datetime(fires["acq_date"]).to_numpy("datetime64[D]").astype("int64")
    fxyz = _xyz(fires["latitude"], fires["longitude"])
    match = np.zeros(len(fires), dtype=bool)
    n_ev = np.zeros(len(fires), dtype="int64")
    n_art = np.zeros(len(fires), dtype="int64")
    near = np.full(len(fires), np.inf)
    for day in np.unique(fdates):
        rows = np.where(fdates == day)[0]
        sel = np.abs(gd - day) <= days
        if not sel.any():
            continue
        tree = cKDTree(gxyz[sel])
        dist, _ = tree.query(fxyz[rows], k=1)
        near[rows] = _chord_to_km(dist)
        hits = tree.query_ball_point(fxyz[rows], _chord(km))
        sel_arts = arts[sel]
        for r, h in zip(rows, hits):
            if h:
                match[r] = True
                n_ev[r] = len(h)
                n_art[r] = int(sel_arts[h].sum())
    out["GDELT_Match"] = match
    out["GDELT_N_Events"] = n_ev
    out["GDELT_N_Articles"] = n_art
    out["GDELT_Near_Dist_km"] = near
    out["GDELT_Covered"] = fdates + days <= last
    return out


# ------------------------------------------------------ score
def attack_score(df):
    """Score 0–1, transparente, com as componentes guardadas em colunas."""
    def col(name, default):
        if name in df:
            return pd.to_numeric(df[name], errors="coerce").fillna(default)
        return pd.Series(default, index=df.index, dtype=float)

    comp = pd.DataFrame(index=df.index)
    comp["conflict"] = np.exp(-col("UCDP_Recent_Dist_km", np.inf).clip(lower=0) / 15.0)
    industrial = col("Baseline_Industrial", 0).astype(bool)
    seasonal = col("Baseline_Seasonal", 0).astype(bool)
    comp["not_baseline"] = np.where(industrial, 0.0, np.where(seasonal, 0.3, 1.0))
    frp_d = col("FRP_Density", np.nan)
    frp_d = frp_d.where(frp_d.notna(), col("frp", 0.0))
    comp["frp"] = (np.log1p(frp_d.clip(lower=0)) / np.log1p(50.0)).clip(0, 1)
    comp["isolated"] = np.where(col("Persistence_Days", 1) <= 1, 1.0, 0.3)
    urban = (col("Urban_Density", 0) / 50.0).clip(0, 1)
    pp = np.exp(-col("Dist_to_PP_km", np.inf).clip(lower=0) / 5.0)
    comp["infra"] = np.maximum(urban, pp)
    comp["corroboration"] = ((col("N_Sensors", 1) - 1) / 2.0).clip(0, 1)
    if "daynight" in df:
        comp["night"] = (df["daynight"].astype(str).str.upper() == "N").astype(float)
    else:
        comp["night"] = 0.5
    score = sum(comp[k] * w for k, w in SCORE_WEIGHTS.items())
    return score.clip(0, 1), comp


# ------------------------------------- modelo ajustado (validação)
MODEL_FEATURES = [
    "conflict", "log_dist", "urban", "population", "frp", "sensors",
    "detections", "night", "industrial", "seasonal", "baseline_months",
    "isolated", "power_plant",
]


def model_features(df):
    """Variáveis do modelo logístico (mesmas na validação e na produção)."""
    def col(name, default):
        if name in df:
            return pd.to_numeric(df[name], errors="coerce").fillna(default)
        return pd.Series(default, index=df.index, dtype=float)

    dist = col("UCDP_Recent_Dist_km", 300.0).replace(np.inf, 300.0).clip(0, 300)
    frp_d = col("FRP_Density", np.nan)
    frp_d = frp_d.where(frp_d.notna(), col("frp", 0.0))
    X = pd.DataFrame(index=df.index)
    X["conflict"] = np.exp(-dist / 15.0)
    X["log_dist"] = np.log1p(dist)
    X["urban"] = np.log1p(col("Urban_Density", 0).clip(lower=0))
    X["population"] = np.log1p(col("Population_Density", 0).clip(lower=0))
    X["frp"] = np.log1p(frp_d.clip(lower=0))
    X["sensors"] = col("N_Sensors", 1)
    X["detections"] = np.log1p(col("N_Detections_Nearby", 1))
    X["night"] = (df["daynight"].astype(str).str.upper() == "N").astype(float) if "daynight" in df else 0.0
    X["industrial"] = col("Baseline_Industrial", 0).astype(float)
    X["seasonal"] = col("Baseline_Seasonal", 0).astype(float)
    X["baseline_months"] = col("Baseline_Months", 0)
    X["isolated"] = (col("Persistence_Days", 1) <= 1).astype(float)
    X["power_plant"] = np.exp(-col("Dist_to_PP_km", np.inf).clip(lower=0) / 5.0)
    # ACLED (opcional): só entra no modelo se a validação o tiver usado.
    acled = col("ACLED_Recent_Dist_km", 300.0).replace(np.inf, 300.0).clip(0, 300)
    X["acled_conflict"] = np.exp(-acled / 15.0)
    # GDELT (opcional, experimental): só entra se a validação mostrar ganho.
    gnear = col("GDELT_Near_Dist_km", 300.0).replace(np.inf, 300.0).clip(0, 300)
    X["gdelt_near"] = np.exp(-gnear / 10.0)
    X["gdelt_articles"] = np.log1p(col("GDELT_N_Articles", 0).clip(lower=0))
    # ACLED por raion (HDX), mês anterior ao foco: intensidade, não local exato.
    X["raion_pv"] = np.log1p(col("Raion_PV_Events_M1", 0).clip(lower=0))
    X["raion_civ"] = np.log1p(col("Raion_Civ_Events_M1", 0).clip(lower=0))
    return X


def model_predict(df, model):
    X = model_features(df)[model.get("features", MODEL_FEATURES)]
    mean = np.asarray(model["mean"])
    std = np.asarray(model["std"])
    z = (X.to_numpy(dtype=float) - mean) / np.where(std > 0, std, 1.0)
    logit = z @ np.asarray(model["coef"]) + float(model["intercept"])
    return pd.Series(1.0 / (1.0 + np.exp(-logit)), index=df.index)


# ------------------------------------------------- calibração
def load_calibration(path):
    path = Path(path)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def apply_calibration(score, calibration):
    """Converte Attack_Score em taxa empírica de coincidência com UCDP."""
    score = pd.Series(score)
    if not calibration or "bins" not in calibration:
        return pd.Series(np.nan, index=score.index)
    edges = [b["lo"] for b in calibration["bins"]] + [calibration["bins"][-1]["hi"]]
    rates = [b["rate_calibrated"] for b in calibration["bins"]]
    idx = np.clip(np.searchsorted(edges, score.to_numpy(), side="right") - 1, 0, len(rates) - 1)
    return pd.Series(np.asarray(rates)[idx], index=score.index)
