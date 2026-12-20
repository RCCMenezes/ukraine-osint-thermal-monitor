"""
signature_engine.py

Motor heuristico e transparente para distinguir, entre os focos termicos
FIRMS, quais tem maior probabilidade de resultar de um ataque/impacto
(bombardeamento, mísseis, munições a explodir) dos que sao mais
consistentes com incendio agricola/florestal de rotina ou fogo industrial
persistente.

==========================================================================
AVISO IMPORTANTE - LER ANTES DE CONFIAR NO RESULTADO
==========================================================================
Este motor NAO e um classificador validado nem calibrado. A literatura
cientifica sobre o tema mostra que esta e uma questao genuinamente dificil:

- Bellingcat ("Scorched Earth: Using NASA Fire Data to Monitor War Zones",
  2022) usa FRP anormalmente alto, alta confianca, progressao espacial ao
  longo de dias e MUITO contexto geografico/OSINT complementar - nunca
  trata o FRP como prova isolada.

- Um estudo publicado na Scientific Reports (2026), "Conflict monitoring
  with VIIRS Nightfire: the war in Ukraine", usando um produto pensado
  especificamente para caracterizar a temperatura da fonte termica, NAO
  conseguiu separar de forma fiavel eventos militares de ruido de fundo
  so pela assinatura termica. Os autores relatam explicitamente que nao
  encontraram relacao estatisticamente significativa entre distancia a
  linha de frente e numero de detecoes VIIRS Nightfire, mesmo depois de
  excluir uma base de emissores industriais permanentes.

Tratar as classificacoes abaixo como PISTAS a investigar (tal como o
proprio "risk_level" do MCE), nunca como prova de bombardeamento. Cada
evento inclui `Signature_Evidence`, uma string legivel com os valores
exatos usados, precisamente para permitir auditoria e desconfianca.

Limitacoes especificas desta implementacao (ver docs/METODOLOGIA_SIGNATURE.md):
- `FIRMS_UKR.csv` cobre so uma janela de ~5 dias; nao ha baseline
  historico multianual para detetar recorrencia sazonal agricola
  (precisaria de reconsultar a API FIRMS com FIRMS_MAP_KEY para varios
  anos na mesma epoca).
- `UCDP_Ukraine_2022_Plus.csv` so tem o ano do evento (`year`), nao a
  data exata (`date_start`/`date_end` existem na API UCDP mas nao foram
  incluidos no CSV exportado - ver pipeline/02_download_ucdp.py). A
  correspondencia com o foco termico usa so distancia, nunca tempo.
- Nao ha lista de emissores industriais permanentes (refinarias,
  cimenteiras, gas flares) para os excluir, ao contrario da metodologia
  VIIRS Nightfire usada no estudo academico citado acima.
- Os limiares de "alta densidade FRP" e "alta densidade urbana" sao
  relativos ao proprio conjunto de dados carregado (quantis), nao
  valores absolutos validados cientificamente.
==========================================================================
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

try:  # import relativo (pacote) ou direto (scripts antigos)
    from mce_engine.evidence import apply_calibration, attack_score, load_calibration, model_predict
except ImportError:  # pragma: no cover
    from evidence import apply_calibration, attack_score, load_calibration, model_predict

# Calibração gerada por pipeline/validate_signature.py (validação 2024–2025).
CALIBRATION_PATH = Path(__file__).resolve().parent.parent / "data" / "signature_calibration.json"

# Tamanho da grelha usada para agrupar detecoes do "mesmo" foco entre
# passagens do satelite. ~0.01 grau ~ 1.1 km na latitude da Ucrania -
# maior que o pixel VIIRS (~375 m) para absorver jitter de geolocalizacao,
# menor o suficiente para nao juntar focos genuinamente distintos.
PERSISTENCE_GRID_DEG = 0.01

# Quantis usados para definir "alto" dentro do proprio lote de dados
# carregado (nao sao limiares absolutos).
HIGH_DENSITY_QUANTILE = 0.75
URBAN_HIGH_QUANTILE = 0.75

# Distancia a uma central eletrica abaixo da qual se considera
# "proximidade a infraestrutura critica", alinhado com o decay de 5 km
# ja usado no score_infra do mce_core.py.
PP_PROXIMITY_KM = 5.0

REQUIRED_OUTPUT_COLUMNS = [
    "FRP_Density",
    "Persistence_Days",
    "Signature_Class",
    "Signature_Confidence",
    "Signature_Evidence",
]


def _safe_series(df: pd.DataFrame, col: str, default: float = 0.0) -> pd.Series:
    if col in df.columns:
        return pd.to_numeric(df[col], errors="coerce").fillna(default)
    return pd.Series(default, index=df.index, dtype=float)


def compute_persistence(df: pd.DataFrame, grid_deg: float = PERSISTENCE_GRID_DEG) -> pd.Series:
    """Conta em quantos dias distintos uma mesma celula de grelha foi detetada.

    1 dia  -> deteccao isolada: assinatura mais compativel com um evento
              pontual (impacto/explosao), mas tambem pode ser so um
              incendio pequeno que se apagou ou saiu da faixa de deteccao.
    >=2 dias -> frente que persiste/se espalha ao longo de passagens
              sucessivas: mais compativel com incendio a arder (agricola,
              florestal, ou um deposito/infraestrutura atingida que continua
              a arder durante dias).
    """
    if df.empty or "acq_date" not in df.columns or "latitude" not in df.columns:
        return pd.Series(1, index=df.index, dtype=int)

    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    cell_lat = (lat / grid_deg).round() * grid_deg
    cell_lon = (lon / grid_deg).round() * grid_deg
    grid_key = pd.Series(list(zip(cell_lat, cell_lon)), index=df.index)

    dates = pd.to_datetime(df["acq_date"], errors="coerce")
    tmp = pd.DataFrame({"grid": grid_key, "date": dates})
    counts = tmp.groupby("grid")["date"].transform("nunique")
    return counts.fillna(1).astype(int)


def _relative_high_flag(series: pd.Series, quantile: float, min_samples: int = 5) -> pd.Series:
    """Sinaliza valores "altos" em relacao ao proprio lote carregado.

    Guarda-se contra dois casos degenerados que um simples `.quantile()`
    nao trata bem:
    - poucos pontos no lote (a estatistica nao e confiavel) -> devolve
      tudo False em vez de um limiar instavel;
    - a maioria dos valores e igual/zero (comum em `Urban_Density` para
      focos rurais) -> o quantil pode cair em zero e marcar tudo como
      "alto" com um `>=`; aqui usa-se `>` estrito e um piso em zero.
    """
    valid = series.dropna()
    if len(valid) < min_samples:
        return pd.Series(False, index=series.index)
    threshold = valid.quantile(quantile)
    if not np.isfinite(threshold) or threshold <= 0:
        return series.fillna(0) > 0
    return series.fillna(0) > threshold


def _evidence_row(row: pd.Series) -> str:
    def fmt(value, suffix="", digits=1):
        try:
            numeric = float(value)
            if not np.isfinite(numeric):
                return "n/d"
            return f"{numeric:.{digits}f}{suffix}"
        except (TypeError, ValueError):
            return "n/d"

    parts = [
        f"FRP={fmt(row.get('frp'), 'MW')}",
        f"densidade_FRP={fmt(row.get('FRP_Density'), 'MW/km2')}",
        f"persistencia={int(row.get('Persistence_Days', 1))}d",
        f"dist_UCDP={fmt(row.get('UCDP_Dist_km'), 'km')}",
        f"dist_central={fmt(row.get('Dist_to_PP_km'), 'km')}",
        f"densidade_urbana={fmt(row.get('Urban_Density'), '', 2)}",
        f"conflito_proximo={'sim' if bool(row.get('Is_Conflict')) else 'nao'}",
        f"confianca_FIRMS={row.get('confidence', 'n/d')}",
    ]
    # Evidências novas (19/12/2026), só se as colunas existirem.
    if "UCDP_Recent_Dist_km" in row:
        parts.append(f"UCDP_90d={fmt(row.get('UCDP_Recent_Dist_km'), 'km')}")
    if "N_Sensors" in row:
        parts.append(f"sensores={int(row.get('N_Sensors') or 0)}")
    if "Baseline_Months" in row:
        parts.append(
            f"pre_guerra={int(row.get('Baseline_Months') or 0)}meses/"
            f"{int(row.get('Baseline_Season_Years') or 0)}anos_epoca"
        )
    if "UCDP_Covered" in row:
        if bool(row.get("UCDP_Covered")):
            parts.append(f"UCDP_mesmo_periodo={'SIM' if bool(row.get('UCDP_Match')) else 'nao'}")
        else:
            parts.append("UCDP_mesmo_periodo=ainda_sem_dados")
    if "ACLED_Covered" in row:
        if bool(row.get("ACLED_Covered")):
            parts.append(f"ACLED_mesmo_periodo={'SIM' if bool(row.get('ACLED_Match')) else 'nao'}")
        else:
            parts.append("ACLED_mesmo_periodo=ainda_sem_dados")
    if "GDELT_Covered" in row:
        if bool(row.get("GDELT_Match")):
            parts.append(
                f"GDELT_noticias=SIM({int(row.get('GDELT_N_Events') or 0)} eventos, "
                f"{int(row.get('GDELT_N_Articles') or 0)} artigos; confirmacao fraca)"
            )
        elif bool(row.get("GDELT_Covered")):
            parts.append("GDELT_noticias=nao")
        else:
            parts.append("GDELT_noticias=ainda_sem_dados")
    if pd.notna(row.get("Raion_PV_Events_M1", np.nan)):
        parts.append(
            f"ACLED_raion_mes_anterior={int(row.get('Raion_PV_Events_M1'))} eventos"
            f"({int(row.get('Raion_Civ_Events_M1') or 0)} contra civis; {row.get('Raion_Name', '')})"
        )
    if "Attack_Score" in row:
        parts.append(f"score={fmt(row.get('Attack_Score'), '', 2)}")
    if "Prob_Confirmacao_UCDP" in row:
        parts.append(f"P_confirmacao={fmt(100 * row.get('Prob_Confirmacao_UCDP', np.nan), '%', 0)}")
    return " | ".join(parts)


def compute_signature(df: pd.DataFrame, use_calibration: bool = True) -> pd.DataFrame:
    """Adiciona colunas de assinatura de evento. Nao modifica o dataframe original.

    Colunas adicionadas: FRP_Density, Persistence_Days, Signature_Class,
    Signature_Confidence, Signature_Evidence.
    """
    out = df.copy()

    if out.empty:
        for col in REQUIRED_OUTPUT_COLUMNS:
            out[col] = pd.Series(dtype="object")
        return out

    frp = _safe_series(out, "frp", 0.0)
    scan = _safe_series(out, "scan", np.nan)
    track = _safe_series(out, "track", np.nan)
    pixel_area = (scan * track).replace(0, np.nan)
    # MW/km2; se scan/track nao existirem (dado antigo), recua para o FRP bruto.
    frp_density = frp / pixel_area
    out["FRP_Density"] = frp_density.where(pixel_area.notna(), frp)

    out["Persistence_Days"] = compute_persistence(out)

    urban = _safe_series(out, "Urban_Density", 0.0)
    dist_pp = _safe_series(out, "Dist_to_PP_km", np.inf)
    if "Is_Conflict" in out.columns:
        is_conflict = out["Is_Conflict"].fillna(False).astype(bool)
    else:
        is_conflict = pd.Series(False, index=out.index)

    high_density = _relative_high_flag(out["FRP_Density"], HIGH_DENSITY_QUANTILE)
    high_urban = _relative_high_flag(urban, URBAN_HIGH_QUANTILE)
    isolated = out["Persistence_Days"] <= 1
    sustained = out["Persistence_Days"] >= 2
    near_infra = (dist_pp <= PP_PROXIMITY_KM) | high_urban

    classes = pd.Series("🔥 Foco Termico Nao Classificado", index=out.index)
    confidence = pd.Series("Baixa", index=out.index)

    cond_attack = is_conflict & isolated & high_density & near_infra
    classes = classes.mask(cond_attack, "🎯 Indicio de Ataque/Impacto")
    confidence = confidence.mask(cond_attack, "Media")

    cond_prolonged = sustained & (is_conflict | near_infra) & ~cond_attack
    classes = classes.mask(cond_prolonged, "🏭 Incendio Prolongado em Zona Critica")
    confidence = confidence.mask(cond_prolonged, "Media")

    cond_agri = sustained & ~is_conflict & ~near_infra & ~cond_attack & ~cond_prolonged
    classes = classes.mask(cond_agri, "🌾 Provavel Queima Agricola/Florestal")
    confidence = confidence.mask(cond_agri, "Media")

    cond_isolated_benign = isolated & ~is_conflict & ~near_infra & ~high_density
    classes = classes.mask(
        cond_isolated_benign & (classes == "🔥 Foco Termico Nao Classificado"),
        "❓ Indeterminado (evidencia insuficiente)",
    )

    # --- Evidências novas (19/12/2026); sem efeito se as colunas faltarem ---
    def flag(name):
        if name in out.columns:
            return out[name].fillna(False).astype(bool)
        return pd.Series(False, index=out.index)

    industrial = flag("Baseline_Industrial")
    seasonal = flag("Baseline_Seasonal")
    multi_sensor = _safe_series(out, "N_Sensors", 1) >= 2
    # Confirmação no mesmo período por UCDP ou, se existir, ACLED.
    ucdp_confirmed = (flag("UCDP_Match") & flag("UCDP_Covered")) | (flag("ACLED_Match") & flag("ACLED_Covered"))

    # Emissor permanente pré-guerra: deixa de ser "indício de ataque", salvo
    # se houver confirmação UCDP no mesmo período.
    cond_industrial = industrial & ~ucdp_confirmed
    classes = classes.mask(cond_industrial, INDUSTRIAL_CLASS)
    confidence = confidence.mask(cond_industrial, "Media")

    # Queimada sazonal recorrente fora de conflito recente.
    cond_seasonal = seasonal & ~is_conflict & ~cond_industrial & (classes != "🎯 Indicio de Ataque/Impacto")
    classes = classes.mask(cond_seasonal, "🌾 Provavel Queima Agricola/Florestal")
    confidence = confidence.mask(cond_seasonal, "Media")

    # Confiança "Alta" num indício de ataque visto por >= 2 sensores ou
    # confirmado pelo UCDP no mesmo período.
    is_attack = classes == "🎯 Indicio de Ataque/Impacto"
    confidence = confidence.mask(is_attack & (multi_sensor | ucdp_confirmed), "Alta")
    # Um evento UCDP confirmado a <= 10 km e +-2 dias promove a indício.
    promote = ucdp_confirmed & ~is_attack & ~cond_industrial
    classes = classes.mask(promote, "🎯 Indicio de Ataque/Impacto")
    confidence = confidence.mask(promote, "Alta")

    # Attack_Score: modelo logístico ajustado na validação (se existir em
    # data/signature_calibration.json); senão, a soma ponderada heurística.
    calibration = load_calibration(CALIBRATION_PATH) if use_calibration else None
    if calibration and calibration.get("model"):
        score = model_predict(out, calibration["model"])
    else:
        score, _components = attack_score(out)
    out["Attack_Score"] = score
    prob = apply_calibration(score, calibration)
    out["Prob_Confirmacao_UCDP"] = prob

    # Com modelo validado, a classe "Indício de Ataque" segue a probabilidade
    # calibrada (na validação 2024–2025 a regra heurística acertava só ~37%).
    if calibration and calibration.get("model") and prob.notna().any():
        threshold = float(calibration.get("attack_threshold", ATTACK_PROB_THRESHOLD))
        high = float(calibration.get("high_threshold", HIGH_PROB_THRESHOLD))
        is_attack = classes == "🎯 Indicio de Ataque/Impacto"
        demote = is_attack & (prob < threshold) & ~ucdp_confirmed
        classes = classes.mask(demote, "🔥 Foco Termico Nao Classificado")
        confidence = confidence.mask(demote, "Baixa")
        # Sem exclusão industrial: na validação as células industriais pré-guerra
        # coincidiram com UCDP quase tanto como as outras (18% vs 20%); o modelo
        # já pondera Baseline_Industrial. A evidência mostra 'pre_guerra=...'.
        promote_prob = prob >= threshold
        classes = classes.mask(promote_prob, "🎯 Indicio de Ataque/Impacto")
        confidence = confidence.mask(promote_prob, "Media")
        confidence = confidence.mask(promote_prob & (prob >= high), "Alta")
        confidence = confidence.mask(ucdp_confirmed & (classes == "🎯 Indicio de Ataque/Impacto"), "Alta")

    out["Signature_Class"] = classes
    out["Signature_Confidence"] = confidence
    out["Signature_Evidence"] = out.apply(_evidence_row, axis=1)
    return out


INDUSTRIAL_CLASS = "🏭 Emissor Permanente (pre-guerra)"
ATTACK_PROB_THRESHOLD = 0.40
HIGH_PROB_THRESHOLD = 0.55


SIGNATURE_COLOR_MAP = {
    "🎯 Indicio de Ataque/Impacto": "#ff0033",
    "🏭 Incendio Prolongado em Zona Critica": "#ff8800",
    "🌾 Provavel Queima Agricola/Florestal": "#33cc33",
    "❓ Indeterminado (evidencia insuficiente)": "#999999",
    "🔥 Foco Termico Nao Classificado": "#ffffff",
    "🏭 Emissor Permanente (pre-guerra)": "#8e44ad",
}
