"""Baixa eventos UCDP GED (final) + GED Candidate (mensal) só da Ucrânia.

Alterações (19/12/2026):
- filtra no servidor por país (Country=gwno) e data (StartDate), em vez de
  descarregar o GED mundial inteiro e filtrar no fim;
- guarda date_start/date_end/date_prec/where_prec/event_clarity/best, para
  permitir cruzamento espaço-tempo com os focos FIRMS;
- junta as versões GED Candidate mensais (ex.: 26.0.1 … 26.0.10), que têm
  ~1 mês de atraso, ao GED final anual (ex.: 26.1, que vai até 2025).

Nota: o UCDP só regista eventos com pelo menos uma morte. Ataques sem
vítimas mortais não aparecem aqui.
"""

from __future__ import annotations

import os

import pandas as pd
import requests

from common import load_config, load_dotenv, require_env


API = "https://ucdpapi.pcr.uu.se/api/gedevents/{version}"

OUTPUT_COLUMNS = [
    "id",
    "year",
    "latitude",
    "longitude",
    "type_of_violence",
    "conflict_name",
    "deaths_a",
    "deaths_b",
    "deaths_civilians",
    "deaths_unknown",
    "best",
    "date_start",
    "date_end",
    "date_prec",
    "where_prec",
    "event_clarity",
    "adm_1",
    "ucdp_version",
]


def fetch_version(version, headers, params, page_size=1000):
    """Devolve todos os eventos de uma versão (paginado) ou None se não existir."""
    records = []
    page = 0
    while True:
        response = requests.get(
            API.format(version=version),
            headers=headers,
            params={"pagesize": page_size, "page": page, **params},
            timeout=120,
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        payload = response.json()
        batch = payload.get("Result", []) or []
        records.extend(batch)
        total = int(payload.get("TotalCount", len(records)) or 0)
        if not batch or len(records) >= total:
            break
        page += 1
    for record in records:
        record["ucdp_version"] = version
    return records


def candidate_versions(final_version):
    """Versões candidatas do ano seguinte ao GED final: 26.1 -> 26.0.1 … 26.0.12."""
    major = final_version.split(".")[0]
    return [f"{major}.0.{month}" for month in range(1, 13)]


def main():
    load_dotenv()
    config = load_config()
    token = require_env("UCDP_ACCESS_TOKEN")
    version = os.getenv("UCDP_API_VERSION", config["ucdp_api_version"])
    gwno = str(config.get("ucdp_country_gwno", 369))
    start = f"{config['ucdp_start_year']}-01-01"
    output = config["output_data_dir"] / "UCDP_Ukraine_2022_Plus.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    headers = {"x-ucdp-access-token": token}

    records = fetch_version(version, headers, {"Country": gwno, "StartDate": start})
    if records is None:
        raise RuntimeError(f"Versão UCDP {version} não existe.")
    print(f"UCDP GED {version}: {len(records):,} eventos", flush=True)

    if config.get("ucdp_include_candidate", True):
        for cand in candidate_versions(version):
            batch = fetch_version(cand, headers, {"Country": gwno})
            if batch is None:
                break
            print(f"UCDP Candidate {cand}: {len(batch):,} eventos", flush=True)
            records.extend(batch)

    events = pd.DataFrame(records)
    events = events[
        (events["country"] == config["country_name"])
        & (pd.to_numeric(events["year"], errors="coerce") >= config["ucdp_start_year"])
    ].copy()
    # O mesmo evento pode aparecer no final e no candidato: fica a versão final.
    events["_final"] = events["ucdp_version"].eq(version)
    events = (
        events.sort_values("_final", ascending=False)
        .drop_duplicates("id", keep="first")
        .drop(columns="_final")
    )
    missing = [column for column in OUTPUT_COLUMNS if column not in events]
    if missing:
        raise RuntimeError(f"Colunas UCDP ausentes: {missing}")
    for column in ("date_start", "date_end"):
        events[column] = pd.to_datetime(events[column], errors="coerce").dt.date
    events = events.sort_values("date_start")
    events[OUTPUT_COLUMNS].to_csv(output, index=False)
    print(
        f"UCDP: {len(events):,} eventos gravados em {output} "
        f"({events['date_start'].min()} a {events['date_start'].max()})"
    )


if __name__ == "__main__":
    main()
