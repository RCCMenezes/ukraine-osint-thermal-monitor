"""
app.py (v5)
Aplicação Dash: OSINT/MCE + AQLITY Humanitarian Intelligence + Motor de
Assinatura de Eventos (heurística incêndio vs. provável ataque/impacto).

Novidades desta versão em relação ao app_v4_humanitarian_fixed.py:

1) mce_engine/signature_engine.py — camada heurística e TRANSPARENTE que
   tenta separar focos térmicos mais consistentes com um evento pontual
   (ataque/impacto) dos mais consistentes com incêndio agrícola/florestal
   ou industrial persistente, usando densidade de FRP por área do pixel,
   persistência espaço-temporal dentro da janela FIRMS carregada, e
   cruzamento com proximidade a conflito UCDP e a infraestrutura crítica.
   NÃO é um classificador validado — ver o aviso completo no topo de
   signature_engine.py e em docs/METODOLOGIA_SIGNATURE.md. Cada evento
   inclui uma string de evidência auditável (Signature_Evidence).

2) Novo modo "🎯 Assinatura (heurística)" no seletor de modo operacional,
   com mapa colorido por Signature_Class e filtro dedicado.

3) O separador "Motor Analítico" passa a poder usar um agente smolagents
   real (CodeAgent com ferramentas Python sobre os dados filtrados) em
   vez de apenas correspondência de palavras-chave, SE a biblioteca
   smolagents estiver instalada e existir uma chave de API configurada
   (ANTHROPIC_API_KEY, OPENAI_API_KEY ou HF_TOKEN em pipeline/.env ou no
   ambiente). Caso contrário, o motor cai de volta ao mecanismo
   determinístico original — a aplicação nunca deixa de funcionar por
   falta de uma chave.

Como usar:
1) Coloque este arquivo na raiz do projeto, ao lado da pasta data/ e mce_engine/.
2) Coloque o Excel em: data/aqlity_dataset-082024_022025.xlsx
3) (Opcional, para o Motor Analítico com agente) instale smolagents e
   litellm (`pip install smolagents litellm`) e defina uma chave de API
   de ambiente, por exemplo ANTHROPIC_API_KEY, antes de executar.
4) Execute: py -3.11 app.py
"""

import os
import sys
import json
import re
import unicodedata
import flask
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import dash
from dash import dcc, html, dash_table, Input, Output, State
import dash_bootstrap_components as dbc

try:
    from mce_engine.mce_core import load_or_process_mce
except Exception:
    load_or_process_mce = None

try:
    from mce_engine.signature_engine import compute_signature, SIGNATURE_COLOR_MAP
except Exception:
    compute_signature = None
    SIGNATURE_COLOR_MAP = {}

_PIPELINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline")
if _PIPELINE_DIR not in sys.path:
    sys.path.insert(0, _PIPELINE_DIR)

try:
    from analysis_agent import attach_acled_context, rank_risk_candidates
except Exception:
    attach_acled_context = None
    rank_risk_candidates = None

# =====================================================================
# 1. CAMINHOS E CONFIGURAÇÃO
# =====================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")


