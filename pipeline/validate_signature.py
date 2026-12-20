"""Validação histórica da assinatura de ataque (19/12/2026).

Pergunta: dos focos FIRMS que o motor marca como prováveis ataques, que
percentagem coincide com um evento UCDP confirmado (<= 10 km, +-2 dias)?

Método
- Janelas de 10 dias (dias 10–19 de cada mês) em 2024 e 2025, com os
  arquivos FIRMS definitivos (VIIRS NOAA-20, VIIRS SNPP, MODIS).
- Cada janela passa pelo MESMO enriquecimento da etapa 4 (enrich.py) e pelo
  mesmo signature_engine. O contexto de conflito só usa eventos UCDP
  anteriores ao foco, com o atraso de publicação que o UCDP tem hoje
  (lag_days = hoje - última data UCDP), para não ser mais otimista do que
  a produção.
- Rótulo: UCDP_Match. O UCDP só regista eventos com mortos, por isso a taxa
  medida é um LIMITE INFERIOR da verdadeira proporção de ataques.
- Calibração: regressão isotónica do Attack_Score -> taxa de coincidência,
  ajustada em 2024 e testada em 2025; a versão gravada para produção usa
  os dois anos.

Saídas: data/signature_calibration.json, data/validation_events.parquet,
docs/VALIDACAO_SIGNATURE.md.
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score

from common import PROJECT_DIR, acled_enabled, load_config, load_dotenv, require_env

import importlib

prepare = importlib.import_module("04_prepare_analytics")
gdelt_mod = importlib.import_module("02c_download_gdelt")
import raion_context
from enrich import enrich  # noqa: E402
from firms_api import add_admin, fetch_area  # noqa: E402
from mce_engine.evidence import MODEL_FEATURES, attack_score, model_features, model_predict  # noqa: E402
from mce_engine.signature_engine import compute_signature  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

ATTACK = "🎯 Indicio de Ataque/Impacto"


def windows(years, start_day=10, days=10):
    for year in years:
        for month in range(1, 13):
            yield date(year, month, start_day), days


def download_window(map_key, datasets, bbox, start, days, cache_dir):
    frames = []
    for dataset in datasets:
        current, left = start, days
        while left > 0:
            n = min(5, left)
            chunk = cache_dir / f"{dataset}_{current.isoformat()}_{n}d.parquet"
            if chunk.exists():
                frame = pd.read_parquet(chunk)
            else:
                frame = fetch_area(map_key, dataset, bbox, n, day=current.isoformat())
                frame.to_parquet(chunk, index=False)
            if not frame.empty:
                frames.append(frame)
            current += timedelta(days=n)
            left -= n
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def rate_table(df, column, label="UCDP_Match"):
    table = df.groupby(column, observed=True)[label].agg(["size", "mean"]).reset_index()
    table.columns = [column, "focos", "taxa_coincidencia"]
    return table


def fit_bins(score, label, n_bins=10):
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    iso.fit(score, label)
    edges = np.unique(np.quantile(score, np.linspace(0, 1, n_bins + 1)))
    edges[0], edges[-1] = 0.0, 1.0 + 1e-9
    bins = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (score >= lo) & (score < hi)
        if not mask.any():
            continue
        bins.append(
            {
                "lo": float(lo),
                "hi": float(min(hi, 1.0)),
                "n": int(mask.sum()),
                "rate_raw": float(label[mask].mean()),
                "rate_calibrated": float(iso.predict(score[mask]).mean()),
            }
        )
    # garante monotonia entre bins
    running = 0.0
    for b in bins:
        running = max(running, b["rate_calibrated"])
        b["rate_calibrated"] = running
    return bins, iso


def md_table(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, row in df.iterrows():
        cells = []
        for c in cols:
            v = row[c]
            if isinstance(v, float):
                cells.append(f"{100 * v:.1f}%" if c.startswith("taxa") else f"{v:.3f}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, nargs="*")
    args = parser.parse_args()

    load_dotenv()
    config = load_config()
    map_key = require_env("FIRMS_MAP_KEY")
    data_dir = config["output_data_dir"]
    years = args.years or config.get("validation_years", [2024, 2025])
    datasets = config.get("validation_datasets", ["VIIRS_NOAA20_SP", "VIIRS_SNPP_SP", "MODIS_SP"])
    cache_dir = data_dir / "_downloads" / "firms_validation"
    cache_dir.mkdir(parents=True, exist_ok=True)

    ucdp = pd.read_csv(data_dir / "UCDP_Ukraine_2022_Plus.csv", low_memory=False)
    if "date_start" not in ucdp:
        raise RuntimeError("O CSV UCDP não tem datas: corra primeiro a etapa 2 nova.")
    lag_days = max(0, (date.today() - pd.to_datetime(ucdp["date_end"]).max().date()).days)
    plants = prepare.load_plants(data_dir, config["country_iso3"])
    built, population = prepare.raster_paths(data_dir, config["legacy_data_dir"])
    baseline = prepare.load_baseline(data_dir)
    use_acled = acled_enabled(config)
    print(f"Módulo ACLED: {'ligado' if use_acled else 'desligado'} (docs/ACLED.md)", flush=True)
    acled = prepare.load_acled(data_dir) if use_acled else None
    acled_lag = 0
    if acled is not None and not acled.empty:
        acled_lag = max(0, (date.today() - pd.to_datetime(acled["event_date"]).max().date()).days)
        print(f"ACLED: {len(acled):,} eventos (atraso {acled_lag} dias)", flush=True)

    raion_ref = raion_context.load_reference(data_dir, use_acled=True) if use_acled else None
    use_gdelt = config.get("validation_gdelt", True)
    gdelt_cache = data_dir / "_downloads" / "gdelt"

    parts = []
    for start, days in windows(years):
        raw = download_window(map_key, datasets, config["firms_bbox"], start, days, cache_dir)
        if raw.empty:
            continue
        raw = add_admin(raw, config["country_iso3"], cache_dir=data_dir / "_downloads" / "geoboundaries")
        if raw.empty:
            continue
        gdelt = None
        if use_gdelt:
            gdelt = gdelt_mod.fetch_range(start - timedelta(days=2), start + timedelta(days=days + 1), gdelt_cache, verbose=False)
        fires = enrich(raw, ucdp, plants, built, population, config, baseline_cells=baseline,
                       lag_days=lag_days, acled=acled, acled_lag_days=acled_lag, gdelt=gdelt,
                       raion_ref=raion_ref)
        # Cego ao rótulo: o signature_engine promove focos com UCDP_Match;
        # na validação esconde-se essa informação e repõe-se depois.
        hidden = [c for c in ("UCDP_Covered", "ACLED_Covered") if c in fires]
        saved = fires[hidden].copy()
        fires[hidden] = False
        fires = compute_signature(fires, use_calibration=False)
        fires[hidden] = saved
        fires["window"] = start.isoformat()
        parts.append(fires)
        print(
            f"{start}: {len(fires):,} focos, {fires['UCDP_Match'].mean():.1%} coincidem com UCDP, "
            f"{(fires['Signature_Class'] == ATTACK).sum():,} indícios",
            flush=True,
        )
    events = pd.concat(parts, ignore_index=True)
    events["year"] = pd.to_datetime(events["acq_date"]).dt.year
    # Rótulo: coincidência com UCDP ou, se houver, com ACLED.
    label = events["UCDP_Match"].astype(bool)
    if "ACLED_Match" in events:
        label = label | events["ACLED_Match"].fillna(False).astype(bool)
    events["label"] = label.astype(int)
    features = MODEL_FEATURES + (["acled_conflict"] if "ACLED_Match" in events else [])
    keep = [c for c in events.columns if not c.startswith("Signature_Evidence")]
    events[keep].to_parquet(data_dir / "validation_events.parquet", index=False)

    base_rate = events["label"].mean()
    # Treino: todos os anos menos o último; teste: o último ano (fora da amostra).
    train = events[events["year"] != years[-1]] if len(years) > 1 else events
    test = events[events["year"] == years[-1]]
    # Score heurístico (pesos fixos) só para comparação.
    events["Heuristic_Score"] = attack_score(events)[0]
    auc_heuristic = roc_auc_score(test["label"], attack_score(test)[0])
    auc_dist_only = roc_auc_score(test["label"], -test["UCDP_Recent_Dist_km"].replace(np.inf, 1e6))

    # Modelo logístico: ajustado nos anos de treino, testado no último.
    def fit_model(frame, features=features):
        X = model_features(frame)[features].to_numpy(dtype=float)
        mean, std = X.mean(axis=0), X.std(axis=0)
        std[std == 0] = 1.0
        lr = LogisticRegression(max_iter=2000).fit((X - mean) / std, frame["label"])
        return {"features": features, "mean": mean.tolist(), "std": std.tolist(),
                "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0])}

    def evaluate(feats):
        m = fit_model(train, feats)
        tr = model_predict(train, m).to_numpy()
        te = model_predict(test, m).to_numpy()
        _, iso_ = fit_bins(tr, train["label"].to_numpy())
        prob = iso_.predict(te)
        mask = prob >= 0.4
        return {
            "model": m, "iso": iso_, "test_score": te,
            "auc": roc_auc_score(test["label"], te) if test["label"].nunique() > 1 else float("nan"),
            "prec40": float(test["label"].to_numpy()[mask].mean()) if mask.any() else float("nan"),
            "n40": int(mask.sum()),
            "order": test["label"].to_numpy()[np.argsort(-te)],
        }

    def prec_at(ev, n):
        return float(ev["order"][:n].mean()) if n else float("nan")

    # Comparação com e sem GDELT (variável experimental).
    base_eval = evaluate(features)
    gdelt_eval = None
    gdelt_in_model = False
    if "GDELT_Match" in events:
        gdelt_eval = evaluate(features + ["gdelt_near", "gdelt_articles"])
        gdelt_in_model = (gdelt_eval["auc"] >= base_eval["auc"] + 0.005) and (gdelt_eval["prec40"] >= base_eval["prec40"] - 0.005)
        print(
            f"Sem GDELT: AUC {base_eval['auc']:.3f}, >=40% {base_eval['prec40']:.1%} ({base_eval['n40']}) | "
            f"Com GDELT: AUC {gdelt_eval['auc']:.3f}, >=40% {gdelt_eval['prec40']:.1%} ({gdelt_eval['n40']}) -> "
            f"{'GDELT entra no modelo' if gdelt_in_model else 'GDELT fica fora do modelo'}",
            flush=True,
        )
        gdelt_rate = float(events.loc[events["GDELT_Match"].astype(bool), "label"].mean())
        gdelt_rate_no = float(events.loc[~events["GDELT_Match"].astype(bool), "label"].mean())
    chosen = gdelt_eval if gdelt_in_model else base_eval
    if gdelt_in_model:
        features = features + ["gdelt_near", "gdelt_articles"]

    # Comparação com e sem ACLED por raion (HDX, mês anterior).
    raion_eval = None
    raion_in_model = False
    raion_prev = chosen
    if "Raion_PV_Events_M1" in events and events["Raion_PV_Events_M1"].notna().any():
        raion_eval = evaluate(features + ["raion_pv", "raion_civ"])
        # Critério justo: precisão com o MESMO número de focos assinalados.
        n_ref = chosen["n40"]
        raion_eq = prec_at(raion_eval, n_ref)
        raion_in_model = (raion_eval["auc"] >= chosen["auc"] + 0.005) and (raion_eq >= chosen["prec40"] - 0.005)
        print(
            f"Sem raion: AUC {chosen['auc']:.3f}, >=40% {chosen['prec40']:.1%} ({chosen['n40']}) | "
            f"Com raion: AUC {raion_eval['auc']:.3f}, >=40% {raion_eval['prec40']:.1%} ({raion_eval['n40']}), "
            f"mesmos {n_ref} focos {raion_eq:.1%} -> "
            f"{'ACLED por raion entra no modelo' if raion_in_model else 'ACLED por raion fica fora do modelo'}",
            flush=True,
        )
        pv = pd.to_numeric(events["Raion_PV_Events_M1"], errors="coerce").fillna(0)
        raion_rates = (
            events.assign(faixa=pd.cut(pv, [-1, 0, 5, 20, 50, 1e9], labels=["0", "1-5", "6-20", "21-50", ">50"]))
            .groupby("faixa", observed=True)["label"].agg(focos="size", taxa="mean").reset_index()
        )
        if raion_in_model:
            chosen = raion_eval
            features = features + ["raion_pv", "raion_civ"]
    model_train, iso, test_score = chosen["model"], chosen["iso"], chosen["test_score"]
    auc_test = chosen["auc"]
    test = test.assign(Attack_Score=test_score)

    model = fit_model(events, features)  # versão final, com todos os anos
    events["Attack_Score"] = model_predict(events, model)
    auc_all = roc_auc_score(events["label"], events["Attack_Score"])
    # Regra antiga: distância a qualquer evento UCDP (qualquer ano, inclui futuro).
    auc_old = roc_auc_score(events["label"], -events["UCDP_Dist_km"].clip(upper=500))
    bins_all, _ = fit_bins(events["Attack_Score"].to_numpy(), events["label"].to_numpy())

    test_pred = iso.predict(test_score)
    test_cal = pd.DataFrame({"pred": test_pred, "label": test["label"].to_numpy()})
    test_cal["faixa"] = pd.cut(test_cal["pred"], [0, 0.05, 0.1, 0.2, 0.4, 1.0], include_lowest=True).astype(str)
    calib_test = test_cal.groupby("faixa").agg(focos=("label", "size"), prev_media=("pred", "mean"), taxa_real=("label", "mean")).reset_index()

    test_prob = iso.predict(test_score)
    thresholds = {}
    for thr in (0.2, 0.4, 0.55):
        mask = test_prob >= thr
        thresholds[thr] = {"focos": int(mask.sum()), "taxa": float(test["label"].to_numpy()[mask].mean()) if mask.any() else float("nan")}
    top = test.sort_values("Attack_Score", ascending=False)  # fora da amostra
    precision_at = {}
    for k in (50, 100, 250, 500, 1000):
        if len(top) >= k:
            precision_at[k] = float(top.head(k)["label"].mean())

    by_class = rate_table(events, "Signature_Class")
    by_conf = rate_table(events[events["Signature_Class"] == ATTACK], "Signature_Confidence")
    factors = []
    for name, mask in {
        "Conflito nos 90 dias antes (<=15 km)": events["Is_Conflict"].astype(bool),
        "Visto por >= 2 sensores": events["N_Sensors"] >= 2,
        "Noite": events["daynight"].astype(str).str.upper() == "N",
        "Célula industrial pré-guerra": events["Baseline_Industrial"].astype(bool),
        "Célula agrícola sazonal pré-guerra": events["Baseline_Seasonal"].astype(bool),
        "Foco isolado (1 dia)": events["Persistence_Days"] <= 1,
        "Zona urbana": events["Zone_Type"] == "Zona Urbana",
    }.items():
        factors.append(
            {
                "fator": name,
                "focos_com": int(mask.sum()),
                "taxa_com": float(events.loc[mask, "label"].mean()) if mask.any() else float("nan"),
                "taxa_sem": float(events.loc[~mask, "label"].mean()) if (~mask).any() else float("nan"),
            }
        )
    factors = pd.DataFrame(factors)
    factors["lift"] = factors["taxa_com"] / factors["taxa_sem"]

    calibration = {
        "created": date.today().isoformat(),
        "years": years,
        "datasets": datasets,
        "label": f"UCDP a <= {config.get('match_distance_km', 10)} km e +-{config.get('match_days', 2)} dias",
        "lag_days_simulated": lag_days,
        "n_events": int(len(events)),
        "base_rate": float(base_rate),
        "auc_all": float(auc_all),
        "auc_test": float(auc_test),
        "auc_old_rule": float(auc_old),
        "precision_at_k": precision_at,
        "auc_test_heuristic": float(auc_heuristic),
        "auc_test_distance_only": float(auc_dist_only),
        "model": model,
        "gdelt_in_model": bool(gdelt_in_model),
        "raion_in_model": bool(raion_in_model),
        "raion_comparison": None if raion_eval is None else {
            "auc_test_without": raion_prev["auc"], "auc_test_with": raion_eval["auc"],
            "prec40_without": raion_prev["prec40"], "prec40_with": raion_eval["prec40"],
            "n40_without": raion_prev["n40"], "n40_with": raion_eval["n40"],
            "prec_same_n_with": raion_eq,
            "prec_top500_without": prec_at(raion_prev, 500), "prec_top500_with": prec_at(raion_eval, 500),
        },
        "gdelt_comparison": None if gdelt_eval is None else {
            "auc_test_without": base_eval["auc"], "auc_test_with": gdelt_eval["auc"],
            "prec40_without": base_eval["prec40"], "prec40_with": gdelt_eval["prec40"],
            "n40_without": base_eval["n40"], "n40_with": gdelt_eval["n40"],
            "rate_when_gdelt_match": gdelt_rate, "rate_when_no_gdelt_match": gdelt_rate_no,
        },
        "attack_threshold": 0.40,
        "high_threshold": 0.55,
        "test_thresholds": {str(k): v for k, v in thresholds.items()},
        "bins": bins_all,
    }
    (data_dir / "signature_calibration.json").write_text(json.dumps(calibration, indent=2, ensure_ascii=False), encoding="utf-8")

    bins_df = pd.DataFrame(bins_all).rename(columns={"rate_raw": "taxa_bruta", "rate_calibrated": "taxa_calibrada"})
    doc = PROJECT_DIR / "docs" / "VALIDACAO_SIGNATURE.md"
    doc.write_text(
        "\n".join(
            [
                "# Validação da assinatura de ataque",
                "",
                f"Gerado por `pipeline/validate_signature.py` em {date.today().isoformat()}.",
                "",
                f"- Janelas: dias 10–19 de cada mês de {', '.join(map(str, years))}; sensores {', '.join(datasets)}.",
                f"- Focos avaliados (na Ucrânia): **{len(events):,}**.",
                f"- Rótulo: {calibration['label']}. O UCDP só tem eventos com mortos, por isso as taxas são um limite inferior.",
                f"- Atraso UCDP simulado no contexto de conflito: {lag_days} dias.",
                f"- Taxa de base (qualquer foco coincide com UCDP): **{base_rate:.1%}**.",
                f"- AUC do Attack_Score: {auc_all:.3f} (todos), {auc_test:.3f} (teste em {years[-1]}, treino em {', '.join(map(str, years[:-1]))}).",
                f"- AUC da regra antiga (distância a qualquer evento UCDP, inclui eventos futuros): {auc_old:.3f}.",
                f"- No teste: score heurístico de pesos fixos {auc_heuristic:.3f}; só a distância ao conflito recente {auc_dist_only:.3f}.",
                "",
                *([] if gdelt_eval is None else [
                    "## GDELT (experimental): com vs sem, teste fora da amostra",
                    "",
                    f"- Sem GDELT: AUC {base_eval['auc']:.3f}; focos >= 40%: {base_eval['n40']:,}, {base_eval['prec40']:.1%} confirmados.",
                    f"- Com GDELT: AUC {gdelt_eval['auc']:.3f}; focos >= 40%: {gdelt_eval['n40']:,}, {gdelt_eval['prec40']:.1%} confirmados.",
                    f"- Focos com notícia GDELT a <= 10 km e +-2 dias: {gdelt_rate:.1%} confirmados pelo UCDP; sem notícia: {gdelt_rate_no:.1%}.",
                    f"- Decisão: **{'GDELT entra no modelo' if gdelt_in_model else 'GDELT fica fora do modelo'}** (critério: AUC +0,005 sem perder taxa >= 40%). A coluna de confirmação fraca GDELT aparece sempre na app, à parte.",
                    "",
                ]),
                *([] if raion_eval is None else [
                    "## ACLED por raion (HDX, mês anterior): com vs sem, teste fora da amostra",
                    "",
                    f"- Sem: AUC {raion_prev['auc']:.3f}; focos >= 40%: {raion_prev['n40']:,}, {raion_prev['prec40']:.1%} confirmados.",
                    f"- Com: AUC {raion_eval['auc']:.3f}; focos >= 40%: {raion_eval['n40']:,}, {raion_eval['prec40']:.1%} confirmados.",
                    f"- Com os mesmos {raion_prev['n40']:,} focos mais suspeitos: {raion_prev['prec40']:.1%} sem vs {raion_eq:.1%} com. Top 500: {prec_at(raion_prev, 500):.1%} vs {prec_at(raion_eval, 500):.1%}.",
                    f"- Decisão: **{'entra no modelo' if raion_in_model else 'fica fora do modelo'}** (critério: AUC +0,005 e precisão igual ou melhor com o mesmo número de focos).",
                    "",
                    "Taxa de confirmação UCDP por eventos ACLED no raion no mês anterior:",
                    "",
                    md_table(raion_rates.assign(faixa=raion_rates['faixa'].astype(str))),
                    "",
                ]),
                "## Coeficientes do modelo (variáveis padronizadas)",
                "",
                md_table(pd.DataFrame({"variavel": model["features"], "coeficiente": model["coef"]})),
                "",
                "## Precisão nos focos com score mais alto (teste, fora da amostra)",
                "",
                md_table(pd.DataFrame({"top_k": list(precision_at), "taxa_coincidencia": list(precision_at.values())})),
                "",
                "## Limiares de probabilidade (teste 2025, fora da amostra)",
                "",
                "A app marca como 🎯 Indício de Ataque os focos com probabilidade >= 40% (confiança Alta >= 55%).",
                "",
                md_table(pd.DataFrame([{"limiar": f">= {100*k:.0f}%", "focos": v["focos"], "taxa_coincidencia": v["taxa"]} for k, v in thresholds.items()])),
                "",
                "## Por classe de assinatura (regras heurísticas, sem o modelo)",
                "",
                md_table(by_class),
                "",
                "## Indícios de ataque, por nível de confiança",
                "",
                md_table(by_conf),
                "",
                "## Peso de cada fator (taxa com / sem)",
                "",
                md_table(factors),
                "",
                "## Calibração (score -> probabilidade de coincidência UCDP)",
                "",
                md_table(bins_df),
                "",
                "## Teste fora da amostra (calibrado nos anos anteriores, medido no último)",
                "",
                md_table(calib_test),
                "",
                "## Como ler",
                "",
                "`Prob_Confirmacao_UCDP` na app é a taxa histórica com que focos com o mesmo score",
                "coincidiram com um evento UCDP confirmado. Não é a probabilidade de ter havido um",
                "bombardeamento (pode haver ataques sem mortos, que o UCDP não regista), nem",
                "garante nada sobre um foco individual.",
            ]
        ),
        encoding="utf-8",
    )
    print(f"Validação: {len(events):,} focos; base {base_rate:.1%}; AUC {auc_all:.3f} (teste {auc_test:.3f}); regra antiga {auc_old:.3f}")
    print(f"Precisão top-k: {precision_at}")


if __name__ == "__main__":
    main()
