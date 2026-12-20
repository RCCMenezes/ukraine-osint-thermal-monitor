"""Baixa FIRMS (vários satélites) e adiciona divisões administrativas.

Alterações (19/12/2026):
- vários datasets (config "firms_datasets", ex.: VIIRS NOAA-20, NOAA-21,
  SNPP e MODIS), para permitir confirmação cruzada entre sensores;
- janela de N dias (config firms_days), em blocos de 5 (máximo da API);
- um dataset sem dados (ex.: VIIRS_SNPP_NRT parado desde 02/11/2026) é
  avisado e ignorado; só falha se todos vierem vazios;
- fronteiras GeoBoundaries descarregadas com requests e guardadas em cache.
"""

from __future__ import annotations

import pandas as pd

from common import load_config, load_dotenv, require_env
from datetime import timedelta

from firms_api import add_admin, fetch_range, today


def main():
    load_dotenv()
    config = load_config()
    map_key = require_env("FIRMS_MAP_KEY")
    output = config["output_data_dir"] / "FIRMS_UKR.csv"
    output.parent.mkdir(parents=True, exist_ok=True)

    datasets = config.get("firms_datasets") or [config["firms_dataset"]]
    frames = []
    for dataset in datasets:
        end = today()
        start = end - timedelta(days=int(config["firms_days"]) - 1)
        frame = fetch_range(map_key, dataset, config["firms_bbox"], start, end)
        print(f"FIRMS {dataset}: {len(frame):,} focos na caixa", flush=True)
        if not frame.empty:
            frames.append(frame)
    if not frames:
        raise RuntimeError("A API FIRMS retornou zero eventos em todos os datasets.")

    fires = pd.concat(frames, ignore_index=True)
    result = add_admin(
        fires,
        config["country_iso3"],
        cache_dir=config["output_data_dir"] / "_downloads" / "geoboundaries",
    )
    result = result.sort_values(["acq_date", "acq_time"]).reset_index(drop=True)
    result.to_csv(output, index=False, encoding="utf-8")
    print(
        f"FIRMS: {len(result):,} focos na Ucrânia gravados em {output} "
        f"({result['acq_date'].min()} a {result['acq_date'].max()}; "
        f"{result['source_dataset'].value_counts().to_dict()})"
    )


if __name__ == "__main__":
    main()