def _load_dotenv(path=None):
    """Carrega pipeline/.env de forma simples (sem dependência extra),
    reaproveitando a mesma convenção do pipeline/common.py. Não sobrepõe
    variáveis já definidas no ambiente (os.environ.setdefault)."""
    env_path = path or os.path.join(BASE_DIR, "pipeline", ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()

DATA_PATH = os.path.join(DATA_DIR, "ukraine_analytics_osint.parquet")
PP_PATH = os.path.join(DATA_DIR, "ukraine_power_plants.parquet")
AIRPORTS_FILE = os.path.join(DATA_DIR, "hotosm_ukr_airports_points_geojson.geojson")
RAILWAYS_FILE = os.path.join(DATA_DIR, "hotosm_ukr_railways_lines_geojson.geojson")
PORTS_FILE = os.path.join(DATA_DIR, "hotosm_ukr_sea_ports_points_geojson.geojson")
CACHE_PATH = os.path.join(DATA_DIR, "ukraine_mce_results_v5.parquet")
MCE_ENGINE_PATH = os.path.join(BASE_DIR, "mce_engine", "mce_core.py")
SIGNATURE_ENGINE_PATH = os.path.join(BASE_DIR, "mce_engine", "signature_engine.py")
AQLITY_PATH = os.path.join(DATA_DIR, "aqlity_dataset-082024_022025.xlsx")
ACLED_PATH = os.path.join(DATA_DIR, "ukraine_acled_monthly.parquet")
ACLED_AVAILABLE = False

COLOR_MAP = {
    "🚨 Conflito Urbano - População em Risco": "#ff0000",
    "🔥 Conflito - Área Urbana": "#ff8080",
    "🔥 Conflito - Campo de Batalha": "#ff7700",
    "🏭 Incêndio/Indústria Urbana": "#555555",
    "🌾 Fogo Agrícola/Florestal": "#00ff00",
    "Outro": "#ffffff",
}

HUMANITARIAN_LEVEL_COLORS = {
    "Emergência": "#ff0000",
    "Crítico": "#ff7700",
    "Atenção": "#f1c40f",
    "Estável": "#2ecc71",
}

# =====================================================================
# 2. FUNÇÕES AUXILIARES
# =====================================================================
def load_geojson_pts(path: str) -> pd.DataFrame:
    if not os.path.exists(path):
        return pd.DataFrame()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    pts = []
    for feat in data.get("features", []):
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        if not coords:
            continue
        if gtype == "Point":
            pts.append({"latitude": coords[1], "longitude": coords[0]})
        elif gtype == "LineString":
            for p in coords:
                pts.append({"latitude": p[1], "longitude": p[0]})
        elif gtype == "MultiLineString":
            for line in coords:
                for p in line:
                    pts.append({"latitude": p[1], "longitude": p[0]})
    return pd.DataFrame(pts)


def yes_no_score(value, unknown_value=0.5) -> float:
    v = str(value).strip().lower()
    if v in {"yes", "1", "true", "available", "full", "good"}:
        return 1.0
    if v in {"partial", "limited"}:
        return 0.5
    if v in {"no", "0", "false", "poor"}:
        return 0.0
    if v in {"not_known", "unknown", "nan", "none", ""}:
        return unknown_value
    return unknown_value


def binary_col_score(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(0).clip(0, 1)


def civilian_number_to_score(value) -> float:
    """Escala 0-1 para pressão populacional."""
    v = str(value).strip().lower()
    mapping = {
        "0": 0.0,
        "less_50": 0.1,
        "50200": 0.25,
        "50_200": 0.25,
        "201500": 0.45,
        "201_500": 0.45,
        "5011000": 0.65,
        "501_1000": 0.65,
        "10012000": 0.85,
        "1001_2000": 0.85,
        "more_2000": 1.0,
    }
    return mapping.get(v, 0.3)


def frontline_risk_score(value) -> float:
    v = str(value).strip().lower()
    mapping = {
        "less_5km": 1.0,
        "5_10km": 0.65,
        "more_10km": 0.25,
    }
    return mapping.get(v, 0.4)


def classify_vulnerability(v: float) -> str:
    if v >= 0.75:
        return "Emergência"
    if v >= 0.55:
        return "Crítico"
    if v >= 0.35:
        return "Atenção"
    return "Estável"


def normalize_oblast(value) -> str:
    """Cria uma chave comum para nomes de oblasts em inglês e ucraniano."""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    key = re.sub(r"[^a-z]", "", text.lower().replace("oblast", ""))
    aliases = {
        "donetska": "donetsk",
        "kharkivska": "kharkiv",
        "dnipropetrovska": "dnipropetrovsk",
    }
    return aliases.get(key, key)


def estimate_unique_exposure(events: pd.DataFrame) -> int:
    if events.empty or "Population_Density" not in events.columns:
        return 0
    exposure = events.copy()
    exposure["exposure_lat_cell"] = pd.to_numeric(exposure["latitude"], errors="coerce").round(2)
    exposure["exposure_lon_cell"] = pd.to_numeric(exposure["longitude"], errors="coerce").round(2)
    unique_cells = exposure.groupby(["exposure_lat_cell", "exposure_lon_cell"], as_index=False)["Population_Density"].max()
    return int(pd.to_numeric(unique_cells["Population_Density"], errors="coerce").fillna(0).sum())

# =====================================================================
# 3. CARGA AQLITY / CAMADA HUMANITÁRIA
# =====================================================================
def load_aqlity(path: str = AQLITY_PATH) -> pd.DataFrame:
    if not os.path.exists(path):
        return pd.DataFrame()

    # No Excel, a linha 0 é grupo/bloco e a linha 1 contém nomes reais das colunas.
    df_h = pd.read_excel(path, sheet_name="SLAC all data", header=1)
    df_h.columns = [str(c).strip() for c in df_h.columns]
    df_h = df_h.dropna(how="all").copy()

    if "start" in df_h.columns:
        df_h["start"] = pd.to_datetime(df_h["start"], errors="coerce")
        df_h["Month_Year"] = df_h["start"].dt.to_period("M").astype(str)
    else:
        df_h["start"] = pd.NaT
        df_h["Month_Year"] = "Sem data"

    required = [
        "oblast", "rayon", "hromada", "settlement", "civilians_number", "movement_now",
        "frontline_distance", "basic_services_type/healthcare", "basic_services_type/water",
        "basic_services_type/electricity", "markets_operational", "marketplace_condition",
        "pharmacies", "banks_functional", "atm_functional", "cashless_possible",
        "road_condition", "transport_feasible",
    ]
    for col in required:
        if col not in df_h.columns:
            df_h[col] = None

    df_h["water_score"] = binary_col_score(df_h["basic_services_type/water"])
    df_h["health_score"] = binary_col_score(df_h["basic_services_type/healthcare"])
    df_h["electricity_score"] = binary_col_score(df_h["basic_services_type/electricity"])
    df_h["market_score"] = df_h["markets_operational"].apply(yes_no_score)
    df_h["market_condition_score"] = df_h["marketplace_condition"].apply(yes_no_score)
    df_h["pharmacy_score"] = df_h["pharmacies"].apply(yes_no_score)
    df_h["bank_score"] = df_h["banks_functional"].apply(yes_no_score)
    df_h["atm_score"] = df_h["atm_functional"].apply(yes_no_score)
    df_h["cashless_score"] = df_h["cashless_possible"].apply(yes_no_score)
    df_h["road_score"] = df_h["road_condition"].apply(yes_no_score)
    df_h["transport_score"] = df_h["transport_feasible"].apply(lambda x: 1.0 if str(x).strip().lower() not in {"", "nan", "none"} else 0.0)

    df_h["service_index"] = (
        df_h["water_score"] * 0.18
        + df_h["health_score"] * 0.20
        + df_h["electricity_score"] * 0.12
        + df_h["market_score"] * 0.12
        + df_h["market_condition_score"] * 0.08
        + df_h["pharmacy_score"] * 0.12
        + df_h["bank_score"] * 0.06
        + df_h["atm_score"] * 0.05
        + df_h["cashless_score"] * 0.03
        + df_h["road_score"] * 0.03
        + df_h["transport_score"] * 0.01
    ).clip(0, 1)

    df_h["population_pressure"] = df_h["civilians_number"].apply(civilian_number_to_score)
    df_h["frontline_risk"] = df_h["frontline_distance"].apply(frontline_risk_score)
    df_h["movement_risk"] = df_h["movement_now"].apply(lambda x: 1.0 if str(x).strip().lower() == "yes" else 0.0)

    df_h["humanitarian_vulnerability_index"] = (
        (1 - df_h["service_index"]) * 0.55
        + df_h["frontline_risk"] * 0.20
        + df_h["population_pressure"] * 0.15
        + df_h["movement_risk"] * 0.10
    ).clip(0, 1)

    df_h["humanitarian_level"] = df_h["humanitarian_vulnerability_index"].apply(classify_vulnerability)
    df_h["humanitarian_priority_score"] = (df_h["humanitarian_vulnerability_index"] * 100).round(1)
    return df_h


df_humanitarian = load_aqlity()

# =====================================================================
# 4. CARGA OSINT / MCE / ASSINATURA
# =====================================================================
def load_osint_data():
    if not os.path.exists(DATA_PATH):
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    df_raw = pd.read_parquet(DATA_PATH)
    df_pp_local = pd.read_parquet(PP_PATH) if os.path.exists(PP_PATH) else pd.DataFrame()
    air_local = load_geojson_pts(AIRPORTS_FILE)
    port_local = load_geojson_pts(PORTS_FILE)

    if load_or_process_mce is not None:
        try:
            df_local = load_or_process_mce(
                CACHE_PATH,
                [DATA_PATH, PP_PATH, AIRPORTS_FILE, PORTS_FILE, RAILWAYS_FILE, MCE_ENGINE_PATH, AQLITY_PATH,
                 os.path.join(BASE_DIR, "mce_engine", "evidence.py"), os.path.join(DATA_DIR, "signature_calibration.json"),
                 os.path.join(DATA_DIR, "mce_levels.json")],
                df_raw,
                df_pp_local,
                air_local,
                port_local,
                RAILWAYS_FILE,
            )
        except Exception:
            df_local = df_raw.copy()
    else:
        df_local = df_raw.copy()

    # Camada de assinatura de eventos (incêndio vs. provável ataque). É
    # recalculada sempre que a app arranca — o custo é ~instantâneo para
    # este volume de dados e assim os limiares relativos (quantis) refletem
    # sempre o lote de dados atualmente carregado.
    if compute_signature is not None:
        try:
            df_local = compute_signature(df_local)
        except Exception:
            pass
    for fallback_col, default in [
        ("Signature_Class", "🔥 Não avaliado"),
        ("Signature_Confidence", "n/d"),
        ("Signature_Evidence", ""),
    ]:
        if fallback_col not in df_local.columns:
            df_local[fallback_col] = default

    # Contexto ACLED por (oblast, mês, ano) — ver pipeline/analysis_agent.py.
    # Alimenta o separador "🎯 Agente de Risco". Se o ficheiro ainda não
    # tiver sido gerado (import_agent.py --only acled) ou o import falhar,
    # cai para colunas vazias em vez de quebrar o carregamento da app.
    global ACLED_AVAILABLE
    ACLED_AVAILABLE = False
    if attach_acled_context is not None:
        try:
            df_acled_local = pd.read_parquet(ACLED_PATH) if os.path.exists(ACLED_PATH) else None
            df_local = attach_acled_context(df_local, df_acled_local)
            ACLED_AVAILABLE = df_acled_local is not None
        except Exception:
            pass

    if "acq_date" in df_local.columns:
        df_local["acq_date"] = pd.to_datetime(df_local["acq_date"], errors="coerce")
        df_local["Month_Year"] = df_local["acq_date"].dt.to_period("M").astype(str)
    else:
        df_local["Month_Year"] = "Sem data"

    if not df_humanitarian.empty and "ADM1_Estado_Distrito" in df_local.columns:
        hum_oblast = (
            df_humanitarian.assign(
                oblast_join_key=df_humanitarian["oblast"].map(normalize_oblast)
            )
            .groupby("oblast_join_key", as_index=False)["humanitarian_vulnerability_index"]
            .mean()
        )
        df_local["oblast_join_key"] = df_local["ADM1_Estado_Distrito"].map(normalize_oblast)
        df_local = df_local.merge(hum_oblast, on="oblast_join_key", how="left").drop(columns="oblast_join_key")
        df_local["humanitarian_vulnerability_index"] = df_local["humanitarian_vulnerability_index"].fillna(0)
    else:
        df_local["humanitarian_vulnerability_index"] = 0

    # Acesso a serviços por raion (UKR_ADM2_access.csv): parte da população
    # sem hospital a 30 min, sem cuidados primários a 30 min e sem escola a
    # 5 km. Entra na vulnerabilidade humanitária (25%); onde não há dados
    # AQLITY para o oblast, a vulnerabilidade vem só do acesso.
    access_cols = ["Raion_No_Hospital_30min", "Raion_No_PHC_30min", "Raion_No_School_5km"]
    if all(c in df_local.columns for c in access_cols):
        acc = {c: pd.to_numeric(df_local[c], errors="coerce") for c in access_cols}
        df_local["access_gap_index"] = (
            acc["Raion_No_Hospital_30min"] * 0.5 + acc["Raion_No_PHC_30min"] * 0.3 + acc["Raion_No_School_5km"] * 0.2
        ).clip(0, 1)
        aql = pd.to_numeric(df_local["humanitarian_vulnerability_index"], errors="coerce").fillna(0)
        gap = df_local["access_gap_index"]
        df_local["humanitarian_vulnerability_index"] = np.where(
            gap.isna(), aql, np.where(aql > 0, aql * 0.75 + gap * 0.25, gap)
        )

    if "mce_risk_index" not in df_local.columns:
        df_local["mce_risk_index"] = 0
    df_local["final_priority_index"] = (
        pd.to_numeric(df_local["mce_risk_index"], errors="coerce").fillna(0) * 0.60
        + pd.to_numeric(df_local["humanitarian_vulnerability_index"], errors="coerce").fillna(0) * 0.40
    ).clip(0, 1)

    return df_local, df_pp_local, air_local, port_local


df, df_pp, air_pts, port_pts = load_osint_data()

# =====================================================================
# 5. MOTOR ANALÍTICO — agente smolagents com fallback determinístico
# =====================================================================
ANALYTICS_METHOD_FOOTER = (
    "\n------------------------------------\nMETODOLOGIA:\n"
    "- OSINT: MCE/DWR, FIRMS, infraestrutura HOTOSM e população quando disponíveis.\n"
    "- AQLITY: índice humanitário com serviços, linha de frente, população e movimento.\n"
    "- Assinatura: heurística não validada — ver docs/METODOLOGIA_SIGNATURE.md."
)


def _fallback_rag_engine(question, dff, dh):
    """Motor determinístico por palavras-chave (comportamento do app_v4)."""
    q = question.lower()
    try:
        if any(k in q for k in ["ataque", "bombardeamento", "impacto", "assinatura", "explosao", "explosão"]):
            if dff.empty or "Signature_Class" not in dff.columns:
                return html.Pre("Sem dados de assinatura no filtro." + ANALYTICS_METHOD_FOOTER)
            counts = dff["Signature_Class"].value_counts()
            resp = "=== DIAGNÓSTICO DE ASSINATURA DE EVENTOS ===\n"
            resp += "(heurística não validada — tratar como pista, não prova)\n"
            resp += "------------------------------------\n"
            for cls, n in counts.items():
                resp += f"- {cls}: {n:,}\n"
            return html.Pre(resp + ANALYTICS_METHOD_FOOTER)

        if any(k in q for k in ["humanit", "vulner", "serviço", "agua", "água", "saúde", "mercado", "farmácia", "banco"]):
            if dh.empty:
                return html.Pre("Sem dados humanitários no filtro." + ANALYTICS_METHOD_FOOTER)
            rank = dh.groupby("oblast")["humanitarian_vulnerability_index"].mean().sort_values(ascending=False)
            resp = "=== DIAGNÓSTICO HUMANITÁRIO ===\n"
            resp += f"Oblast mais vulnerável: {rank.index[0]} ({rank.iloc[0]*100:.1f}%)\n"
            resp += "------------------------------------\nRanking por oblast:\n"
            for oblast, val in rank.items():
                resp += f"- {oblast}: {val*100:.1f}%\n"
            return html.Pre(resp + ANALYTICS_METHOD_FOOTER)

        if any(k in q for k in ["prioridade", "final", "combinado", "intervenção"]):
            if dff.empty:
                return html.Pre("Sem dados OSINT no filtro. Use a aba humanitária para priorização por assentamento." + ANALYTICS_METHOD_FOOTER)
            rank = dff.groupby("ADM1_Estado_Distrito")["final_priority_index"].mean().sort_values(ascending=False)
            resp = "=== PRIORIDADE FINAL OSINT + HUMANITÁRIO ===\n"
            resp += f"Região prioritária: {rank.index[0]} ({rank.iloc[0]*100:.1f}%)\n"
            resp += "------------------------------------\n"
            for loc, val in rank.items():
                resp += f"- {loc}: {val*100:.1f}%\n"
            return html.Pre(resp + ANALYTICS_METHOD_FOOTER)

        if any(k in q for k in ["população", "pessoa", "habitante", "exposta"]):
            if dff.empty:
                return html.Pre("Sem dados OSINT/população no filtro." + ANALYTICS_METHOD_FOOTER)
            total_pop = estimate_unique_exposure(dff)
            resp = "=== RELATÓRIO HUMANITÁRIO / POPULAÇÃO ===\n"
            resp += f"População exposta estimada: {total_pop:,}\n"
            return html.Pre(resp + ANALYTICS_METHOD_FOOTER)

        if dff.empty:
            return html.Pre("Sem dados OSINT no filtro. Para o Excel AQLITY, pergunte sobre vulnerabilidade humanitária." + ANALYTICS_METHOD_FOOTER)
        risk = dff.groupby("ADM1_Estado_Distrito")["mce_risk_index"].mean().sort_values(ascending=False)
        resp = "=== DIAGNÓSTICO REGIONAL ===\n"
        resp += f"Maior risco MCE: {risk.index[0]} ({risk.iloc[0]*100:.1f}%)\n"
        resp += f"Eventos no filtro: {len(dff):,}\n"
        return html.Pre(resp + ANALYTICS_METHOD_FOOTER)
    except Exception as e:
        return html.Pre(f"❌ Erro na análise: {e}")


def _build_llm_model():
    """Tenta construir um modelo LLM para o smolagents a partir de chaves de
    ambiente já existentes. Devolve None se nada estiver configurado —
    quem chamar deve cair de volta ao motor determinístico nesse caso."""
    try:
        from smolagents import LiteLLMModel
    except Exception:
        return None

    if os.getenv("ANTHROPIC_API_KEY"):
        model_id = os.getenv("SMOLAGENTS_MODEL_ID", "anthropic/claude-sonnet-4-5")
        return LiteLLMModel(model_id=model_id)
    if os.getenv("OPENAI_API_KEY"):
        model_id = os.getenv("SMOLAGENTS_MODEL_ID", "gpt-4o-mini")
        return LiteLLMModel(model_id=model_id)
    if os.getenv("HF_TOKEN"):
        try:
            from smolagents import InferenceClientModel
            return InferenceClientModel(token=os.getenv("HF_TOKEN"))
        except Exception:
            return None
    return None


def _make_agent_tools(dff, dh):
    """Cria as ferramentas smolagents fechadas sobre os dados já filtrados
    no dashboard nesta chamada (dff = OSINT, dh = humanitário)."""
    from smolagents import tool

    @tool
    def listar_colunas_osint() -> str:
        """Lista as colunas disponíveis no dataframe OSINT filtrado atualmente."""
        if dff.empty:
            return "Sem dados OSINT no filtro atual."
        return ", ".join(dff.columns.tolist())

    @tool
    def consultar_osint(expressao: str, colunas: str = "") -> str:
        """Executa uma consulta pandas .query() sobre os eventos OSINT filtrados
        e devolve até 15 linhas do resultado em texto.

        Args:
            expressao: expressão válida para DataFrame.query(), por exemplo
                "Signature_Class == '🎯 Indicio de Ataque/Impacto'" ou
                "mce_risk_index > 0.7".
            colunas: lista de colunas separadas por vírgula a mostrar no
                resultado (opcional; por omissão mostra Fire_ID,
                ADM1_Estado_Distrito, mce_risk_index, Signature_Class).
        """
        if dff.empty:
            return "Sem dados OSINT no filtro atual."
        try:
            result = dff.query(expressao)
        except Exception as e:
            return f"Consulta inválida: {e}"
        if result.empty:
            return "A consulta não devolveu eventos."
        show_cols = [c.strip() for c in colunas.split(",") if c.strip()] or [
            c for c in ["Fire_ID", "ADM1_Estado_Distrito", "mce_risk_index", "Signature_Class"] if c in result.columns
        ]
        show_cols = [c for c in show_cols if c in result.columns]
        return f"{len(result):,} evento(s) encontrados. Primeiros 15:\n" + result[show_cols].head(15).to_string(index=False)

    @tool
    def ranking_por_oblast(metrica: str) -> str:
        """Devolve o ranking de oblasts por uma métrica média dos eventos
        OSINT filtrados, do maior para o menor.

        Args:
            metrica: nome da coluna numérica a rankear, por exemplo
                "mce_risk_index", "humanitarian_vulnerability_index",
                "final_priority_index" ou "FRP_Density".
        """
        if dff.empty or metrica not in dff.columns or "ADM1_Estado_Distrito" not in dff.columns:
            return f"Não é possível calcular o ranking para '{metrica}' com os dados atuais."
        rank = dff.groupby("ADM1_Estado_Distrito")[metrica].mean().sort_values(ascending=False)
        return "\n".join(f"{oblast}: {val:.3f}" for oblast, val in rank.items())

    @tool
    def explicar_evento(fire_id: str) -> str:
        """Devolve a classificação de assinatura e a evidência auditável
        (Signature_Evidence) para um evento específico, identificado por
        Fire_ID.

        Args:
            fire_id: identificador Fire_ID do evento, por exemplo "fire_00117".
        """
        if dff.empty or "Fire_ID" not in dff.columns:
            return "Sem dados OSINT no filtro atual."
        row = dff[dff["Fire_ID"].astype(str) == str(fire_id)]
        if row.empty:
            return f"Fire_ID '{fire_id}' não encontrado no filtro atual."
        row = row.iloc[0]
        return (
            f"Fire_ID: {row.get('Fire_ID')}\n"
            f"Classe de assinatura: {row.get('Signature_Class', 'n/d')}\n"
            f"Confiança: {row.get('Signature_Confidence', 'n/d')}\n"
            f"Evidência: {row.get('Signature_Evidence', 'n/d')}\n"
            "Lembrete: esta classificação é heurística, não validada — "
            "trate como pista a investigar, nunca como prova."
        )

    @tool
    def resumo_humanitario() -> str:
        """Devolve o ranking de vulnerabilidade humanitária média por oblast
        (dados AQLITY) para o filtro atualmente selecionado na aba humanitária."""
        if dh.empty or "oblast" not in dh.columns:
            return "Sem dados humanitários no filtro atual."
        rank = dh.groupby("oblast")["humanitarian_vulnerability_index"].mean().sort_values(ascending=False)
        return "\n".join(f"{oblast}: {val*100:.1f}%" for oblast, val in rank.items())

    return [listar_colunas_osint, consultar_osint, ranking_por_oblast, explicar_evento, resumo_humanitario]


_AGENT_MODEL = None
_AGENT_MODEL_INITIALIZED = False


def run_analytics_engine(question: str, stored_data, hum_data):
    """Ponto de entrada único do separador Motor Analítico. Tenta o agente
    smolagents (se disponível e configurado); em qualquer falha, cai de
    volta ao motor determinístico por palavras-chave, sem nunca quebrar a
    aplicação."""
    global _AGENT_MODEL, _AGENT_MODEL_INITIALIZED

    dff = pd.DataFrame(stored_data or [])
    dh = pd.DataFrame(hum_data or [])

    if not _AGENT_MODEL_INITIALIZED:
        _AGENT_MODEL = _build_llm_model()
        _AGENT_MODEL_INITIALIZED = True

    if _AGENT_MODEL is None:
        return _fallback_rag_engine(question, dff, dh)

    try:
        from smolagents import CodeAgent

        tools = _make_agent_tools(dff, dh)
        agent = CodeAgent(tools=tools, model=_AGENT_MODEL, max_steps=6)
        instrucoes = (
            "Responde em português europeu, de forma objetiva, à pergunta do "
            "analista usando as ferramentas disponíveis sobre os dados OSINT e "
            "humanitários já filtrados no dashboard. Nunca inventes números — "
            "usa sempre as ferramentas para os obter. Se a pergunta for sobre "
            "'ataque', 'bombardeamento' ou 'assinatura', lembra explicitamente "
            "que a classificação de assinatura é uma heurística não validada.\n\n"
            f"Pergunta do analista: {question}"
        )
        resposta = agent.run(instrucoes)
        return html.Pre(str(resposta) + ANALYTICS_METHOD_FOOTER + "\n(resposta gerada por agente smolagents)")
    except Exception as e:
        fallback = _fallback_rag_engine(question, dff, dh)
        return html.Div([
            html.P(f"⚠️ Agente indisponível ({e}); a usar motor determinístico.", style={"color": "#f1c40f"}),
            fallback,
        ])


# =====================================================================
# 6. APLICAÇÃO DASH
# =====================================================================
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.CYBORG])
app.title = "Ukraine OSINT + Humanitarian Intelligence v5"

