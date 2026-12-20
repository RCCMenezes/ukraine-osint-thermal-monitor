"""Contexto por raion (ADM2 de 2020, 137 raions OCHA) para cada foco FIRMS.

Fontes (sem credenciais):
- ACLED agregado por mês e raion, publicado no HDX
  (data/ukraine_hrp_*_by_month-year_as-of-*.xlsx). Não dá o ponto do evento,
  só a intensidade do conflito no raion. Usa-se o MÊS ANTERIOR ao foco, que
  já está publicado quando o foco é analisado (sem olhar para o futuro).
- Acesso a serviços por raion (data/reference/UKR_ADM2_access.csv):
  população a 30 min de um hospital, a 5 km de uma escola, etc.
- Fronteiras OCHA COD-AB (HDX, dataset cod-ab-ukr); o campo adm2_srcid
  guarda o código antigo (UA0102...) usado pelos dois ficheiros acima.

Dados ACLED: "ACLED, www.acleddata.com", via HDX. Os termos ACLED proíbem
usar os dados para treinar/testar modelos sem consentimento escrito: por isso
são lidos só com o módulo ACLED ligado ("use_acled": true em
pipeline/config.json ou USE_ACLED=1); desligado por omissão. Ver docs/ACLED.md.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

OCHA_URL = (
    "https://data.humdata.org/dataset/d23f529f-31e4-4021-a65b-13987e5cfb42/resource/"
    "5d1efc9d-c093-47f8-a69f-3c506b5fdcc0/download/ukr_admin_boundaries.geojson.zip"
)
BOUNDARY_FILE = "ukr_adm2_ocha.geojson"
ACCESS_FILE = "UKR_ADM2_access.csv"
HRP_RE = re.compile(r"^ukraine_hrp_(?P<topic>.+)_by_month-year_as-of-(?P<asof>\w+)\.xlsx$")
TOPICS = {
    "political_violence_events_and_fatalities": ("pv_events", "pv_fatalities"),
    "civilian_targeting_events_and_fatalities": ("civ_events", "civ_fatalities"),
}

RAION_COLUMNS = [
    "Raion_Pcode", "Raion_Name",
    "Raion_PV_Events_M1", "Raion_PV_Fatalities_M1", "Raion_Civ_Events_M1", "Raion_Civ_Fatalities_M1",
    "Raion_No_Hospital_30min", "Raion_No_PHC_30min", "Raion_No_School_5km",
]


def load_boundaries(data_dir: Path):
    """Fronteiras ADM2 OCHA simplificadas (cache em data/reference)."""
    import geopandas as gpd

    ref = data_dir / "reference" / BOUNDARY_FILE
    if not ref.exists():
        raw_dir = data_dir / "_downloads" / "ocha"
        raw_dir.mkdir(parents=True, exist_ok=True)
        zpath = raw_dir / "ukr_admin_boundaries.geojson.zip"
        if not zpath.exists():
            import requests

            response = requests.get(OCHA_URL, timeout=300)
            response.raise_for_status()
            zpath.write_bytes(response.content)
        with zipfile.ZipFile(zpath) as archive:
            with archive.open("ukr_admin2.geojson") as handle:
                g = gpd.read_file(handle)
        g = g[["adm2_srcid", "adm2_name", "adm1_name", "area_sqkm", "geometry"]].rename(
            columns={"adm2_srcid": "Raion_Pcode", "adm2_name": "Raion_Name"}
        )
        g["geometry"] = g.geometry.simplify(0.002, preserve_topology=True)
        ref.parent.mkdir(parents=True, exist_ok=True)
        g.to_file(ref, driver="GeoJSON")
    return gpd.read_file(ref)


def load_monthly(data_dir: Path) -> pd.DataFrame | None:
    """ACLED HDX por raion e mês (só violência política e alvos civis)."""
    frames = []
    for topic, (ev, fat) in TOPICS.items():
        paths = [p for p in data_dir.glob("ukraine_hrp_*.xlsx") if (m := HRP_RE.match(p.name)) and m["topic"] == topic]
        if not paths:
            continue
        path = max(paths, key=lambda p: p.stat().st_mtime)
        df = pd.read_excel(path, sheet_name="Data")
        df = df.dropna(subset=["Admin2 Pcode"])
        df["month"] = pd.to_datetime(df["Month"] + " " + df["Year"].astype(str), format="%B %Y").dt.to_period("M")
        frames.append(
            df.groupby(["Admin2 Pcode", "month"], as_index=False)[["Events", "Fatalities"]].sum()
            .rename(columns={"Admin2 Pcode": "Raion_Pcode", "Events": ev, "Fatalities": fat})
        )
    if not frames:
        return None
    out = frames[0]
    for f in frames[1:]:
        out = out.merge(f, on=["Raion_Pcode", "month"], how="outer")
    return out.fillna(0)


def load_access(data_dir: Path) -> pd.DataFrame | None:
    path = data_dir / "reference" / ACCESS_FILE
    if not path.exists():
        return None
    a = pd.read_csv(path)
    pop = a.filter(like="access_pop").max(axis=1).replace(0, np.nan)
    return pd.DataFrame(
        {
            "Raion_Pcode": a["ADM2_PCODE"],
            "Raion_No_Hospital_30min": (1 - a["access_pop_hospitals_30min"] / pop).clip(0, 1),
            "Raion_No_PHC_30min": (1 - a["access_pop_primary_healthcare_30min"] / pop).clip(0, 1),
            "Raion_No_School_5km": (1 - a["access_pop_education_5km"] / pop).clip(0, 1),
        }
    )


def load_reference(data_dir: Path, use_acled: bool = True) -> dict | None:
    data_dir = Path(data_dir)
    try:
        boundaries = load_boundaries(data_dir)
    except Exception as exc:  # sem rede e sem cache: segue sem contexto de raion
        print(f"Aviso: fronteiras OCHA indisponíveis ({exc}); contexto por raion desligado.")
        return None
    monthly = load_monthly(data_dir) if use_acled else None
    return {"boundaries": boundaries, "monthly": monthly, "access": load_access(data_dir)}


def raion_context(fires: pd.DataFrame, reference: dict | None) -> pd.DataFrame:
    """Uma linha por foco (mesmo índice), com as colunas RAION_COLUMNS."""
    out = pd.DataFrame(index=fires.index, columns=RAION_COLUMNS, dtype=object)
    if reference is None or fires.empty:
        return out
    import geopandas as gpd

    pts = gpd.GeoDataFrame(
        {"_i": fires.index}, geometry=gpd.points_from_xy(fires["longitude"], fires["latitude"]), crs="EPSG:4326"
    )
    bnd = reference["boundaries"].to_crs("EPSG:4326")[["Raion_Pcode", "Raion_Name", "geometry"]]
    joined = gpd.sjoin(pts, bnd, how="left", predicate="within").drop_duplicates("_i").set_index("_i")
    ctx = pd.DataFrame(index=fires.index)
    ctx["Raion_Pcode"] = joined["Raion_Pcode"].reindex(fires.index)
    ctx["Raion_Name"] = joined["Raion_Name"].reindex(fires.index)
    ctx["month"] = (pd.to_datetime(fires["acq_date"]).dt.to_period("M") - 1).to_numpy()

    monthly = reference.get("monthly")
    if monthly is not None:
        m = ctx.assign(_idx=ctx.index).merge(monthly, on=["Raion_Pcode", "month"], how="left").set_index("_idx")
        for src, dst in [("pv_events", "Raion_PV_Events_M1"), ("pv_fatalities", "Raion_PV_Fatalities_M1"),
                         ("civ_events", "Raion_Civ_Events_M1"), ("civ_fatalities", "Raion_Civ_Fatalities_M1")]:
            if src in m:
                ctx[dst] = m[src].reindex(fires.index)
    access = reference.get("access")
    if access is not None:
        a = ctx[["Raion_Pcode"]].assign(_idx=ctx.index).merge(access, on="Raion_Pcode", how="left").set_index("_idx")
        for c in ["Raion_No_Hospital_30min", "Raion_No_PHC_30min", "Raion_No_School_5km"]:
            ctx[c] = a[c].reindex(fires.index)
    ctx = ctx.drop(columns="month")
    for c in RAION_COLUMNS:
        if c not in ctx:
            ctx[c] = np.nan
    return ctx[RAION_COLUMNS]
