"""Obtém GHS, Global Power Plant Database e camadas HOTOSM."""

from __future__ import annotations

import os
import zipfile

from common import copy_or_download, load_config, load_dotenv


def extract_named(zip_path, member_name, destination):
    if destination.exists():
        print(f"[reuse] {destination}")
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        if member_name not in archive.namelist():
            raise KeyError(f"{member_name} não existe em {zip_path}")
        with archive.open(member_name) as source, destination.open("wb") as output:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
    print(f"[extract] {member_name} -> {destination}")
    return destination


def prepare_raster(
    source_root,
    legacy_data_dir,
    output,
    downloads,
    tif_name,
    zip_name,
    url,
):
    output_path = output / tif_name
    legacy_path = legacy_data_dir / tif_name
    if output_path.exists():
        print(f"[reuse] {output_path}")
        return output_path
    if legacy_path.exists():
        print(f"[reuse legacy] {legacy_path}")
        return legacy_path
    archive = copy_or_download(
        [source_root / zip_name],
        url,
        downloads / zip_name,
    )
    return extract_named(archive, tif_name, output_path)


def main():
    load_dotenv()
    config = load_config()
    source_root = config["source_root"]
    legacy_data_dir = config["legacy_data_dir"]
    output = config["output_data_dir"]
    downloads = output / "_downloads"
    downloads.mkdir(parents=True, exist_ok=True)

    built_name = "GHS_BUILT_S_E2030_GLOBE_R2023A_54009_100_V1_0.tif"
    built_zip_name = "GHS_BUILT_S_E2030_GLOBE_R2023A_54009_100_V1_0.zip"
    pop_name = "GHS_POP_E2030_GLOBE_R2023A_54009_100_V1_0.tif"
    pop_zip_name = "GHS_POP_E2030_GLOBE_R2023A_54009_100_V1_0.zip"

    prepare_raster(
        source_root,
        legacy_data_dir,
        output,
        downloads,
        built_name,
        built_zip_name,
        os.getenv("GHS_BUILT_ZIP_URL"),
    )
    prepare_raster(
        source_root,
        legacy_data_dir,
        output,
        downloads,
        pop_name,
        pop_zip_name,
        os.getenv("GHS_POP_ZIP_URL"),
    )

    copy_or_download(
        [source_root / "+dados" / "globalpowerplantdatabasev130.zip"],
        os.getenv("POWER_PLANTS_ZIP_URL"),
        downloads / "globalpowerplantdatabasev130.zip",
    )

    hotosm = [
        (
            "HOTOSM_AIRPORTS_URL",
            "hotosm_ukr_airports_points_geojson",
            "hotosm_ukr_airports_points_geojson.geojson",
        ),
        (
            "HOTOSM_RAILWAYS_URL",
            "hotosm_ukr_railways_lines_geojson",
            "hotosm_ukr_railways_lines_geojson.geojson",
        ),
        (
            "HOTOSM_PORTS_URL",
            "hotosm_ukr_sea_ports_points_geojson",
            "hotosm_ukr_sea_ports_points_geojson.geojson",
        ),
    ]
    for env_name, folder, filename in hotosm:
        copy_or_download(
            [source_root / "+dados" / folder / filename],
            os.getenv(env_name),
            output / filename,
        )


if __name__ == "__main__":
    main()