@app.server.route("/data/railways.json")
def serve_railways():
    if os.path.exists(RAILWAYS_FILE):
        return flask.send_from_directory(DATA_DIR, os.path.basename(RAILWAYS_FILE))
    return flask.jsonify({"type": "FeatureCollection", "features": []})


def month_slider_config(dataframe: pd.DataFrame, date_col: str = "Month_Year"):
    if dataframe.empty or date_col not in dataframe.columns:
        return 0, 0, [0, 0], {0: "Sem dados"}
    months = sorted([m for m in dataframe[date_col].dropna().unique() if str(m) != "NaT"])
    if not months:
        return 0, 0, [0, 0], {0: "Sem dados"}
    marks = {i: m for i, m in enumerate(months)}
    return 0, len(months) - 1, [0, len(months) - 1], marks

min_osint, max_osint, val_osint, marks_osint = month_slider_config(df)
min_hum, max_hum, val_hum, marks_hum = month_slider_config(df_humanitarian)

signature_options = sorted(df["Signature_Class"].dropna().unique()) if not df.empty and "Signature_Class" in df.columns else []

app.layout = dbc.Container([
    dcc.Store(id="filtered-data-store"),
    dcc.Store(id="filtered-humanitarian-store"),

    dbc.Row([
        dbc.Col(html.Div([
            html.Img(src="https://img.icons8.com/ios-filled/50/a29bfe/satellite.png", style={"height": "40px", "margin-right": "15px"}),
            html.H1("Ukraine OSINT + Humanitarian Intelligence", style={"display": "inline", "color": "#a29bfe", "font-weight": "bold"}),
            html.P("MCE/DWR + AQLITY Humanitarian Vulnerability Index + Assinatura de Eventos (v5)", className="text-white-50 mt-2")
        ], className="text-center mt-4 mb-2"))
    ]),

    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardHeader("Filtros OSINT/MCE", className="fw-bold text-white"),
                dbc.CardBody([
                    html.Label("Modo Operacional:", className="text-white"),
                    dcc.RadioItems(
                        id="analysis-mode",
                        options=[
                            {"label": " Clássico", "value": "classic"},
                            {"label": " Probabilístico (MCE)", "value": "mce"},
                            {"label": " Prioridade Final", "value": "priority"},
                            {"label": " 🎯 Assinatura (heurística)", "value": "signature"},
                        ],
                        value="priority",
                        labelStyle={"display": "block", "color": "white"},
                    ),
                    html.Hr(style={"border-color": "#444"}),
                    html.Div(id="mce-controls", children=[
                        html.Label("Limiar do Índice:", className="text-info"),
                        dcc.Slider(id="prob-threshold", min=0, max=100, step=5, value=0, marks={0: "0%", 50: "50%", 100: "100%"}),
                        html.Label("Nível de Risco:", className="text-info mt-2"),
                        dbc.Tabs(id="risk-tabs", active_tab="all", children=[
                            dbc.Tab(label="Tudo", tab_id="all"),
                            dbc.Tab(label="Alto", tab_id="Alto"),
                            dbc.Tab(label="Médio", tab_id="Médio"),
                            dbc.Tab(label="Baixo", tab_id="Baixo"),
                        ])
                    ]),
                    html.Div(id="classic-controls", children=[
                        html.Label("Classificação:", className="text-white"),
                        dcc.Checklist(id="class-filter", options=[{"label": f" {k}", "value": k} for k in COLOR_MAP.keys()], value=list(COLOR_MAP.keys()), labelStyle={"display": "block", "font-size": "11px", "color": "white"}),
                    ], style={"display": "none"}),
                    html.Div(id="signature-controls", children=[
                        html.P(
                            "⚠️ Heurística não validada — usar como pista, nunca como prova. "
                            "Ver docs/METODOLOGIA_SIGNATURE.md.",
                            style={"font-size": "10px", "color": "#f1c40f"},
                        ),
                        html.Label("Classe de Assinatura:", className="text-white"),
                        dcc.Checklist(
                            id="signature-filter",
                            options=[{"label": f" {k}", "value": k} for k in signature_options],
                            value=signature_options,
                            labelStyle={"display": "block", "font-size": "11px", "color": "white"},
                        ),
                    ], style={"display": "none"}),
                    html.Hr(style={"border-color": "#444"}),
                    dcc.Checklist(id="strict-risk-filter", options=[{"label": " 🛡️ Somente Impacto Humano", "value": "strict"}], value=[], className="fw-bold text-info mb-2"),
                    html.Label("Centrais Elétricas:", className="text-white"),
                    dcc.Checklist(id="pp-fuel-filter", options=[{"label": f" {f}", "value": f} for f in sorted(df_pp["primary_fuel"].dropna().unique())] if not df_pp.empty and "primary_fuel" in df_pp.columns else [], value=list(df_pp["primary_fuel"].dropna().unique()) if not df_pp.empty and "primary_fuel" in df_pp.columns else [], labelStyle={"display": "block", "font-size": "11px", "color": "white"}),
                    html.Hr(style={"border-color": "#444"}),
                    html.Label("Logística:", style={"color": "#a29bfe", "font-weight": "bold"}),
                    dcc.Checklist(id="infra-layers-v3", options=[
                        {"label": " Ferrovias", "value": "rail"},
                        {"label": " Aeroportos", "value": "air"},
                        {"label": " Portos", "value": "port"},
                    ], value=["rail", "air", "port"], labelStyle={"display": "block", "color": "white"}),
                    html.Hr(style={"border-color": "#444"}),
                    html.Label("Linha Temporal OSINT:", className="text-white"),
                    dcc.RangeSlider(id="time-slider", min=min_osint, max=max_osint, value=val_osint, marks=marks_osint),
                ])
            ], className="mb-3"),

            dbc.Card([
                dbc.CardHeader("Métricas", className="fw-bold"),
                dbc.CardBody([
                    html.P("Eventos Selecionados:"), html.H3(id="kpi-total", className="text-white"),
                    html.P("Exposição Estimada:"), html.H3(id="kpi-pop", className="text-info"),
                    html.P("Vulnerabilidade Humanitária Média:"), html.H3(id="kpi-humanitarian", className="text-warning"),
                    html.P("Prioridade Final Média:"), html.H3(id="kpi-priority", className="text-danger"),
                    html.P("🎯 Indícios de Ataque/Impacto:"), html.H3(id="kpi-attack", className="text-danger"),
                    dbc.Button("⬇️ Exportar focos filtrados (CSV)", id="export-csv-btn", color="secondary", size="sm", className="mt-2 w-100"),
                    dcc.Download(id="export-csv-download"),
                ])
            ])
        ], md=3),

        dbc.Col([
            dbc.Tabs([
                dbc.Tab([
                    dbc.Card([dbc.CardBody([dcc.Loading(dcc.Graph(id="map-graph", style={"height": "560px"}))])], className="mb-3"),
                    dbc.Row([
                        dbc.Col(dbc.Card([dbc.CardHeader(["📄 Relatório de Ponto", dcc.Clipboard(target_id="point-intelligence-report", style={"float": "right"})]), dbc.CardBody([html.Pre(id="point-intelligence-report", style={"font-family": "monospace", "font-size": "12px", "color": "#00ff41"})], style={"height": "280px", "overflow-y": "auto", "background-color": "#050505"})]), md=6),
                        dbc.Col(dbc.Card([dbc.CardBody([dcc.Graph(id="pie-chart-graph", style={"height": "300px"})])]), md=6),
                    ])
                ], label="🛰️ OSINT Espacial", tab_id="osint-tab"),

                dbc.Tab([
                    dbc.Row([
                        dbc.Col([
                            dbc.Card([
                                dbc.CardHeader("Filtros Humanitários", className="fw-bold"),
                                dbc.CardBody([
                                    html.Label("Período AQLITY:", className="text-white"),
                                    dcc.RangeSlider(id="humanitarian-time-slider", min=min_hum, max=max_hum, value=val_hum, marks=marks_hum),
                                    html.Br(),
                                    html.Label("Oblast:", className="text-white"),
                                    dcc.Dropdown(id="humanitarian-oblast-filter", options=[{"label": x, "value": x} for x in sorted(df_humanitarian["oblast"].dropna().unique())] if not df_humanitarian.empty else [], multi=True, placeholder="Todos", style={"color": "black"}),
                                    html.Br(),
                                    html.Label("Nível Humanitário:", className="text-white"),
                                    dcc.Checklist(id="humanitarian-level-filter", options=[{"label": f" {x}", "value": x} for x in ["Emergência", "Crítico", "Atenção", "Estável"]], value=["Emergência", "Crítico", "Atenção", "Estável"], labelStyle={"display": "block", "color": "white"}),
                                ])
                            ]),
                            dbc.Card([
                                dbc.CardHeader("Resumo Humanitário", className="fw-bold"),
                                dbc.CardBody([html.Pre(id="humanitarian-report", style={"font-family": "monospace", "font-size": "12px", "color": "#00ff41"})], style={"height": "350px", "overflow-y": "auto", "background-color": "#050505"})
                            ], className="mt-3")
                        ], md=4),
                        dbc.Col([
                            dbc.Card([dbc.CardBody([dcc.Graph(id="humanitarian-oblast-chart", style={"height": "360px"})])], className="mb-3"),
                            dbc.Card([dbc.CardBody([dcc.Graph(id="humanitarian-services-chart", style={"height": "360px"})])]),
                        ], md=8)
                    ], className="mt-3")
                ], label="🏥 Humanitário AQLITY", tab_id="humanitarian-tab"),

                dbc.Tab([
                    html.Div([
                        html.H4("Motor Analítico Regional", className="text-info mb-3"),
                        html.P(
                            "Pergunte sobre risco, população, infraestrutura, vulnerabilidade humanitária "
                            "ou assinatura de eventos (ataque/incêndio). Se houver uma chave de API "
                            "configurada (ANTHROPIC_API_KEY, OPENAI_API_KEY ou HF_TOKEN), a resposta é "
                            "produzida por um agente smolagents com acesso real aos dados filtrados; "
                            "caso contrário, cai automaticamente para agregações determinísticas.",
                            className="text-white-50",
                        ),
                        dbc.Input(id="rag-input", placeholder="Ex: Quais Fire_ID têm indícios de ataque?", type="text", className="mb-3"),
                        dbc.Button("Executar Análise", id="rag-btn", color="info", className="w-100 mb-4"),
                        html.Div(id="rag-output", className="p-4 rounded", style={"color": "#00ff41", "background-color": "#050505", "font-family": "monospace", "border": "1px solid #00ff41"})
                    ], className="p-3")
                ], label="🧠 Motor Analítico", tab_id="analytics-tab"),

                dbc.Tab([
                    html.Div([
                        html.H4("🎯 Agente de Risco — Ranking de Locais", className="text-danger mb-2"),
                        html.P(
                            "Combina Signature_Class (assinatura térmica), mce_risk_index (proximidade "
                            "a conflito/infraestrutura) e contexto ACLED da oblast/mês para ordenar os "
                            "locais do filtro atual por indício de ataque/impacto e risco. "
                            "composite_score é uma pista heurística a investigar, NUNCA uma prova de "
                            "bombardeamento — ver pipeline/analysis_agent.py e docs/METODOLOGIA_SIGNATURE.md.",
                            className="text-white-50",
                            style={"font-size": "12px"},
                        ),
                        dbc.Row([
                            dbc.Col([
                                html.Label("Top N:", className="text-white"),
                                dbc.Input(id="risk-agent-topn", type="number", min=1, max=200, step=1, value=15),
                            ], md=3),
                            dbc.Col([
                                html.Label("Filtrar por assinatura:", className="text-white"),
                                dcc.Dropdown(
                                    id="risk-agent-min-signature",
                                    options=[
                                        {"label": "Todas as classes", "value": "all"},
                                        {"label": "🎯 Só Indício de Ataque/Impacto", "value": "attack"},
                                        {"label": "🎯 + 🏭 Ataque + Incêndio Prolongado", "value": "critical"},
                                    ],
                                    value="critical",
                                    clearable=False,
                                    style={"color": "black"},
                                ),
                            ], md=6),
                            dbc.Col([
                                html.Label(" ", className="d-block"),
                                dbc.Button("Calcular Ranking", id="risk-agent-btn", color="danger", className="w-100"),
                            ], md=3),
                        ], className="mb-3"),
                        html.Div(id="risk-agent-status", className="text-warning mb-2", style={"font-size": "12px"}),
                        dbc.Row([
                            dbc.Col(dcc.Graph(id="risk-agent-map", style={"height": "420px"}), md=5),
                            dbc.Col(html.Div(id="risk-agent-table"), md=7),
                        ]),
                    ], className="p-3")
                ], label="⚠️ Agente de Risco", tab_id="risk-agent-tab"),
                dbc.Tab([
                    html.Div([
                        html.P(
                            "Validação histórica do score de ataque (pipeline/validate_signature.py): "
                            "com que frequência focos FIRMS com cada nível de score coincidiram com um "
                            "evento confirmado (UCDP; ACLED quando disponível) a <= 10 km e +-2 dias.",
                            className="text-muted", style={"font-size": "13px"},
                        ),
                        dcc.Graph(id="validation-calibration-graph", style={"height": "340px"}),
                        dcc.Markdown(id="validation-report", className="mt-3", style={"font-size": "13px"}),
                    ], className="p-3")
                ], label="📊 Validação", tab_id="validation-tab"),
            ], id="main-tabs", active_tab="osint-tab")
        ], md=9)
    ])
], fluid=True)

