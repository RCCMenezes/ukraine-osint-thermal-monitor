"""Linha de base FIRMS pré-guerra (por omissão 2019-01-01 a 2021-12-31).

Descarrega o arquivo FIRMS (VIIRS_SNPP_SP) para a caixa da Ucrânia, em
blocos de 5 dias, e agrega por célula de ~1 km (mce_engine/evidence.py):
- n_months: em quantos meses distintos a célula teve fogo;
- seas_MM: em quantos anos teve fogo no mês MM (+-1 mês).

Uma célula com fogo em >= 12 dos 36 meses é tratada como emissor
permanente (indústria / queima de gás); uma com fogo na mesma época em
>= 2 dos 3 anos, como queimada agrícola recorrente.

Só precisa de correr uma vez: o resultado (data/firms_baseline_cells.parquet)
é reutilizado. Os blocos já descarregados ficam em
data/_downloads/firms_archive/ e não são pedidos outra vez.
Use --force para refazer.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta

import pandas as pd

from common import load_config, load_dotenv, require_env
from firms_api import MAX_DAYS_PER_CALL, fetch_area
from mce_engine.evidence import build_baseline_cells


def download_archive(map_key, dataset, bbox, start, end, cache_dir):
    cache_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    current = start
    total = ((end - start).days // MAX_DAYS_PER_CALL) + 1
    n = 0
    while current <= end:
        days = min(MAX_DAYS_PER_CALL, (end - current).days + 1)
        chunk = cache_dir / f"{dataset}_{current.isoformat()}_{days}d.parquet"
        if chunk.exists():
            frame = pd.read_parquet(chunk)
        else:
            frame = fetch_area(map_key, dataset, bbox, days, day=current.isoformat())
            frame.to_parquet(chunk, index=False)
        frames.append(frame)
        n += 1
        if n % 20 == 0:
            print(f"  {n}/{total} blocos ({current})", flush=True)
        current += timedelta(days=days)
    frames = [f for f in frames if not f.empty]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    load_dotenv()
    config = load_config()
    output = config["output_data_dir"] / "firms_baseline_cells.parquet"
    if output.exists() and not args.force:
        print(f"Linha de base já existe: {output} (use --force para refazer)")
        return
    map_key = require_env("FIRMS_MAP_KEY")
    dataset = config.get("firms_baseline_dataset", "VIIRS_SNPP_SP")
    start = date.fromisoformat(config.get("firms_baseline_start", "2019-01-01"))
    end = date.fromisoformat(config.get("firms_baseline_end", "2021-12-31"))
    cache_dir = config["output_data_dir"] / "_downloads" / "firms_archive"

    print(f"Linha de base {dataset}: {start} a {end}", flush=True)
    archive = download_archive(map_key, dataset, config["firms_bbox"], start, end, cache_dir)
    print(f"  {len(archive):,} deteções no arquivo", flush=True)
    cells = build_baseline_cells(archive)
    cells.to_parquet(output, index=False)
    industrial = int((cells["n_months"] >= config.get("baseline_industrial_min_months", 12)).sum())
    print(
        f"Linha de base: {len(cells):,} células com fogo; {industrial:,} "
        f"com fogo em >= {config.get('baseline_industrial_min_months', 12)} meses. "
        f"Gravado em {output}"
    )


if __name__ == "__main__":
    main()
