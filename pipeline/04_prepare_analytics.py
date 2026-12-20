"""Gera os Parquet analíticos consumidos pelo motor MCE.

Desde 19/12/2026 a lógica está em pipeline/enrich.py (partilhada com a
validação) e acrescenta: contexto UCDP com datas (Is_Conflict = evento nos
90 dias anteriores a <= 15 km), coincidência UCDP no mesmo período,
confirmação entre satélites e linha de base pré-guerra.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pandas as pd

from common import acled_enabled, load_config
import raion_context
from enrich import enrich, resolve_data_file


def load_plants(data_dir, iso3):
    power_zip = data_dir / "_downloads" / "globalpowerplantdatabasev130.zip"
    plants_path = data_dir / "ukraine_power_plants.parquet"
    if power_zip.exists():
        with zipfile.ZipFile(power_zip) as archive:
            plants = pd.read_csv(
                io.BytesIO(archive.read("global_power_plant_database.csv")),
                low_memory=False,
            )
        plants = plants[plants["country"] == iso3].copy()
        plants.to_parquet(plants_path, index=False)
        return plants
    if plants_path.exists():
        return pd.read_parquet(plants_path)
    raise FileNotFoundError("Base de usinas ausente. Execute a etapa 3 antes da etapa 4.")


def raster_paths(data_dir, legacy_data_dir):
    built = resolve_data_file(data_dir, legacy_data_dir, "GHS_BUILT_S_E2030_GLOBE_R2023A_54009_100_V1_0.tif")
    population = resolve_data_file(data_dir, legacy_data_dir, "GHS_POP_E2030_GLOBE_R2023A_54009_100_V1_0.tif")
    return built, population


def load_baseline(data_dir):
    path = data_dir / "firms_baseline_cells.parquet"
    if path.exists():
        return pd.read_parquet(path)
    print("Aviso: sem linha de base (corra pipeline/01b_firms_baseline.py).")
    return None


def load_acled(data_dir):
    path = data_dir / "ACLED_Ukraine_Remote_Violence.csv"
    return pd.read_csv(path, low_memory=False) if path.exists() else None


def load_gdelt(data_dir):
    path = data_dir / "GDELT_Ukraine_Attacks.csv"
    return pd.read_csv(path, low_memory=False) if path.exists() else None


def main():
    config = load_config()
    data_dir = config["output_data_dir"]
    fires = pd.read_csv(data_dir / "FIRMS_UKR.csv")
    ucdp = pd.read_csv(data_dir / "UCDP_Ukraine_2022_Plus.csv", low_memory=False)
    plants = load_plants(data_dir, config["country_iso3"])
    built, population = raster_paths(data_dir, config["legacy_data_dir"])

    # Módulo ACLED opcional (desligado por omissão; ver docs/ACLED.md).
    use_acled = acled_enabled(config)
    if use_acled:
        try:
            from import_agent import import_acled

            result = import_acled(data_dir)
            if result.get("status") == "ok":
                print(f"ACLED mensal (HDX): {result['rows']:,} linhas -> {Path(result['output']).name}")
        except Exception as exc:  # não impede o resto da etapa
            print(f"Aviso: ACLED mensal não atualizado ({exc})")
    else:
        print("ACLED: módulo desligado (use_acled=false); segue sem ACLED.")

    fires = enrich(
        fires, ucdp, plants, built, population, config,
        baseline_cells=load_baseline(data_dir), acled=load_acled(data_dir) if use_acled else None, gdelt=load_gdelt(data_dir),
        raion_ref=raion_context.load_reference(data_dir, use_acled=use_acled),
    )

    summary = (
        fires.groupby("ADM1_Estado_Distrito")
        .agg(
            Total_Fires=("frp", "count"),
            Total_FRP=("frp", "sum"),
            Avg_FRP=("frp", "mean"),
            Conflict_Fires=("Is_Conflict", "sum"),
            Avg_Urban_Density=("Urban_Density", "mean"),
            Total_Pop_Exposed=("Population_Density", "sum"),
        )
        .reset_index()
    )
    fires.to_parquet(data_dir / "ukraine_analytics_osint.parquet", index=False)
    summary.to_parquet(data_dir / "oblast_summary_osint.parquet", index=False)
    print(
        f"Analytics: {len(fires):,} eventos preparados; "
        f"{int(fires['Is_Conflict'].sum())} em conflito recente, "
        f"{int((fires['N_Sensors'] >= 2).sum())} vistos por >= 2 sensores, "
        f"{int(fires['Baseline_Industrial'].sum())} em células industriais pré-guerra."
    )


if __name__ == "__main__":
    main()