# =====================================================================
# 7. CALLBACKS
# =====================================================================
VALIDATION_DOC = os.path.join(BASE_DIR, "docs", "VALIDACAO_SIGNATURE.md")
CALIBRATION_FILE = os.path.join(DATA_DIR, "signature_calibration.json")
EXPORT_FIRST_COLUMNS = [
    "Fire_ID", "acq_date", "acq_time", "latitude", "longitude", "ADM1_Estado_Distrito", "ADM2_Municipio",
    "Signature_Class", "Signature_Confidence", "Prob_Confirmacao_UCDP", "Attack_Score",
    "UCDP_Recent_Dist_km", "UCDP_Match", "UCDP_Covered", "ACLED_Recent_Dist_km", "ACLED_Match", "ACLED_Covered",
    "GDELT_Match", "GDELT_N_Events", "GDELT_N_Articles", "GDELT_Near_Dist_km", "GDELT_Covered",
    "Raion_Pcode", "Raion_Name", "Raion_PV_Events_M1", "Raion_PV_Fatalities_M1", "Raion_Civ_Events_M1",
    "Raion_No_Hospital_30min", "Raion_No_PHC_30min", "Raion_No_School_5km", "access_gap_index",
    "N_Sensors", "Baseline_Months", "Baseline_Industrial", "frp", "FRP_Density", "daynight", "source_dataset",
    "mce_risk_index", "final_priority_index", "Signature_Evidence",
]


