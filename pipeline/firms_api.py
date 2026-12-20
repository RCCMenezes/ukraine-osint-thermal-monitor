"""Funções partilhadas para a API FIRMS (área) e GeoBoundaries.

Usadas por 01_download_firms.py (dados recentes), 01b_firms_baseline.py
(linha de base pré-guerra) e validate_signature.py (validação histórica).
"""

from __future__ import annotations

import io
import time
from datetime import date, timedelta
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

FIRMS_AREA = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{source}/{bbox}/{days}"
MAX_DAYS_PER_CALL = 5  # a API de área aceita 1..5 dias por chamada

COMMON_COLUMNS = [
    "latitude",
    "longitude",
    "acq_date",
    "acq_time",
    "satellite",
    "instrument",
    "confidence",
    "confidence_raw",
    "frp",
    "scan",
    "track",
    "daynight",
    "bright_ti4",
    "bright_ti5",
    "version",
    "source_dataset",
]


def _normalize_confidence(series, instrument):
    """VIIRS usa l/n/h; MODIS usa 0-100. Devolve sempre l/n/h."""
    if instrument == "MODIS":
        numeric = pd.to_numeric(series, errors="coerce")
        return pd.cut(numeric, [-1, 29, 79, 101], labels=["l", "n", "h"]).astype(str)
    return series.astype(str).str.lower().str[0]


def fetch_area(map_key, source, bbox, days, day=None, retries=4):
    """Uma chamada à API de área (até 5 dias; com day=AAAA-MM-DD conta a partir desse dia). Devolve DataFrame normalizado."""
    days = int(min(max(days, 1), MAX_DAYS_PER_CALL))
    bbox_txt = ",".join(str(value) for value in bbox)
    url = FIRMS_AREA.format(key=map_key, source=source, bbox=bbox_txt, days=days)
    if day is not None:
        url += f"/{day}"
    last_error = None
    for attempt in range(retries):
        try:
            response = requests.get(url, timeout=180)
            response.raise_for_status()
            text = response.text
            if text.lstrip().lower().startswith(("invalid", "error")):
                raise RuntimeError(f"FIRMS {source}: resposta inesperada ({text[:60]!r})")
            frame = pd.read_csv(io.StringIO(text))
            break
        except (requests.RequestException, pd.errors.ParserError) as error:
            last_error = error
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f"FIRMS {source} falhou: {type(last_error).__name__}")
    return normalize(frame, source)


def normalize(frame, source):
    if frame.empty:
        return pd.DataFrame(columns=COMMON_COLUMNS)
    frame = frame.copy()
    instrument = "MODIS" if source.startswith("MODIS") else "VIIRS"
    if instrument == "MODIS":
        frame = frame.rename(columns={"brightness": "bright_ti4", "bright_t31": "bright_ti5"})
    frame["instrument"] = frame.get("instrument", instrument)
    frame["confidence_raw"] = frame["confidence"].astype(str)
    frame["confidence"] = _normalize_confidence(frame["confidence"], instrument)
    frame["source_dataset"] = source
    for column in COMMON_COLUMNS:
        if column not in frame:
            frame[column] = pd.NA
    frame["acq_date"] = pd.to_datetime(frame["acq_date"]).dt.date.astype(str)
    return frame[COMMON_COLUMNS]


def fetch_range(map_key, source, bbox, start, end, pause=0.5):
    """Descarrega [start, end] em blocos de 5 dias."""
    frames = []
    current = start
    while current <= end:
        days = min(MAX_DAYS_PER_CALL, (end - current).days + 1)
        frames.append(fetch_area(map_key, source, bbox, days, day=current.isoformat()))
        current += timedelta(days=days)
        time.sleep(pause)
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=COMMON_COLUMNS)
    return pd.concat(frames, ignore_index=True)


def load_boundary(iso3, level, cache_dir=None):
    """GeoBoundaries via requests (o urllib do geopandas recebe 403)."""
    cache = None
    if cache_dir is not None:
        cache = Path(cache_dir) / f"geoBoundaries-{iso3}-{level}.geojson"
        if cache.exists():
            boundary = gpd.read_file(cache)
            return boundary.set_crs("EPSG:4326") if boundary.crs is None else boundary.to_crs("EPSG:4326")
    metadata_url = f"https://www.geoboundaries.org/api/current/gbOpen/{iso3}/{level}/"
    response = requests.get(metadata_url, timeout=60)
    response.raise_for_status()
    download_url = response.json()["gjDownloadURL"]
    geo = requests.get(download_url, timeout=180)
    geo.raise_for_status()
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(geo.content)
    boundary = gpd.read_file(io.BytesIO(geo.content))
    if boundary.crs is None:
        boundary = boundary.set_crs("EPSG:4326")
    return boundary.to_crs("EPSG:4326")


def add_admin(fires, iso3, cache_dir=None, keep_outside=False):
    """Mantém só focos dentro do país e junta ADM0/ADM1/ADM2."""
    if fires.empty:
        out = fires.copy()
        for column in ("ADM0_Pais", "ADM1_Estado_Distrito", "ADM2_Municipio"):
            out[column] = pd.Series(dtype="object")
        return out
    points = gpd.GeoDataFrame(
        fires.reset_index(drop=True),
        geometry=gpd.points_from_xy(fires["longitude"], fires["latitude"]),
        crs="EPSG:4326",
    )
    adm0 = load_boundary(iso3, "ADM0", cache_dir)
    adm1 = load_boundary(iso3, "ADM1", cache_dir)
    adm2 = load_boundary(iso3, "ADM2", cache_dir)
    how = "left" if keep_outside else "inner"
    result = gpd.sjoin(points, adm0[["shapeName", "geometry"]], how=how, predicate="within")
    result = result.rename(columns={"shapeName": "ADM0_Pais"}).drop(columns=["index_right"])
    result = gpd.sjoin(result, adm1[["shapeName", "geometry"]], how="left", predicate="within")
    result = result.rename(columns={"shapeName": "ADM1_Estado_Distrito"}).drop(columns=["index_right"])
    result = gpd.sjoin(result, adm2[["shapeName", "geometry"]], how="left", predicate="within")
    result = result.rename(columns={"shapeName": "ADM2_Municipio"}).drop(columns=["index_right", "geometry"])
    return pd.DataFrame(result)


def today():
    return date.today()
