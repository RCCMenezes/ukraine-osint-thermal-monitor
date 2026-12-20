"""Define os limiares Baixo/Médio/Alto do MCE com a validação 2022–2025.

Corre o MCE atual (fator militar = probabilidade calibrada) sobre os focos
históricos de data/validation_events.parquet (gerados por
validate_signature.py) e escolhe, nos anos de treino:

- Médio: o menor limiar t em que os focos com MCE entre t e o limiar Alto
  (só a faixa Médio, sem os Alto) são confirmados (evento UCDP a <= 10 km
  e +-2 dias) pelo menos 1,5x a taxa de base;
- Alto: o menor limiar t em que essa taxa chega a 55%.

Mede depois no último ano (fora da amostra) e grava data/mce_levels.json,
que mce_core.process_mce lê (sem ficheiro: limiares antigos 0,4 / 0,7).
Escreve também docs/NIVEIS_MCE.md.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mce_engine.mce_core import LEVELS_PATH, process_mce  # noqa: E402

DATA = ROOT / "data"
HIGH_RATE = 0.55
HIGH_MIN_PROB = 0.30  # aprovado a 20/12/2026: Alto exige probabilidade de ataque >= 30%
MEDIUM_FACTOR = 1.5


def points(path):
    g = gpd.read_file(path)
    g = g[g.geometry.geom_type == "Point"]
    return pd.DataFrame({"latitude": g.geometry.y, "longitude": g.geometry.x})


def lowest_threshold(score, label, target, min_n=200):
    """Menor t (passo 0,005) com taxa(score >= t) >= target e pelo menos min_n focos."""
    order = np.argsort(-score)
    s, y = score[order], label[order]
    prec = np.cumsum(y) / np.arange(1, len(y) + 1)
    ok = (prec >= target) & (np.arange(1, len(y) + 1) >= min_n)
    if not ok.any():
        return None
    # o maior índice que cumpre dá o limiar mais baixo
    idx = np.where(ok)[0].max()
    return float(np.floor(s[idx] * 200) / 200)


def lowest_band_threshold(score, label, high, target, min_n=200):
    """Menor t (passo 0,005) com taxa(t <= score < high) >= target."""
    best = None
    for t in np.arange(high - 0.005, 0, -0.005):
        band = (score >= t) & (score < high)
        if band.sum() >= min_n and label[band].mean() >= target:
            best = float(round(t, 3))
        elif band.sum() >= min_n:
            break
    return best


def level_table(df, low, high, min_prob=None):
    lv = pd.cut(df["mce"], [-np.inf, low, high, np.inf], right=False, labels=["Baixo", "Médio", "Alto"])
    if min_prob is not None:
        lv = lv.where(~((lv == "Alto") & (df["prob"] < min_prob)), "Médio")
    t = df.groupby(lv, observed=False)["label"].agg(focos="size", taxa="mean").reset_index().rename(columns={"mce": "nivel"})
    t["parte"] = t["focos"] / t["focos"].sum()
    return t


def main():
    events = pd.read_parquet(DATA / "validation_events.parquet")
    # cego ao rótulo, como na validação
    for c in ("UCDP_Covered", "ACLED_Covered"):
        if c in events:
            events[c] = False
    label = events["label"].astype(int).to_numpy()
    years = events["year"].to_numpy()
    print(f"A calcular o MCE em {len(events):,} focos...", flush=True)
    mce = process_mce(
        events,
        pd.read_parquet(DATA / "ukraine_power_plants.parquet"),
        points(DATA / "hotosm_ukr_airports_points_geojson.geojson"),
        points(DATA / "hotosm_ukr_sea_ports_points_geojson.geojson"),
        DATA / "hotosm_ukr_railways_lines_geojson.geojson",
        levels=False,
    )
    df = pd.DataFrame({"mce": mce["mce_risk_index"].to_numpy(), "prob": mce["score_military"].to_numpy(), "label": label, "year": years})
    last = int(df["year"].max())
    train, test = df[df["year"] != last], df[df["year"] == last]
    base = float(train["label"].mean())
    high = lowest_threshold(train["mce"].to_numpy(), train["label"].to_numpy(), HIGH_RATE)
    medium = lowest_band_threshold(train["mce"].to_numpy(), train["label"].to_numpy(), high, MEDIUM_FACTOR * base)
    if medium is None or high is None or medium >= high:
        raise RuntimeError(f"Limiares inválidos: medio={medium}, alto={high}")

    tables_no_rule = {name: level_table(part, medium, high) for name, part in
                      [("treino", train), (f"teste_{last}", test), ("todos", df)]}
    tables = {name: level_table(part, medium, high, HIGH_MIN_PROB) for name, part in
              [("treino", train), (f"teste_{last}", test), ("todos", df)]}
    old = level_table(df, 0.4, 0.7)
    deciles = df.assign(faixa=pd.qcut(df["mce"], 10, duplicates="drop").astype(str)).groupby("faixa")["label"].agg(focos="size", taxa="mean").reset_index()

    out = {
        "medium": medium,
        "high": high,
        "high_min_prob": HIGH_MIN_PROB,
        "rule": f"Médio: taxa da faixa >= {MEDIUM_FACTOR:g}x base ({MEDIUM_FACTOR * base:.1%}); Alto: taxa >= {HIGH_RATE:.0%} (anos de treino)",
        "base_rate_train": base,
        "train_years": sorted(int(y) for y in train["year"].unique()),
        "test_year": last,
        "levels_test": tables[f"teste_{last}"].assign(nivel=lambda t: t["nivel"].astype(str)).to_dict("records"),
        "levels_all": tables["todos"].assign(nivel=lambda t: t["nivel"].astype(str)).to_dict("records"),
        "created": date.today().isoformat(),
    }
    LEVELS_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    def md(t):
        lines = ["| nível | focos | parte dos focos | taxa de confirmação |", "|---|---:|---:|---:|"]
        for _, r in t.iterrows():
            lines.append(f"| {r['nivel']} | {int(r['focos']):,} | {r['parte']:.1%} | {r['taxa']:.1%} |")
        return "\n".join(lines)

    doc = [
        "# Níveis de risco do MCE (Baixo / Médio / Alto)",
        "",
        f"Gerado por `pipeline/calibrate_mce_levels.py` em {date.today():%d/%m/%Y}, sobre {len(df):,} focos de 2022–{last} "
        "(10 dias por mês). Confirmação = evento UCDP a ≤ 10 km e ±2 dias.",
        "",
        f"- Taxa de base (treino): {base:.1%}",
        f"- **Médio: MCE ≥ {medium:.3f}** — menor limiar em que os focos da faixa Médio (sem os Alto) são confirmados pelo menos {MEDIUM_FACTOR:g}x a base ({MEDIUM_FACTOR * base:.1%}).",
        f"- **Alto: MCE ≥ {high:.3f}** — menor limiar em que os focos acima são confirmados pelo menos {HIGH_RATE:.0%}.",
        f"- **Regra extra: só é Alto com probabilidade de ataque ≥ {HIGH_MIN_PROB:.0%}**; abaixo disso desce para Médio (aprovada a 20/12/2026).",
        f"- Escolhidos em {', '.join(map(str, out['train_years']))}; medidos em {last} fora da amostra.",
        "",
        f"## Teste {last} (fora da amostra)",
        "",
        md(tables[f"teste_{last}"]),
        "",
        f"## Teste {last} sem a regra dos {HIGH_MIN_PROB:.0%} (só limiares)",
        "",
        md(tables_no_rule[f"teste_{last}"]),
        "",
        "## Todos os anos",
        "",
        md(tables["todos"]),
        "",
        "## Limiares antigos (0,4 / 0,7) com o MCE novo, todos os anos",
        "",
        md(old),
        "",
        "## Taxa de confirmação por decil de MCE (todos os anos)",
        "",
        "| faixa de MCE | focos | taxa |",
        "|---|---:|---:|",
        *[f"| {r['faixa']} | {int(r['focos']):,} | {r['taxa']:.1%} |" for _, r in deciles.iterrows()],
        "",
        "Atenção: a confirmação UCDP só existe para eventos com mortos, por isso as taxas reais devem ser mais altas.",
        "",
    ]
    (ROOT / "docs" / "NIVEIS_MCE.md").write_text("\n".join(doc), encoding="utf-8")
    print(f"Médio >= {medium:.3f}; Alto >= {high:.3f}; base {base:.1%}")
    for name, t in tables.items():
        print(name)
        print(t.to_string(index=False))
    print("antigos 0.4/0.7:")
    print(old.to_string(index=False))


if __name__ == "__main__":
    main()