@app.callback(
    Output("export-csv-download", "data"),
    Input("export-csv-btn", "n_clicks"),
    State("filtered-data-store", "data"),
    prevent_initial_call=True,
)
def export_filtered_csv(n_clicks, stored_data):
    """Exporta os focos atualmente filtrados no mapa, com probabilidade e evidência."""
    if not stored_data:
        return dash.no_update
    out = pd.DataFrame(stored_data)
    first = [c for c in EXPORT_FIRST_COLUMNS if c in out.columns]
    rest = [c for c in out.columns if c not in first and c != "Visual_Size"]
    out = out[first + rest]
    stamp = pd.Timestamp.now().strftime("%Y%m%d_%H%M")
    return dcc.send_data_frame(out.to_csv, f"focos_filtrados_{stamp}.csv", index=False, encoding="utf-8-sig")


@app.callback(
    Output("validation-calibration-graph", "figure"),
    Output("validation-report", "children"),
    Input("main-tabs", "active_tab"),
)
def update_validation_tab(active_tab):
    """Lê de novo os resultados da validação sempre que o separador é aberto."""
    if active_tab != "validation-tab":
        return dash.no_update, dash.no_update
    report = "Ainda não há validação. Corra `py -3.11 pipeline/validate_signature.py`."
    if os.path.exists(VALIDATION_DOC):
        with open(VALIDATION_DOC, encoding="utf-8") as handle:
            report = handle.read()
    fig = go.Figure().update_layout(template="plotly_dark", title="Sem calibração")
    if os.path.exists(CALIBRATION_FILE):
        try:
            with open(CALIBRATION_FILE, encoding="utf-8") as handle:
                cal = json.load(handle)
            bins = pd.DataFrame(cal.get("bins", []))
            if not bins.empty:
                bins["faixa"] = bins.apply(lambda r: f"{r['lo']:.2f}–{r['hi']:.2f}", axis=1)
                fig = go.Figure()
                fig.add_bar(x=bins["faixa"], y=bins["rate_raw"] * 100, name="Taxa observada", marker_color="#ff0033")
                fig.add_scatter(x=bins["faixa"], y=bins["rate_calibrated"] * 100, name="Probabilidade usada na app", mode="lines+markers", line=dict(color="#f1c40f"))
                fig.add_hline(y=cal.get("base_rate", 0) * 100, line_dash="dot", line_color="#999", annotation_text="taxa de base")
                fig.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                    title=f"Score → % confirmados  |  AUC teste {cal.get('auc_test', float('nan')):.3f}  |  {cal.get('n_events', 0):,} focos ({', '.join(map(str, cal.get('years', [])))})",
                    xaxis_title="faixa de Attack_Score", yaxis_title="% coincidentes com evento confirmado",
                    legend=dict(orientation="h", y=-0.3),
                )
        except (OSError, ValueError, KeyError):
            pass
    return fig, report


