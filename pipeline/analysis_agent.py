"""
analysis_agent.py

Agente de análise que junta as fontes já preparadas pelo pipeline
(FIRMS+UCDP+GHS+centrais via mce_core.py, ACLED via import_agent.py) para
apontar, de forma transparente e auditável, quais os locais com maior
indício de ataque/impacto e maior risco combinado.

Diferença em relação a abrir o app.py e olhar para o mapa: este agente
produz um RANKING gravado em ficheiro (JSON + texto), pensado para
consulta rápida, alertas, ou para alimentar outra ferramenta — sem
precisar do dashboard aberto.

==========================================================================
O que o ranking é, e o que NÃO é
==========================================================================
`composite_score` é uma combinação heurística transparente de três peças
já existentes no projeto, cada uma com as suas limitações documentadas:

1. Signature_Class (mce_engine/signature_engine.py) — heurística de
   persistência temporal e densidade de FRP. NÃO validada/calibrada.
2. mce_risk_index (mce_engine/mce_core.py) — índice multicritério de
   proximidade a conflito/infraestrutura. NÃO é probabilidade estatística.
3. Contexto ACLED (pipeline/import_agent.py) — eventos de conflito/
   violência contra civis já reportados na mesma oblast/mês. Aumenta
   confiança quando há corroboração externa, mas é uma agregação mensal
   por oblast (grão largo), não uma confirmação pontual do evento.

`composite_score` continua a ser uma PISTA a investigar, nunca uma prova.
Cada linha do ranking inclui `Evidence`, o texto combinado das três peças,
para permitir auditoria manual.

Uso:
    py -3.11 pipeline\\analysis_agent.py                     # ranking top 20, grava relatório
    py -3.11 pipeline\\analysis_agent.py --top 50             # top 50
    py -3.11 pipeline\\analysis_agent.py --min-signature attack  # só "Indício de Ataque/Impacto"
    py -3.11 pipeline\\analysis_agent.py --experimental-gtwr  # + camada exploratória GTWR (opcional)
    py -3.11 pipeline\\analysis_agent.py --query "quais os locais mais preocupantes em Donetsk?"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from common import load_config, load_dotenv

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PIPELINE_DIR.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from mce_engine.signature_engine import compute_signature  # noqa: E402

# =====================================================================
# Pesos do ranking — heurísticos e documentados, não otimizados/treinados
# =====================================================================
SIGNATURE_WEIGHT = {
    "🎯 Indicio de Ataque/Impacto": 1.00,
    "🏭 Incendio Prolongado em Zona Critica": 0.45,
    "❓ Indeterminado (evidencia insuficiente)": 0.15,
    "🔥 Foco Termico Nao Classificado": 0.05,
    "🌾 Provavel Queima Agricola/Florestal": 0.00,
}

# Com contexto ACLED disponível: 50% assinatura, 35% MCE, 15% ACLED.
# Sem ACLED (fonte ainda não importada): redistribuído para 60/40.
COMPOSITE_WEIGHTS_WITH_ACLED = {"signature": 0.50, "mce": 0.35, "acled": 0.15}
COMPOSITE_WEIGHTS_NO_ACLED = {"signature": 0.60, "mce": 0.40, "acled": 0.0}

ACLED_EVENT_COLUMNS = [
    "civilian_targeting_events",
    "political_violence_events",
    "demonstration_events",
]

# GeoBoundaries usa "<Nome> Oblast"; ACLED usa só "<Nome>", com alguns
# nomes divergentes (ex: Crimeia). Mapa manual para os casos conhecidos.
ADM1_TO_ACLED_ALIASES = {
    "Autonomous Republic of Crimea": "Crimea",
    "Sevastopol": "Sevastopol",
    "Kyiv City": "Kyiv",
}


def _normalize_adm1_to_acled(adm1: str) -> str:
    if not isinstance(adm1, str):
        return adm1
    if adm1 in ADM1_TO_ACLED_ALIASES:
        return ADM1_TO_ACLED_ALIASES[adm1]
    return adm1[:-7] if adm1.endswith(" Oblast") else adm1


# =====================================================================
# Preparação: signature + MCE (reaproveita cache se estiver atual)
# =====================================================================
def load_base_dataframe(config) -> pd.DataFrame:
    """Carrega o parquet analítico e garante as colunas de assinatura e MCE.

    Reaproveita ukraine_mce_results_v3.parquet se já existir e estiver
    atualizado (mesma lógica do mce_core.load_or_process_mce); caso
    contrário recalcula a partir do parquet analítico bruto.
    """
    data_dir = config["output_data_dir"]
    mce_cache = data_dir / "ukraine_mce_results_v3.parquet"
    analytics_path = data_dir / "ukraine_analytics_osint.parquet"

    if not analytics_path.exists():
        raise FileNotFoundError(
            f"{analytics_path} não existe. Corra o pipeline (import_agent.py "
            "--only firms,ucdp,reference,analytics) antes do analysis_agent.py."
        )

    if mce_cache.exists() and mce_cache.stat().st_mtime >= analytics_path.stat().st_mtime:
        df = pd.read_parquet(mce_cache)
    else:
        # Sem centrais/aeroportos/portos/ferrovias carregados aqui de propósito:
        # este agente consome o cache já preparado por 05_build_mce.py. Se o
        # cache não existir, orienta a correr essa etapa em vez de duplicar a
        # lógica geoespacial completa.
        raise FileNotFoundError(
            f"{mce_cache} não existe ou está desatualizado. Corra "
            "'py -3.11 pipeline\\import_agent.py --only mce' antes do analysis_agent.py."
        )

    if "Signature_Class" not in df.columns:
        df = compute_signature(df)
    return df


def load_acled_monthly(config) -> pd.DataFrame | None:
    acled_path = config["output_data_dir"] / "ukraine_acled_monthly.parquet"
    if not acled_path.exists():
        return None
    return pd.read_parquet(acled_path)


# =====================================================================
# Contexto ACLED por (oblast, mês, ano)
# =====================================================================
def attach_acled_context(df: pd.DataFrame, acled_df: pd.DataFrame | None) -> pd.DataFrame:
    """Junta contexto ACLED agregado por (oblast normalizada, mês, ano).

    Junção deliberadamente ao nível da oblast (Admin1), não do município:
    os nomes de Admin2 do GeoBoundaries e do ACLED usam convenções
    diferentes (ex: "Bakhmutskyi" vs "Bakhmutskyi Raion") e não são
    fiáveis para correspondência automática. Ao nível da oblast, o
    GeoBoundaries ADM1 e o Admin1 do ACLED correspondem de forma direta
    (a menos das exceções em ADM1_TO_ACLED_ALIASES).
    """
    out = df.copy()
    for col in ACLED_EVENT_COLUMNS:
        out[f"acled_{col}"] = 0.0
    out["acled_context"] = "sem dados ACLED"

    if acled_df is None or acled_df.empty:
        return out

    acled_by_oblast_month = (
        acled_df.groupby(["Admin1", "Month", "Year"], dropna=False)[ACLED_EVENT_COLUMNS]
        .sum(numeric_only=True)
        .reset_index()
    )
    acled_by_oblast_month["Year"] = acled_by_oblast_month["Year"].astype(str)

    acq_date = pd.to_datetime(out["acq_date"], errors="coerce")
    out["_acled_month"] = acq_date.dt.strftime("%B")
    out["_acled_year"] = acq_date.dt.year.astype("Int64").astype(str)
    out["_acled_admin1"] = out["ADM1_Estado_Distrito"].map(_normalize_adm1_to_acled)

    merged = out.merge(
        acled_by_oblast_month.rename(columns={"Admin1": "_acled_admin1", "Month": "_acled_month", "Year": "_acled_year"}),
        left_on=["_acled_admin1", "_acled_month", "_acled_year"],
        right_on=["_acled_admin1", "_acled_month", "_acled_year"],
        how="left",
        suffixes=("", "_acled"),
    )
    for col in ACLED_EVENT_COLUMNS:
        merged[f"acled_{col}"] = pd.to_numeric(merged[col], errors="coerce").fillna(0.0)
        merged = merged.drop(columns=[col])

    has_context = merged[[f"acled_{c}" for c in ACLED_EVENT_COLUMNS]].sum(axis=1) > 0
    merged["acled_context"] = np.where(
        has_context,
        (
            "ACLED " + merged["_acled_admin1"].astype(str) + "/" + merged["_acled_month"].astype(str)
            + " " + merged["_acled_year"].astype(str)
            + ": ataques_civis=" + merged["acled_civilian_targeting_events"].astype(int).astype(str)
            + ", violencia_politica=" + merged["acled_political_violence_events"].astype(int).astype(str)
        ),
        "sem eventos ACLED correspondentes",
    )
    merged = merged.drop(columns=["_acled_month", "_acled_year", "_acled_admin1"])
    return merged


def _acled_corroboration_score(df: pd.DataFrame) -> pd.Series:
    total = df[[f"acled_{c}" for c in ACLED_EVENT_COLUMNS]].sum(axis=1)
    upper = float(total.quantile(0.99)) if len(total) else 0.0
    if not np.isfinite(upper) or upper <= 0:
        return pd.Series(0.0, index=df.index)
    return (np.log1p(total.clip(upper=upper)) / np.log1p(upper)).clip(0.0, 1.0)


# =====================================================================
# Ranking determinístico
# =====================================================================
def rank_risk_candidates(df: pd.DataFrame, acled_available: bool, top_n: int = 20, min_signature: str | None = None) -> pd.DataFrame:
    out = df.copy()
    out["_signature_weight"] = out["Signature_Class"].map(SIGNATURE_WEIGHT).fillna(0.05)
    out["_mce_component"] = pd.to_numeric(out.get("mce_risk_index", 0.0), errors="coerce").fillna(0.0).clip(0.0, 1.0)
    out["_acled_component"] = _acled_corroboration_score(out) if acled_available else 0.0

    weights = COMPOSITE_WEIGHTS_WITH_ACLED if acled_available else COMPOSITE_WEIGHTS_NO_ACLED
    out["composite_score"] = (
        weights["signature"] * out["_signature_weight"]
        + weights["mce"] * out["_mce_component"]
        + weights["acled"] * out["_acled_component"]
    ).clip(0.0, 1.0)

    if min_signature == "attack":
        out = out[out["Signature_Class"] == "🎯 Indicio de Ataque/Impacto"]
    elif min_signature == "critical":
        out = out[
            out["Signature_Class"].isin(
                ["🎯 Indicio de Ataque/Impacto", "🏭 Incendio Prolongado em Zona Critica"]
            )
        ]

    ranked = out.sort_values("composite_score", ascending=False).head(top_n).copy()
    ranked["Evidence"] = ranked.apply(
        lambda row: f"{row.get('Signature_Evidence', '')} | {row.get('acled_context', '')}", axis=1
    )
    columns = [
        "Fire_ID",
        "latitude",
        "longitude",
        "ADM1_Estado_Distrito",
        "acq_date",
        "Signature_Class",
        "Signature_Confidence",
        "mce_risk_index",
        "risk_level",
        "main_factor",
        "composite_score",
        "Evidence",
    ]
    columns = [c for c in columns if c in ranked.columns]
    return ranked[columns].reset_index(drop=True)


def format_ranking_report(ranked: pd.DataFrame, acled_available: bool) -> str:
    lines = [
        f"=== Ranking de risco ({len(ranked)} locais) ===",
        f"Contexto ACLED: {'incluído' if acled_available else 'não disponível — corra import_agent.py --only acled'}",
        "",
    ]
    for position, row in enumerate(ranked.itertuples(index=False), start=1):
        row_dict = row._asdict()
        lines.append(
            f"{position}. score={row_dict.get('composite_score', 0):.3f} | "
            f"{row_dict.get('Signature_Class', '?')} | "
            f"{row_dict.get('ADM1_Estado_Distrito', '?')} | "
            f"{row_dict.get('acq_date', '?')} | "
            f"risco_MCE={row_dict.get('mce_risk_index', 0):.3f} ({row_dict.get('risk_level', '?')}) | "
            f"lat={row_dict.get('latitude', '?'):.4f}, lon={row_dict.get('longitude', '?'):.4f}"
        )
        lines.append(f"   evidência: {row_dict.get('Evidence', '')}")
    return "\n".join(lines)


def save_ranking(ranked: pd.DataFrame, config, acled_available: bool) -> dict:
    data_dir = config["output_data_dir"]
    json_path = data_dir / "ukraine_risk_ranking.json"
    txt_path = data_dir / "ukraine_risk_ranking.txt"

    payload = {
        "acled_available": acled_available,
        "count": len(ranked),
        "candidates": json.loads(ranked.to_json(orient="records", date_format="iso")),
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    txt_path.write_text(format_ranking_report(ranked, acled_available), encoding="utf-8")
    return {"json": str(json_path), "txt": str(txt_path)}


# =====================================================================
# Camada experimental GTWR (opcional, exploratória, não entra no ranking)
# =====================================================================
GTWR_INSTALL_NOTE = (
    "mgtwr não está instalado ou falhou a importar. Para ativar: "
    'pip install "setuptools<66" mgtwr --break-system-packages '
    "(o setup.py do mgtwr é incompatível com versões recentes do setuptools)."
)


def run_experimental_gtwr(df: pd.DataFrame, sample_max: int = 800) -> dict:
    """Camada exploratória: como a relação entre FRP_Density e
    (Persistence_Days, UCDP_Dist_km, Urban_Density) varia no espaço e no
    tempo. NÃO participa do composite_score nem do ranking principal —
    serve só para inspecionar se as regras do signature_engine.py deviam
    variar por região/período.

    Limitação importante: a janela FIRMS carregada tem tipicamente só
    alguns dias (ver docs/METODOLOGIA_SIGNATURE.md), por isso a dimensão
    temporal do GTWR fica quase toda comprimida — o valor real desta
    camada cresce se um dia o FIRMS passar a ser consultado com um
    histórico mais longo (dias/meses) em vez de só a janela NRT curta.
    """
    try:
        from mgtwr.model import GTWR
    except Exception as exc:  # pragma: no cover - ambiente sem mgtwr
        return {"status": "skipped", "reason": f"{GTWR_INSTALL_NOTE} (erro: {exc})"}

    needed = ["latitude", "longitude", "acq_date", "UCDP_Dist_km", "Urban_Density", "Persistence_Days", "FRP_Density"]
    d = df.dropna(subset=[c for c in needed if c in df.columns]).copy()
    d = d[np.isfinite(pd.to_numeric(d["FRP_Density"], errors="coerce"))]
    if len(d) < 30:
        return {"status": "skipped", "reason": f"apenas {len(d)} eventos válidos, mínimo 30 para GTWR"}

    if len(d) > sample_max:
        d = d.sample(n=sample_max, random_state=42)

    coords = d[["latitude", "longitude"]].to_numpy(dtype=float)
    t0 = pd.to_datetime(d["acq_date"]).min()
    t = (pd.to_datetime(d["acq_date"]) - t0).dt.days.to_numpy(dtype=float).reshape(-1, 1)
    predictors = ["Persistence_Days", "UCDP_Dist_km", "Urban_Density"]
    X = d[predictors].to_numpy(dtype=float)
    y = pd.to_numeric(d["FRP_Density"], errors="coerce").to_numpy(dtype=float).reshape(-1, 1)

    # bw/tau fixos e não otimizados — diagnóstico rápido, não pesquisa
    # calibrada. Para uso científico, usar mgtwr.sel.SearchGTWRParameter.
    try:
        model = GTWR(coords, t, X, y, bw=50, tau=1.0, kernel="gaussian", fixed=True, constant=True)
        result = model.fit()
    except Exception as exc:  # pragma: no cover - falhas numericas dependem dos dados
        return {"status": "error", "reason": str(exc)}

    betas = pd.DataFrame(result.betas, columns=["intercept"] + predictors, index=d.index)
    betas["ADM1_Estado_Distrito"] = d["ADM1_Estado_Distrito"].to_numpy()
    by_oblast = betas.groupby("ADM1_Estado_Distrito")[predictors].mean().reset_index()

    return {
        "status": "ok",
        "n_eventos_usados": len(d),
        "bw_fixo": 50,
        "tau_fixo": 1.0,
        "global_R2": float(result.R2),
        "coeficientes_locais_por_oblast_media": json.loads(by_oblast.to_json(orient="records")),
        "aviso": (
            "Exploratório. bw/tau não otimizados. Janela temporal FIRMS curta "
            "limita a componente temporal. Não usar como classificador."
        ),
    }


# =====================================================================
# Agente smolagents opcional
# =====================================================================
def _build_llm_model():
    try:
        from smolagents import LiteLLMModel
    except Exception:
        return None
    if os.getenv("ANTHROPIC_API_KEY"):
        return LiteLLMModel(model_id=os.getenv("SMOLAGENTS_MODEL_ID", "anthropic/claude-sonnet-4-5"))
    if os.getenv("OPENAI_API_KEY"):
        return LiteLLMModel(model_id=os.getenv("SMOLAGENTS_MODEL_ID", "gpt-4o-mini"))
    if os.getenv("HF_TOKEN"):
        try:
            from smolagents import InferenceClientModel
            return InferenceClientModel(token=os.getenv("HF_TOKEN"))
        except Exception:
            return None
    return None


def run_with_agent(query: str, df: pd.DataFrame, acled_available: bool):
    """Devolve a resposta do agente, ou None se não houver modelo configurado
    (quem chamar deve cair para o relatório determinístico nesse caso)."""
    model = _build_llm_model()
    if model is None:
        return None

    from smolagents import CodeAgent, tool

    @tool
    def ranking_de_risco(top_n: int, min_signature: str) -> str:
        """Devolve o ranking dos locais com maior indício de ataque/risco.

        Args:
            top_n: quantos locais devolver.
            min_signature: "all", "attack" (só indício de ataque/impacto)
                ou "critical" (ataque + incêndio prolongado em zona crítica).
        """
        filtro = None if min_signature == "all" else min_signature
        ranked = rank_risk_candidates(df, acled_available, top_n=top_n, min_signature=filtro)
        return format_ranking_report(ranked, acled_available)

    @tool
    def explicar_local(fire_id: str) -> str:
        """Explica a evidência completa de um local específico pelo Fire_ID."""
        row = df[df["Fire_ID"] == fire_id]
        if row.empty:
            return f"Fire_ID {fire_id} não encontrado."
        row = row.iloc[0]
        return (
            f"{row.get('Signature_Class', '?')} em {row.get('ADM1_Estado_Distrito', '?')}, "
            f"{row.get('acq_date', '?')}. mce_risk_index={row.get('mce_risk_index', 0):.3f} "
            f"({row.get('risk_level', '?')}, fator principal: {row.get('main_factor', '?')}). "
            f"{row.get('Signature_Evidence', '')} | {row.get('acled_context', '')}"
        )

    tools = [ranking_de_risco, explicar_local]
    agent = CodeAgent(tools=tools, model=model, max_steps=8)
    instrucoes = (
        "És um agente de análise de risco para um projeto OSINT sobre a "
        "Ucrânia. Usa ranking_de_risco para veres os locais com maior "
        "indício de ataque/impacto e risco combinado, e explicar_local "
        "para detalhar um local específico pelo Fire_ID. Lembra sempre "
        "ao utilizador que composite_score é uma pista heurística a "
        "investigar, nunca uma prova de bombardeamento. Responde em "
        "português europeu.\n\n"
        f"Pedido do utilizador: {query}"
    )
    return agent.run(instrucoes)


# =====================================================================
# CLI
# =====================================================================
def main():
    load_dotenv()
    config = load_config()

    parser = argparse.ArgumentParser(description="Agente de análise de risco do projeto Ukraine OSINT.")
    parser.add_argument("--top", type=int, default=20, help="Quantos locais incluir no ranking (default: 20).")
    parser.add_argument(
        "--min-signature",
        choices=["all", "attack", "critical"],
        default="all",
        help="Filtra por classe de assinatura antes de ordenar (default: all).",
    )
    parser.add_argument(
        "--experimental-gtwr",
        action="store_true",
        help="Corre também a camada exploratória GTWR (requer mgtwr instalado). Não afeta o ranking.",
    )
    parser.add_argument(
        "--query",
        type=str,
        default=None,
        help="Instrução em linguagem natural para o agente smolagents (requer ANTHROPIC_API_KEY/OPENAI_API_KEY/HF_TOKEN).",
    )
    args = parser.parse_args()

    df = load_base_dataframe(config)
    acled_df = load_acled_monthly(config)
    acled_available = acled_df is not None
    df = attach_acled_context(df, acled_df)

    if args.query:
        response = run_with_agent(args.query, df, acled_available)
        if response is not None:
            print("\n=== Resposta do agente ===")
            print(response)
            return
        print(
            "\n⚠️ Nenhuma chave de API configurada — a ignorar --query e a "
            "cair para o relatório determinístico."
        )

    filtro = None if args.min_signature == "all" else args.min_signature
    ranked = rank_risk_candidates(df, acled_available, top_n=args.top, min_signature=filtro)
    print(format_ranking_report(ranked, acled_available))
    paths = save_ranking(ranked, config, acled_available)
    print(f"\nGravado em: {paths['json']} e {paths['txt']}")

    if args.experimental_gtwr:
        print("\n=== Camada exploratória GTWR (não afeta o ranking acima) ===")
        gtwr_result = run_experimental_gtwr(df)
        gtwr_path = config["output_data_dir"] / "ukraine_gtwr_diagnostic.json"
        gtwr_path.write_text(json.dumps(gtwr_result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(gtwr_result, ensure_ascii=False, indent=2)[:2000])
        print(f"\nGravado em: {gtwr_path}")


if __name__ == "__main__":
    main()
