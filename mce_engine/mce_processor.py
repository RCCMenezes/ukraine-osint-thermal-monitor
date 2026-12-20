"""Processa e grava o indice MCE/DWR usando o motor compartilhado."""

from pathlib import Path

import geopandas as gpd
import pandas as pd

from mce_engine.mce_core import load_or_process_mce


PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
OUTPUT_FILE = Path(__file__).resolve().parent / "ukraine_mce_results.parquet"
ENGINE_FILE = Path(__file__).resolve().parent / "mce_core.py"

ANALYTICS_FILE = DATA_DIR / "ukraine_analytics_osint.parquet"
PP_FILE = DATA_DIR / "ukraine_power_plants.parquet"
AIRPORTS_FILE = DATA_DIR / "hotosm_ukr_airports_points_geojson.geojson"
RAILWAYS_FILE = DATA_DIR / "hotosm_ukr_railways_lines_geojson.geojson"
PORTS_FILE = DATA_DIR / "hotosm_ukr_sea_ports_points_geojson.geojson"


def load_geojson_points(path):
    if not path.exists():
        return pd.DataFrame(columns=["latitude", "longitude"])
    geodata = gpd.read_file(path)
    points = geodata[geodata.geometry.geom_type == "Point"].copy()
    return pd.DataFrame(
        {"latitude": points.geometry.y, "longitude": points.geometry.x}
    )


def calculate_mce_scores():
    if not ANALYTICS_FILE.exists():
        raise FileNotFoundError(f"Arquivo nao encontrado: {ANALYTICS_FILE}")

    events = pd.read_parquet(ANALYTICS_FILE)
    power_plants = pd.read_parquet(PP_FILE) if PP_FILE.exists() else pd.DataFrame()
    airports = load_geojson_points(AIRPORTS_FILE)
    ports = load_geojson_points(PORTS_FILE)

    result = load_or_process_mce(
        OUTPUT_FILE,
        [ANALYTICS_FILE, PP_FILE, AIRPORTS_FILE, PORTS_FILE, RAILWAYS_FILE, ENGINE_FILE],
        events,
        power_plants,
        airports,
        ports,
        RAILWAYS_FILE,
    )
    print(f"Processados {len(result):,} eventos.")
    print(f"Indice MCE salvo em: {OUTPUT_FILE}")
    return result


if __name__ == "__main__":
    calculate_mce_scores()