@app.callback(
    [
        Output("mce-controls", "style"),
        Output("classic-controls", "style"),
        Output("signature-controls", "style"),
    ],
    Input("analysis-mode", "value"),
)
def toggle_ui(mode):
    hidden = {"display": "none"}
    shown = {"display": "block"}
    if mode == "classic":
        return hidden, shown, hidden
    if mode == "signature":
        return hidden, hidden, shown
    return shown, hidden, hidden


@app.callback(
    [
        Output("map-graph", "figure"), Output("pie-chart-graph", "figure"), Output("kpi-total", "children"),
        Output("kpi-pop", "children"), Output("kpi-humanitarian", "children"), Output("kpi-priority", "children"),
        Output("kpi-attack", "children"),
        Output("filtered-data-store", "data"),
    ],
    [
        Input("analysis-mode", "value"), Input("class-filter", "value"), Input("prob-threshold", "value"),
        Input("time-slider", "value"), Input("infra-layers-v3", "value"), Input("risk-tabs", "active_tab"),
        Input("pp-fuel-filter", "value"), Input("strict-risk-filter", "value"),
        Input("signature-filter", "value"),
    ],
)
def update_dashboard(mode, selected_classes, threshold, time_range, infra_layers, active_risk_tab, selected_fuels, strict_risk, selected_signatures):
    if df.empty:
        empty_fig = go.Figure().update_layout(template="plotly_dark", title="Sem dados OSINT. Use a aba Humanitário AQLITY.")
        hum_mean = df_humanitarian["humanitarian_vulnerability_index"].mean() * 100 if not df_humanitarian.empty else 0
        return empty_fig, empty_fig, "0", "0", f"{hum_mean:.1f}%", "0.0%", "0", []

    sorted_months = sorted(df["Month_Year"].dropna().unique())
    dff = df[(df["Month_Year"] >= sorted_months[time_range[0]]) & (df["Month_Year"] <= sorted_months[time_range[1]])].copy()

    if strict_risk and "strict" in strict_risk and "Population_Density" in dff.columns:
        dff = dff[pd.to_numeric(dff["Population_Density"], errors="coerce").fillna(0) > 0]

    if "Classification" not in dff.columns:
        dff["Classification"] = "Outro"
    if "frp" not in dff.columns:
        dff["frp"] = 1
    dff["Visual_Size"] = pd.to_numeric(dff["frp"], errors="coerce").fillna(1) + 10

    if "Population_Density" in dff.columns:
        mask_pop_risk = (dff["Classification"] == "🔥 Conflito - Área Urbana") & (pd.to_numeric(dff["Population_Density"], errors="coerce").fillna(0) > 0)
        dff.loc[mask_pop_risk, "Classification"] = "🚨 Conflito Urbano - População em Risco"

    if mode == "mce":
        dff = dff[pd.to_numeric(dff["mce_risk_index"], errors="coerce").fillna(0) >= threshold / 100.0]
        if active_risk_tab != "all" and "risk_level" in dff.columns:
            dff = dff[dff["risk_level"] == active_risk_tab]
        color_col = "Classification"
    elif mode == "priority":
        fp = pd.to_numeric(dff["final_priority_index"], errors="coerce").fillna(0)
        if fp.max() > 0:
            dff = dff[fp >= threshold / 100.0]
        color_col = "final_priority_index"
    elif mode == "signature":
        if "Signature_Class" in dff.columns and selected_signatures:
            dff = dff[dff["Signature_Class"].isin(selected_signatures)]
        color_col = "Signature_Class"
    else:
        dff = dff[dff["Classification"].isin(selected_classes or [])]
        color_col = "Classification"

    attack_count = int((dff["Signature_Class"] == "🎯 Indicio de Ataque/Impacto").sum()) if "Signature_Class" in dff.columns else 0

    if dff.empty:
        fig_map = go.Figure().update_layout(template="plotly_dark", title="Nenhum evento no filtro")
        fig_pie = go.Figure().update_layout(template="plotly_dark", title="Sem dados")
        return fig_map, fig_pie, "0", "0", "0.0%", "0.0%", "0", []

    custom_cols = [c for c in ["Fire_ID", "risk_level", "main_factor", "humanitarian_vulnerability_index", "final_priority_index", "Signature_Class", "Signature_Evidence"] if c in dff.columns]

    if color_col == "final_priority_index":
        fig_map = px.scatter_map(
            dff, lat="latitude", lon="longitude", color="final_priority_index", size="Visual_Size",
            color_continuous_scale="Inferno", zoom=5, center={"lat": 48.3794, "lon": 31.1656}, custom_data=custom_cols,
            hover_data=[c for c in ["ADM1_Estado_Distrito", "mce_risk_index", "humanitarian_vulnerability_index"] if c in dff.columns],
        )
    elif color_col == "Signature_Class":
        fig_map = px.scatter_map(
            dff, lat="latitude", lon="longitude", color="Signature_Class", size="Visual_Size",
            color_discrete_map=SIGNATURE_COLOR_MAP, zoom=5, center={"lat": 48.3794, "lon": 31.1656}, custom_data=custom_cols,
            hover_data=[c for c in ["ADM1_Estado_Distrito", "Signature_Confidence", "Attack_Score", "Prob_Confirmacao_UCDP", "N_Sensors", "GDELT_Match", "Raion_Name", "Raion_PV_Events_M1"] if c in dff.columns],
        )
    else:
        fig_map = px.scatter_map(
            dff, lat="latitude", lon="longitude", color="Classification", size="Visual_Size", color_discrete_map=COLOR_MAP,
            zoom=5, center={"lat": 48.3794, "lon": 31.1656}, custom_data=custom_cols,
        )

    infra_layers = infra_layers or []
    map_layers = []
    if "rail" in infra_layers:
        map_layers.append({"sourcetype": "geojson", "source": "/data/railways.json", "type": "line", "color": "rgba(255,255,255,0.25)", "below": "traces"})

    fig_map.update_layout(
        map_style="carto-darkmatter", map_layers=map_layers, margin={"r": 0, "t": 0, "l": 0, "b": 0}, paper_bgcolor="rgba(0,0,0,0)",
        legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01, bgcolor="rgba(0,0,0,0.5)", font=dict(color="white", size=10)),
    )

    if not df_pp.empty and selected_fuels and {"latitude", "longitude", "primary_fuel"}.issubset(df_pp.columns):
        dff_pp = df_pp[df_pp["primary_fuel"].isin(selected_fuels)]
        fig_map.add_trace(go.Scattermap(lat=dff_pp["latitude"], lon=dff_pp["longitude"], mode="markers", marker=go.scattermap.Marker(size=10, color="#00d4ff"), name="⚡ Energia", text=dff_pp.get("name"), hoverinfo="text"))
    if "air" in infra_layers and not air_pts.empty:
        fig_map.add_trace(go.Scattermap(lat=air_pts["latitude"], lon=air_pts["longitude"], mode="markers", marker=go.scattermap.Marker(size=6, color="#f1c40f"), name="Aeroportos"))
    if "port" in infra_layers and not port_pts.empty:
        fig_map.add_trace(go.Scattermap(lat=port_pts["latitude"], lon=port_pts["longitude"], mode="markers", marker=go.scattermap.Marker(size=7, color="#2ecc71"), name="Portos"))

    if mode == "signature" and "Signature_Class" in dff.columns:
        pie_col = "Signature_Class"
    elif mode in {"mce", "priority"} and "main_factor" in dff.columns:
        pie_col = "main_factor"
    else:
        pie_col = "Classification"
    fig_pie = px.pie(dff, names=pie_col, hole=0.4, template="plotly_dark")
    fig_pie.update_layout(paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=20, b=20, l=10, r=10), legend_font_color="white")

    hum_mean = pd.to_numeric(dff["humanitarian_vulnerability_index"], errors="coerce").fillna(0).mean() * 100
    priority_mean = pd.to_numeric(dff["final_priority_index"], errors="coerce").fillna(0).mean() * 100
    return (
        fig_map, fig_pie, f"{len(dff):,}", f"{estimate_unique_exposure(dff):,}",
        f"{hum_mean:.1f}%", f"{priority_mean:.1f}%", f"{attack_count:,}", dff.to_dict("records"),
    )


