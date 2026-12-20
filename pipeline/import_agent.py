"""
import_agent.py
Agente de importação/atualização de dados para o projeto Ukraine OSINT
(usado por app.py). Complementa run_pipeline.py em vez de o substituir.

Diferenças em relação a run_pipeline.py:

1) run_pipeline.py corre as 5 etapas em sequência e PÁRA no primeiro erro
   (subprocess.run(..., check=True)). import_agent.py verifica primeiro o
   que já está em condições de correr (ficheiro de saída existe? está
   desatualizado? há credenciais?) e reporta cada fonte individualmente,
   sem deixar uma fonte em falta impedir as outras.

2) Acrescenta uma fonte nova: ACLED. Os ficheiros
   `data/ukraine_hrp_*_by_month-year_as-of-*.xlsx` já estavam na pasta
   `data/` mas nenhum script os lia (ver docs/METODOLOGIA_SIGNATURE.md,
   secção de limitações, e claude/fontes_dados_osint.md no projeto). Este
   agente junta os três tópicos (civilian targeting, demonstrations,
   political violence) por (Admin1, Admin2, Month, Year) num único
   `data/ukraine_acled_monthly.parquet`. Não precisa de rede nem de
   credenciais — só processa o que já está local — e é resiliente a um
   novo export com uma data "as-of" diferente no nome do ficheiro.

3) Se houver uma chave de API configurada em pipeline/.env
   (ANTHROPIC_API_KEY, OPENAI_API_KEY ou HF_TOKEN), um agente smolagents
   pode decidir o que importar a partir de uma instrução em linguagem
   natural (--query). Sem chave, o modo determinístico (por omissão)
   tenta importar tudo o que tiver credenciais/dependências disponíveis e
   relata claramente o que ficou por fazer e porquê — nunca lança uma
   exceção não tratada para o utilizador.

Uso:
    py -3.11 pipeline\\import_agent.py                       # relatório de estado + importa tudo o que puder
    py -3.11 pipeline\\import_agent.py --dry-run              # só o relatório de estado, não importa nada
    py -3.11 pipeline\\import_agent.py --only firms,acled     # só estas fontes
    py -3.11 pipeline\\import_agent.py --query "atualiza só o UCDP e o ACLED, ignora o resto"
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from common import load_config, load_dotenv

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PIPELINE_DIR.parent

SOURCE_SPECS = {
    "firms": {
        "label": "NASA FIRMS (focos térmicos)",
        "output": lambda cfg: cfg["output_data_dir"] / "FIRMS_UKR.csv",
        "stage_script": "01_download_firms.py",
        "required_env": ["FIRMS_MAP_KEY"],
        "stale_after_days": 3,
        "depends_on": [],
    },
    "ucdp": {
        "label": "UCDP (eventos de conflito)",
        "output": lambda cfg: cfg["output_data_dir"] / "UCDP_Ukraine_2022_Plus.csv",
        "stage_script": "02_download_ucdp.py",
        "required_env": ["UCDP_ACCESS_TOKEN"],
        "stale_after_days": 30,
        "depends_on": [],
    },
    "reference": {
        "label": "GHS / Global Power Plant DB / HOTOSM (infraestrutura)",
        "output": lambda cfg: cfg["output_data_dir"] / "ukraine_power_plants.parquet",
        "stage_script": "03_reference_data.py",
        "required_env": [],  # reaproveita source_root local; URLs em .env são opcionais
        "stale_after_days": 180,
        "depends_on": [],
    },
    "analytics": {
        "label": "Parquet analítico (junta FIRMS + UCDP + GHS + centrais)",
        "output": lambda cfg: cfg["output_data_dir"] / "ukraine_analytics_osint.parquet",
        "stage_script": "04_prepare_analytics.py",
        "required_env": [],
        "stale_after_days": 3,
        "depends_on": ["firms", "ucdp", "reference"],
    },
    "mce": {
        "label": "Cache MCE",
        "output": lambda cfg: cfg["output_data_dir"] / "ukraine_mce_results_v3.parquet",
        "stage_script": "05_build_mce.py",
        "required_env": [],
        "stale_after_days": 3,
        "depends_on": ["analytics"],
    },
}

STAGE_ORDER = ["firms", "ucdp", "reference", "analytics", "mce"]

ACLED_FILENAME_RE = re.compile(
    r"^ukraine_hrp_(?P<topic>.+)_by_month-year_as-of-(?P<asof>[0-9]{1,2}[a-zA-Z]{3}[0-9]{4})\.xlsx$"
)
ACLED_TOPIC_COLUMNS = {
    "civilian_targeting_events_and_fatalities": ("civilian_targeting_events", "civilian_targeting_fatalities"),
    "demonstration_events": ("demonstration_events", None),
    "political_violence_events_and_fatalities": ("political_violence_events", "political_violence_fatalities"),
}
ACLED_MERGE_KEYS = ["Country", "ISO3", "Admin1", "Admin1 Pcode", "Admin2", "Admin2 Pcode", "Month", "Year"]


# =====================================================================
# Frescura / estado das fontes
# =====================================================================
def describe_freshness(config) -> list[dict]:
    """Estado de cada fonte, sem correr nada. Seguro para chamar sempre."""
    now = datetime.now(timezone.utc)
    rows = []
    for key, spec in SOURCE_SPECS.items():
        path = spec["output"](config)
        exists = path.exists()
        age_days = None
        if exists:
            mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            age_days = (now - mtime).days
        missing_env = [name for name in spec["required_env"] if not os.getenv(name)]
        stale = bool(exists and age_days is not None and age_days > spec["stale_after_days"])
        rows.append(
            {
                "source": key,
                "label": spec["label"],
                "path": str(path),
                "exists": exists,
                "age_days": age_days,
                "stale": stale,
                "missing_env": missing_env,
            }
        )
    return rows


def format_freshness_report(rows: list[dict]) -> str:
    lines = []
    for row in rows:
        if not row["exists"]:
            estado = "❌ em falta"
        elif row["stale"]:
            estado = "⚠️ desatualizado"
        else:
            estado = "✅ atual"
        idade = f"{row['age_days']}d" if row["age_days"] is not None else "n/d"
        cred = f" | credenciais em falta: {', '.join(row['missing_env'])}" if row["missing_env"] else ""
        lines.append(f"- {row['label']} ({row['source']}): {estado} (idade={idade}){cred}")
    return "\n".join(lines)


# =====================================================================
# Etapas do pipeline existente (FIRMS/UCDP/reference/analytics/MCE)
# =====================================================================
def run_stage(key: str, config, timeout: int = 1800) -> dict:
    spec = SOURCE_SPECS[key]
    missing_env = [name for name in spec["required_env"] if not os.getenv(name)]
    if missing_env:
        return {
            "source": key,
            "status": "skipped",
            "reason": f"variável(is) em falta: {', '.join(missing_env)} (preencher em pipeline/.env)",
        }
    script = PIPELINE_DIR / spec["stage_script"]
    try:
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=PROJECT_DIR,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return {"source": key, "status": "ok", "stdout": result.stdout[-1000:]}
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "")[-2000:]
        return {"source": key, "status": "error", "reason": stderr or str(exc)}
    except subprocess.TimeoutExpired:
        return {"source": key, "status": "error", "reason": f"tempo limite de {timeout}s excedido"}


def run_all_deterministic(config, only: set | None = None) -> list[dict]:
    """Corre as etapas na ordem de dependência, sem parar no primeiro erro.
    Uma etapa cujo pré-requisito não está disponível (nem já existente em
    disco, nem correu com sucesso nesta mesma chamada) é marcada como
    'skipped', não tentada às cegas."""
    results = []
    completed_ok: set[str] = set()
    for key in STAGE_ORDER:
        if only and key not in only:
            continue
        spec = SOURCE_SPECS[key]
        missing_deps = [
            dep for dep in spec["depends_on"]
            if dep not in completed_ok and not SOURCE_SPECS[dep]["output"](config).exists()
        ]
        if missing_deps:
            results.append(
                {
                    "source": key,
                    "status": "skipped",
                    "reason": f"depende de {missing_deps}, ainda não disponível",
                }
            )
            continue
        result = run_stage(key, config)
        results.append(result)
        if result["status"] == "ok":
            completed_ok.add(key)
    return results


# =====================================================================
# ACLED — normalização local, sem rede nem credenciais
# =====================================================================
def import_acled(data_dir: Path) -> dict:
    """Localiza os exports ACLED (ukraine_hrp_*_by_month-year_as-of-*.xlsx)
    já colocados manualmente em data/, junta os três tópicos por
    (Admin1, Admin2, Month, Year) e grava
    data/ukraine_acled_monthly.parquet. Resiliente a um novo export com
    uma data "as-of" diferente: entre vários ficheiros do mesmo tópico,
    usa o mais recente (por data de modificação)."""
    candidates: dict[str, list[Path]] = {}
    for path in sorted(Path(data_dir).glob("ukraine_hrp_*_by_month-year_as-of-*.xlsx")):
        match = ACLED_FILENAME_RE.match(path.name)
        if not match:
            continue
        candidates.setdefault(match.group("topic"), []).append(path)

    if not candidates:
        return {
            "status": "skip",
            "reason": "nenhum ficheiro ukraine_hrp_*_by_month-year_as-of-*.xlsx encontrado em data/",
        }

    merged = None
    used_files = []
    unknown_topics = [t for t in candidates if t not in ACLED_TOPIC_COLUMNS]

    for topic, (events_col, fatalities_col) in ACLED_TOPIC_COLUMNS.items():
        paths = candidates.get(topic)
        if not paths:
            continue
        chosen = max(paths, key=lambda p: p.stat().st_mtime)
        used_files.append(chosen.name)
        df = pd.read_excel(chosen, sheet_name="Data")
        rename = {"Events": events_col}
        if fatalities_col and "Fatalities" in df.columns:
            rename["Fatalities"] = fatalities_col
        df = df.rename(columns=rename)
        keep_cols = [c for c in ACLED_MERGE_KEYS if c in df.columns] + [
            c for c in rename.values() if c in df.columns
        ]
        df = df[keep_cols]
        merged = df if merged is None else merged.merge(df, on=ACLED_MERGE_KEYS, how="outer")

    if merged is None:
        return {
            "status": "skip",
            "reason": f"ficheiros encontrados não correspondem aos tópicos esperados: {list(candidates)}",
        }

    output_path = Path(data_dir) / "ukraine_acled_monthly.parquet"
    merged.to_parquet(output_path, index=False)
    result = {
        "status": "ok",
        "output": str(output_path),
        "rows": len(merged),
        "files_used": used_files,
    }
    if unknown_topics:
        result["aviso"] = f"tópicos não reconhecidos, ignorados: {unknown_topics}"
    return result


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


def run_with_agent(query: str, config):
    """Devolve a resposta do agente, ou None se não houver modelo configurado
    (quem chamar deve cair para o modo determinístico nesse caso)."""
    model = _build_llm_model()
    if model is None:
        return None

    from smolagents import CodeAgent, tool

    @tool
    def estado_das_fontes() -> str:
        """Devolve o estado de frescura de cada fonte de dados: se existe,
        há quantos dias, e se faltam credenciais para a atualizar."""
        return format_freshness_report(describe_freshness(config))

    @tool
    def importar_fonte(fonte: str) -> str:
        """Corre a etapa do pipeline para uma fonte específica, respeitando
        as dependências já existentes em disco.

        Args:
            fonte: uma de "firms", "ucdp", "reference", "analytics", "mce".
        """
        if fonte not in SOURCE_SPECS:
            return f"Fonte desconhecida: {fonte}. Válidas: {list(SOURCE_SPECS)}"
        spec = SOURCE_SPECS[fonte]
        missing_deps = [d for d in spec["depends_on"] if not SOURCE_SPECS[d]["output"](config).exists()]
        if missing_deps:
            return f"Não corrida: depende de {missing_deps}, que ainda não está disponível."
        return str(run_stage(fonte, config))

    @tool
    def importar_acled() -> str:
        """Normaliza os ficheiros ACLED (ukraine_hrp_*.xlsx) já presentes em
        data/ para data/ukraine_acled_monthly.parquet. Não precisa de
        credenciais nem de rede — processa só o que já está local."""
        return str(import_acled(config["output_data_dir"]))

    tools = [estado_das_fontes, importar_fonte, importar_acled]
    agent = CodeAgent(tools=tools, model=model, max_steps=8)
    instrucoes = (
        "Ês um agente de importação de dados para um projeto OSINT sobre a "
        "Ucrânia (app.py). Usa estado_das_fontes para veres o que está "
        "desatualizado, em falta, ou sem credenciais, ANTES de decidires o "
        "que importar. Usa importar_fonte respeitando a ordem de "
        "dependências: firms, ucdp e reference antes de analytics; "
        "analytics antes de mce. Usa importar_acled sempre que fizer "
        "sentido — não precisa de credenciais nem de rede. Não tentes "
        "importar uma fonte cujas credenciais faltam; reporta isso ao "
        "utilizador em vez de falhar silenciosamente. No fim, resume em "
        "português europeu o que foi atualizado, o que foi ignorado e "
        "porquê, e o que precisa de ação humana (ex: preencher uma chave "
        "em pipeline/.env).\n\n"
        f"Pedido do utilizador: {query}"
    )
    return agent.run(instrucoes)


# =====================================================================
# CLI
# =====================================================================
def main():
    load_dotenv()
    config = load_config()

    parser = argparse.ArgumentParser(description="Agente de importação de dados do projeto Ukraine OSINT.")
    parser.add_argument("--dry-run", action="store_true", help="Só mostra o estado de frescura, não importa nada.")
    parser.add_argument(
        "--query",
        type=str,
        default=None,
        help="Instrução em linguagem natural para o agente smolagents (requer ANTHROPIC_API_KEY/OPENAI_API_KEY/HF_TOKEN em pipeline/.env).",
    )
    parser.add_argument(
        "--only",
        type=str,
        default=None,
        help="Lista de fontes separadas por vírgula (firms,ucdp,reference,analytics,mce,acled). Por omissão, todas.",
    )
    args = parser.parse_args()

    print("=== Estado das fontes ===")
    print(format_freshness_report(describe_freshness(config)))
    acled_files = list(Path(config["output_data_dir"]).glob("ukraine_hrp_*_by_month-year_as-of-*.xlsx"))
    acled_out = Path(config["output_data_dir"]) / "ukraine_acled_monthly.parquet"
    print(
        f"- ACLED (acled): {'✅ normalizado' if acled_out.exists() else '⚠️ ainda não normalizado'} "
        f"({len(acled_files)} ficheiro(s) fonte encontrados)"
    )

    if args.dry_run:
        return

    only = set(part.strip() for part in args.only.split(",")) if args.only else None

    if args.query:
        response = run_with_agent(args.query, config)
        if response is not None:
            print("\n=== Resposta do agente ===")
            print(response)
            return
        print(
            "\n⚠️ Nenhuma chave de API configurada (ANTHROPIC_API_KEY / OPENAI_API_KEY / HF_TOKEN em "
            "pipeline/.env) — a ignorar --query e a cair para o modo determinístico."
        )

    if not only or "acled" in only:
        print("\n=== ACLED (local, sem credenciais nem rede) ===")
        print(import_acled(config["output_data_dir"]))

    print("\n=== Etapas do pipeline (firms/ucdp/reference/analytics/mce) ===")
    for result in run_all_deterministic(config, only=only):
        print(result)


if __name__ == "__main__":
    main()
