"""Gera explicitamente o cache MCE do painel."""

from pathlib import Path

import geopandas as gpd
import pandas as pd

from common import load_config
from mce_engine.mce_core import load_or_process_mce


def points_from_geojson(path):
    geodata = gpd.read_file(path)
    points = geodata[geodata.geometry.geom_type == "Point"]
    return pd.DataFrame(
        {"latitude": points.geometry.y, "longitude": points.geometry.x}
    )


def main():
    config = load_config()
    data = config["output_data_dir"]
    analytics = data / "ukraine_analytics_osint.parquet"
    plants_path = data / "ukraine_power_plants.parquet"
    airports_path = data / "hotosm_ukr_airports_points_geojson.geojson"
    railways_path = data / "hotosm_ukr_railways_lines_geojson.geojson"
    ports_path = data / "hotosm_ukr_sea_ports_points_geojson.geojson"
    engine_path = Path(__file__).resolve().parent.parent / "mce_engine" / "mce_core.py"

    result = load_or_process_mce(
        data / "ukraine_mce_results_v3.parquet",
        [
            analytics,
            plants_path,
            airports_path,
            railways_path,
            ports_path,
            engine_path,
            engine_path.parent / "evidence.py",
            data / "signature_calibration.json",
            data / "mce_levels.json",
        ],
        pd.read_parquet(analytics),
        pd.read_parquet(plants_path),
        points_from_geojson(airports_path),
        points_from_geojson(ports_path),
        railways_path,
    )
    print(
        f"MCE: {len(result):,} eventos; faixa "
        f"{result.mce_risk_index.min():.4f}–{result.mce_risk_index.max():.4f}."
    )


if __name__ == "__main__":
    main()