@app.callback(
    [Output("humanitarian-oblast-chart", "figure"), Output("humanitarian-services-chart", "figure"), Output("humanitarian-report", "children"), Output("filtered-humanitarian-store", "data")],
    [Input("humanitarian-time-slider", "value"), Input("humanitarian-oblast-filter", "value"), Input("humanitarian-level-filter", "value")],
)
def update_humanitarian(time_range, selected_oblasts, selected_levels):
    if df_humanitarian.empty:
        fig = go.Figure().update_layout(template="plotly_dark", title="Excel AQLITY não encontrado em data/aqlity_dataset-082024_022025.xlsx")
        return fig, fig, "Sem dados humanitários.", []

    months = sorted(df_humanitarian["Month_Year"].dropna().unique())
    dff = df_humanitarian[(df_humanitarian["Month_Year"] >= months[time_range[0]]) & (df_humanitarian["Month_Year"] <= months[time_range[1]])].copy()
    if selected_oblasts:
        dff = dff[dff["oblast"].isin(selected_oblasts)]
    if selected_levels:
        dff = dff[dff["humanitarian_level"].isin(selected_levels)]

    if dff.empty:
        fig = go.Figure().update_layout(template="plotly_dark", title="Nenhum registro humanitário no filtro")
        return fig, fig, "Nenhum registro no filtro.", []

    oblast_rank = (
        dff.groupby("oblast", as_index=False)
        .agg(vulnerability=("humanitarian_vulnerability_index", "mean"), assessments=("settlement", "count"), service_index=("service_index", "mean"))
        .sort_values("vulnerability", ascending=False)
    )
    oblast_rank["vulnerability_pct"] = oblast_rank["vulnerability"] * 100

    fig_oblast = px.bar(
        oblast_rank, x="vulnerability_pct", y="oblast", orientation="h", text="vulnerability_pct",
        template="plotly_dark", title="Ranking de Vulnerabilidade por Oblast", hover_data=["assessments", "service_index"],
    )
    fig_oblast.update_traces(texttemplate="%{text:.1f}%", textposition="outside")
    fig_oblast.update_layout(yaxis={"categoryorder": "total ascending"}, paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=20, r=20, t=50, b=20))

    service_cols = {
        "Água": "water_score", "Saúde": "health_score", "Eletricidade": "electricity_score",
        "Mercado": "market_score", "Farmácias": "pharmacy_score", "Bancos": "bank_score",
        "ATM": "atm_score", "Pagamento digital": "cashless_score", "Estradas": "road_score", "Transporte": "transport_score",
    }
    services = pd.DataFrame({"Serviço": list(service_cols.keys()), "Disponibilidade média (%)": [dff[col].mean() * 100 for col in service_cols.values()]})
    fig_services = px.bar(services.sort_values("Disponibilidade média (%)"), x="Disponibilidade média (%)", y="Serviço", orientation="h", template="plotly_dark", title="Disponibilidade Média de Serviços")
    fig_services.update_layout(paper_bgcolor="rgba(0,0,0,0)", margin=dict(l=20, r=20, t=50, b=20))

    settlement_rank = dff.sort_values("humanitarian_vulnerability_index", ascending=False).head(10)
    total = len(dff)
    mean_v = dff["humanitarian_vulnerability_index"].mean() * 100
    emergency = int((dff["humanitarian_level"] == "Emergência").sum())
    critical = int((dff["humanitarian_level"] == "Crítico").sum())

    report = "=== HUMANITARIAN INTELLIGENCE REPORT ===\n"
    report += f"Registros analisados: {total:,}\n"
    report += f"Vulnerabilidade média: {mean_v:.1f}%\n"
    report += f"Emergência: {emergency:,} | Crítico: {critical:,}\n"
    report += "------------------------------------\n"
    report += "Top 10 localidades prioritárias:\n"
    for _, row in settlement_rank.iterrows():
        report += f"- {row.get('settlement')} | {row.get('hromada')} | {row.get('oblast')} | {row.get('humanitarian_priority_score')}% | {row.get('humanitarian_level')}\n"
    report += "------------------------------------\n"
    report += "Interpretação:\n"
    report += "O índice combina falhas de serviços, proximidade da linha de frente, pressão populacional e movimento atual.\n"
    return fig_oblast, fig_services, report, dff.to_dict("records")


