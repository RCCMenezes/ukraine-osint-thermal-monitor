"""Baixa eventos ACLED de ataques à distância na Ucrânia (20/12/2026).

ACLED regista também ataques sem mortos ("Explosions/Remote violence":
Shelling/artillery/missile attack, Air/drone strike, Remote explosive...),
com data diária e ~1 semana de atraso. Complementa o UCDP (só eventos com
mortos, ~7 semanas de atraso).

Credenciais (conta myACLED com acesso à API), por esta ordem:
  1. ACLED_EMAIL / ACLED_PASSWORD em pipeline/.env
  2. docs/acled.txt com linhas "email: ..." e "passw...: ..."
Nunca são impressas. Autenticação OAuth: POST /oauth/token (24 h).
Termos ACLED: uso interno/investigação; não redistribuir os dados.
"""

from __future__ import annotations

import os
import re
from datetime import date

import pandas as pd
import requests

from common import PROJECT_DIR, load_config, load_dotenv

TOKEN_URL = "https://acleddata.com/oauth/token"
READ_URL = "https://acleddata.com/api/acled/read"
FIELDS = [
    "event_id_cnty", "event_date", "year", "time_precision", "event_type",
    "sub_event_type", "admin1", "admin2", "location", "latitude", "longitude",
    "geo_precision", "fatalities",
]


def credentials():
    email = os.getenv("ACLED_EMAIL")
    password = os.getenv("ACLED_PASSWORD")
    if email and password:
        return email.strip(), password.strip()
    path = PROJECT_DIR / "docs" / "acled.txt"
    if path.exists():
        values = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"\s*([A-Za-z_]+)\s*[:=]\s*(.+?)\s*$", line)
            if match:
                values[match.group(1).lower()] = match.group(2)
        email = next((v for k, v in values.items() if k.startswith(("email", "user", "mail"))), None)
        password = next((v for k, v in values.items() if k.startswith("pass")), None)
        if email and password:
            return email, password
    raise RuntimeError("Credenciais ACLED em falta (pipeline/.env ou docs/acled.txt).")


def get_token(email, password):
    response = requests.post(
        TOKEN_URL,
        data={
            "username": email,
            "password": password,
            "grant_type": "password",
            "client_id": "acled",
            "scope": "authenticated",
        },
        timeout=60,
    )
    if response.status_code != 200:
        raise RuntimeError(f"ACLED: autenticação falhou (HTTP {response.status_code}).")
    return response.json()["access_token"]


def fetch(token, params, limit=5000):
    headers = {"Authorization": f"Bearer {token}"}
    rows, cursor, page = [], 0, 0
    while True:
        query = {**params, "_format": "json", "limit": limit, "cursor": cursor}
        response = requests.get(READ_URL, headers=headers, params=query, timeout=180)
        if response.status_code == 403:
            raise RuntimeError("ACLED: acesso negado (HTTP 403). A conta tem o grupo 'API'?")
        response.raise_for_status()
        payload = response.json()
        batch = payload.get("data") or []
        rows.extend(batch)
        page += 1
        if page == 1 and payload.get("data_query_restrictions"):
            print(f"ACLED restrições da conta: {payload['data_query_restrictions']}", flush=True)
        cursor = payload.get("next_cursor")
        if page % 5 == 0:
            print(f"  {len(rows):,} eventos…", flush=True)
        if not batch or cursor in (None, "", 0):
            break
    return rows


def main():
    load_dotenv()
    config = load_config()
    start = config.get("acled_start", "2024-01-01")
    end = date.today().isoformat()
    output = config["output_data_dir"] / "ACLED_Ukraine_Remote_Violence.csv"
    token = get_token(*credentials())
    rows = fetch(
        token,
        {
            "country": config["country_name"],
            "event_date": f"{start}|{end}",
            "event_date_where": "BETWEEN",
            "event_type": config.get("acled_event_type", "Explosions/Remote violence"),
            "fields": "|".join(FIELDS),
        },
    )
    if not rows:
        raise RuntimeError("ACLED devolveu zero eventos (ver restrições da conta).")
    events = pd.DataFrame(rows)
    for column in ("latitude", "longitude", "fatalities", "geo_precision", "time_precision"):
        events[column] = pd.to_numeric(events[column], errors="coerce")
    events = events.drop_duplicates("event_id_cnty").sort_values("event_date")
    events.to_csv(output, index=False)
    print(
        f"ACLED: {len(events):,} eventos gravados em {output} "
        f"({events['event_date'].min()} a {events['event_date'].max()}; "
        f"{events['sub_event_type'].value_counts().head(4).to_dict()})"
    )


if __name__ == "__main__":
    main()
