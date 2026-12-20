"""Eventos GDELT 1.0 (diários) de combate/ataque na Ucrânia (20/12/2026).

Fonte: https://data.gdeltproject.org/events/AAAAMMDD.export.CSV.zip (grátis,
sem conta; citar "The GDELT Project"). Cada ficheiro tem ~110 mil eventos
extraídos automaticamente de notícias de todo o mundo, ~7 MB comprimido.

Filtro aplicado:
- ActionGeo_CountryCode == "UP" (Ucrânia, código FIPS);
- EventRootCode 18 (assault), 19 (fight) ou 20 (mass violence);
- ActionGeo_Type == 4 (cidade/localidade; exclui centróides de país/região).

LIMITAÇÕES: a localização é a da localidade citada na notícia (muitas vezes
o centro da cidade), há duplicados e eventos mal classificados (ex.: notícias
diplomáticas sobre "uso de força militar" em Kyiv). Por isso o GDELT é usado
como "confirmação fraca" separada da do UCDP, e só entra no modelo se a
validação mostrar que ajuda.

Uso:
  py -3.11 pipeline/02c_download_gdelt.py            # últimos 30 dias -> data/GDELT_Ukraine_Attacks.csv
  py -3.11 pipeline/02c_download_gdelt.py --days 60
Os dias já descarregados ficam em data/_downloads/gdelt/AAAAMMDD.parquet.
"""

from __future__ import annotations

import argparse
import io
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from common import load_config

URL = "https://data.gdeltproject.org/events/{day}.export.CSV.zip"
COLUMNS = {
    0: "gdelt_id",
    1: "sqldate",
    26: "event_code",
    28: "event_root",
    30: "goldstein",
    31: "num_mentions",
    32: "num_sources",
    33: "num_articles",
    49: "geo_type",
    50: "geo_name",
    51: "country",
    53: "latitude",
    54: "longitude",
    56: "date_added",
    57: "source_url",
}
ROOTS = {"18", "19", "20"}


def fetch_day(day: date, cache_dir: Path, retries=3) -> pd.DataFrame:
    """Descarrega um dia (ou lê da cache) e devolve só os eventos filtrados."""
    cache = cache_dir / f"{day:%Y%m%d}.parquet"
    if cache.exists():
        return pd.read_parquet(cache)
    last = None
    for attempt in range(retries):
        try:
            response = requests.get(URL.format(day=f"{day:%Y%m%d}"), timeout=180)
            if response.status_code == 404:
                return pd.DataFrame(columns=list(COLUMNS.values()))
            response.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                name = archive.namelist()[0]
                with archive.open(name) as handle:
                    raw = pd.read_csv(
                        handle, sep="\t", header=None, dtype=str,
                        usecols=list(COLUMNS), quoting=3, on_bad_lines="skip",
                    )
            break
        except (requests.RequestException, zipfile.BadZipFile, pd.errors.ParserError) as error:
            last = error
            time.sleep(5 * (attempt + 1))
    else:
        raise RuntimeError(f"GDELT {day}: {type(last).__name__}")
    raw = raw.rename(columns=COLUMNS)
    out = raw[(raw["country"] == "UP") & raw["event_root"].isin(ROOTS) & (raw["geo_type"] == "4")].copy()
    for column in ("latitude", "longitude", "goldstein"):
        out[column] = pd.to_numeric(out[column], errors="coerce")
    for column in ("num_mentions", "num_sources", "num_articles"):
        out[column] = pd.to_numeric(out[column], errors="coerce").fillna(0).astype("int64")
    out["event_date"] = pd.to_datetime(out["sqldate"], format="%Y%m%d", errors="coerce").dt.date.astype(str)
    out["file_date"] = day.isoformat()
    # Eventos "recordados" (data muito anterior ao ficheiro) não são do dia.
    out = out[(pd.to_datetime(out["event_date"]) >= pd.Timestamp(day) - pd.Timedelta(days=2))]
    out = out.dropna(subset=["latitude", "longitude"]).drop(columns=["country"])
    cache_dir.mkdir(parents=True, exist_ok=True)
    out.to_parquet(cache, index=False)
    return out


def fetch_range(start: date, end: date, cache_dir: Path, verbose=True) -> pd.DataFrame:
    frames = []
    day = start
    n = 0
    while day <= end:
        frames.append(fetch_day(day, cache_dir))
        n += 1
        if verbose and n % 30 == 0:
            print(f"  GDELT: {n} dias ({day})", flush=True)
        day += timedelta(days=1)
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=list(COLUMNS.values()) + ["event_date", "file_date"])
    events = pd.concat(frames, ignore_index=True)
    return events.drop_duplicates("gdelt_id")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    config = load_config()
    cache_dir = config["output_data_dir"] / "_downloads" / "gdelt"
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    events = fetch_range(start, end, cache_dir)
    output = config["output_data_dir"] / "GDELT_Ukraine_Attacks.csv"
    events.to_csv(output, index=False)
    print(
        f"GDELT: {len(events):,} eventos de combate/ataque na Ucrânia gravados em {output} "
        f"({events['event_date'].min()} a {events['event_date'].max()})"
    )


if __name__ == "__main__":
    main()