@app.callback(Output("point-intelligence-report", "children"), Input("map-graph", "clickData"), State("filtered-data-store", "data"))
def display_report(clickData, stored_data):
    if not clickData or not stored_data:
        return "Clique num ponto."
    try:
        custom = clickData["points"][0].get("customdata", [])
        fire_id = custom[0] if custom else None
        row = next((r for r in stored_data if str(r.get("Fire_ID")) == str(fire_id)), stored_data[0])
        rep = "=== OSINT + HUMANITARIAN REPORT v5 ===\n"
        rep += f"ID: {row.get('Fire_ID', 'N/A')}\n"
        rep += f"Data: {str(row.get('acq_date', ''))[:10]}\n"
        rep += f"Local: {row.get('ADM1_Estado_Distrito', 'N/A')}\n"
        rep += "--------------------\n"
        rep += f"MCE/DWR: {float(row.get('mce_risk_index', 0))*100:.1f}%\n"
        rep += f"Vulnerabilidade Humanitária: {float(row.get('humanitarian_vulnerability_index', 0))*100:.1f}%\n"
        rep += f"Prioridade Final: {float(row.get('final_priority_index', 0))*100:.1f}%\n"
        rep += f"Fator ponderado: {row.get('main_factor', 'N/A')}\n"
        rep += "--------------------\n"
        rep += "ASSINATURA DE EVENTO (heurística não validada):\n"
        rep += f"Classe: {row.get('Signature_Class', 'n/d')}\n"
        rep += f"Confiança: {row.get('Signature_Confidence', 'n/d')}\n"
        rep += f"Evidência: {row.get('Signature_Evidence', 'n/d')}\n"
        _p = pd.to_numeric(pd.Series([row.get('Prob_Confirmacao_UCDP')]), errors="coerce").iloc[0]
        if pd.notna(_p):
            rep += f"Score de ataque: {float(row.get('Attack_Score', 0)):.2f} | coincidência histórica com UCDP: {100 * _p:.0f}% (docs/VALIDACAO_SIGNATURE.md)\n"
        rep += "--------------------\n"
        rep += "PROXIMIDADES LOGÍSTICAS (KM):\n"
        rep += f"- Usina Elétrica: {float(row.get('dist_to_pp', 0)):.2f}\n"
        rep += f"- Ferrovia: {float(row.get('dist_to_rail', 0)):.2f}\n"
        rep += f"- Aeroporto: {float(row.get('dist_to_airport', 0)):.2f}\n"
        rep += f"- Porto: {float(row.get('dist_to_port', 0)):.2f}\n"
        rep += "--------------------\n"
        rep += f"População: {int(float(row.get('Population_Density', 0))):,}\n"
        return rep
    except Exception as e:
        return f"Não encontrado: {e}"


@app.callback(
    Output("rag-output", "children"),
    Input("rag-btn", "n_clicks"),
    State("rag-input", "value"),
    State("filtered-data-store", "data"),
    State("filtered-humanitarian-store", "data"),
    prevent_initial_call=True,
)
def rag_engine(n_clicks, question, stored_data, hum_data):
    if not question:
        return "Aguardando pergunta..."
    return run_analytics_engine(question, stored_data, hum_data)


@app.callback(
    [
        Output("risk-agent-map", "figure"),
        Output("risk-agent-table", "children"),
        Output("risk-agent-status", "children"),
    ],
    Input("risk-agent-btn", "n_clicks"),
    State("risk-agent-topn", "value"),
    State("risk-agent-min-signature", "value"),
    State("filtered-data-store", "data"),
    prevent_initial_call=True,
)
def update_risk_agent(n_clicks, top_n, min_signature, stored_data):
    """Recalcula o ranking de risco (pipeline/analysis_agent.py) sobre os
    eventos atualmente filtrados no dashboard (mesmo dcc.Store usado pelo
    Motor Analítico e pelo relatório de ponto)."""
    empty_fig = go.Figure().update_layout(template="plotly_dark", title="Sem ranking calculado")
    if rank_risk_candidates is None:
        return empty_fig, "", "⚠️ pipeline/analysis_agent.py não pôde ser importado — ranking indisponível."

    dff = pd.DataFrame(stored_data or [])
    if dff.empty:
        return empty_fig, "", "Sem eventos no filtro atual."

    filtro = None if min_signature == "all" else min_signature
    ranked = rank_risk_candidates(dff, acled_available=ACLED_AVAILABLE, top_n=int(top_n or 15), min_signature=filtro)

    if ranked.empty:
        return empty_fig, "", "Nenhum local corresponde a este filtro de assinatura."

    fig = px.scatter_map(
        ranked,
        lat="latitude",
        lon="longitude",
        color="composite_score",
        size=[18] * len(ranked),
        color_continuous_scale="Reds",
        range_color=[0, 1],
        zoom=5,
        center={"lat": 48.3794, "lon": 31.1656},
        hover_name="ADM1_Estado_Distrito",
        hover_data={"Fire_ID": True, "Signature_Class": True, "composite_score": ":.3f", "latitude": False, "longitude": False},
    )
    fig.update_layout(
        map_style="carto-darkmatter",
        margin={"r": 0, "t": 0, "l": 0, "b": 0},
        paper_bgcolor="rgba(0,0,0,0)",
        coloraxis_colorbar=dict(title="score", tickfont=dict(color="white")),
    )

    display_cols = ["composite_score", "Prob_Confirmacao_UCDP", "Signature_Class", "ADM1_Estado_Distrito", "acq_date", "mce_risk_index", "risk_level", "Fire_ID"]
    display_cols = [c for c in display_cols if c in ranked.columns]
    table_df = ranked[display_cols].copy()
    if "acq_date" in table_df.columns:
        table_df["acq_date"] = table_df["acq_date"].astype(str).str.slice(0, 10)
    if "composite_score" in table_df.columns:
        table_df["composite_score"] = table_df["composite_score"].round(3)
    if "Prob_Confirmacao_UCDP" in table_df.columns:
        table_df["Prob_Confirmacao_UCDP"] = table_df["Prob_Confirmacao_UCDP"].round(3)
    if "mce_risk_index" in table_df.columns:
        table_df["mce_risk_index"] = table_df["mce_risk_index"].round(3)

    table = dash_table.DataTable(
        data=table_df.to_dict("records"),
        columns=[{"name": c, "id": c} for c in display_cols],
        page_size=15,
        sort_action="native",
        style_table={"overflowX": "auto", "height": "420px", "overflowY": "auto"},
        style_cell={"backgroundColor": "#050505", "color": "#00ff41", "fontFamily": "monospace", "fontSize": "11px", "textAlign": "left"},
        style_header={"backgroundColor": "#111", "color": "white", "fontWeight": "bold"},
    )

    status = f"{len(ranked)} local(is) no ranking. Contexto ACLED: {'incluído' if ACLED_AVAILABLE else 'não disponível (corra import_agent.py --only acled)'}."
    return fig, table, status


# =====================================================================
# 8. EXECUÇÃO
# =====================================================================
if __name__ == "__main__":
    debug_mode = os.getenv("DASH_DEBUG", "false").lower() == "true"
    host = os.getenv("DASH_HOST", "127.0.0.1")
    port = int(os.getenv("DASH_PORT", "8090"))
    app.run(debug=debug_mode, host=host, port=port)
