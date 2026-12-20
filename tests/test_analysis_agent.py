import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))

from analysis_agent import (  # noqa: E402
    attach_acled_context,
    rank_risk_candidates,
    run_experimental_gtwr,
    _normalize_adm1_to_acled,
)


def _base_events():
    return pd.DataFrame(
        {
            "Fire_ID": ["fire_00001", "fire_00002", "fire_00003", "fire_00004"],
            "latitude": [47.88, 47.78, 50.10, 49.50],
            "longitude": [35.19, 37.07, 30.20, 36.00],
            "acq_date": pd.to_datetime(["2026-05-05", "2026-05-04", "2026-05-03", "2026-05-04"]),
            "ADM1_Estado_Distrito": ["Zaporizhia Oblast", "Donetsk Oblast", "Kyiv Oblast", "Autonomous Republic of Crimea"],
            "Signature_Class": [
                "🎯 Indicio de Ataque/Impacto",
                "🏭 Incendio Prolongado em Zona Critica",
                "🌾 Provavel Queima Agricola/Florestal",
                "❓ Indeterminado (evidencia insuficiente)",
            ],
            "Signature_Confidence": ["Media", "Media", "Media", "Baixa"],
            "Signature_Evidence": ["ev1", "ev2", "ev3", "ev4"],
            "mce_risk_index": [0.55, 0.40, 0.10, 0.20],
            "risk_level": ["Médio", "Médio", "Baixo", "Baixo"],
            "main_factor": ["Militar", "Militar", "Termico", "Urbano"],
        }
    )


def test_normalize_adm1_strips_oblast_suffix_and_applies_aliases():
    assert _normalize_adm1_to_acled("Donetsk Oblast") == "Donetsk"
    assert _normalize_adm1_to_acled("Autonomous Republic of Crimea") == "Crimea"
    assert _normalize_adm1_to_acled("Kyiv City") == "Kyiv"


def test_rank_without_acled_orders_by_signature_then_mce():
    df = _base_events()
    df = attach_acled_context(df, None)
    ranked = rank_risk_candidates(df, acled_available=False, top_n=10)
    assert list(ranked["Fire_ID"]) == ["fire_00001", "fire_00002", "fire_00004", "fire_00003"]
    assert ranked.iloc[0]["composite_score"] > ranked.iloc[1]["composite_score"]
    assert "sem dados ACLED" in ranked.iloc[0]["Evidence"]


def test_rank_with_acled_corroboration_boosts_score():
    df = _base_events()
    acled = pd.DataFrame(
        {
            "Admin1": ["Zaporizhia", "Zaporizhia"],
            "Month": ["May", "May"],
            "Year": ["2026", "2026"],
            "civilian_targeting_events": [50, 50],
            "political_violence_events": [1000, 1000],
            "demonstration_events": [0, 0],
        }
    )
    df_no_acled = attach_acled_context(df.copy(), None)
    df_with_acled = attach_acled_context(df.copy(), acled)

    ranked_no_acled = rank_risk_candidates(df_no_acled, acled_available=False, top_n=1)
    ranked_with_acled = rank_risk_candidates(df_with_acled, acled_available=True, top_n=1)

    assert ranked_with_acled.iloc[0]["Fire_ID"] == "fire_00001"
    assert ranked_with_acled.iloc[0]["composite_score"] > ranked_no_acled.iloc[0]["composite_score"]
    # As duas linhas do fixture (mesma oblast/mês/ano) são somadas: 50+50=100.
    assert "ataques_civis=100" in ranked_with_acled.iloc[0]["Evidence"]


def test_min_signature_filters_correctly():
    df = attach_acled_context(_base_events(), None)
    only_attack = rank_risk_candidates(df, acled_available=False, top_n=10, min_signature="attack")
    assert list(only_attack["Fire_ID"]) == ["fire_00001"]

    critical = rank_risk_candidates(df, acled_available=False, top_n=10, min_signature="critical")
    assert set(critical["Fire_ID"]) == {"fire_00001", "fire_00002"}


def test_attach_acled_context_year_dtype_mismatch_does_not_crash():
    df = _base_events()
    acled = pd.DataFrame(
        {
            "Admin1": ["Donetsk"],
            "Month": ["May"],
            "Year": [2026],  # int, não str — o merge deve normalizar sozinho
            "civilian_targeting_events": [10],
            "political_violence_events": [20],
            "demonstration_events": [1],
        }
    )
    merged = attach_acled_context(df, acled)
    donetsk_row = merged[merged["Fire_ID"] == "fire_00002"].iloc[0]
    assert donetsk_row["acled_civilian_targeting_events"] == 10
    assert "ataques_civis=10" in donetsk_row["acled_context"]


def test_run_experimental_gtwr_skips_cleanly_with_too_few_events():
    df = _base_events()
    df["UCDP_Dist_km"] = [1.0, 2.0, 3.0, 4.0]
    df["Urban_Density"] = [10.0, 20.0, 30.0, 40.0]
    df["Persistence_Days"] = [1, 2, 3, 1]
    df["FRP_Density"] = [50.0, 30.0, 5.0, 10.0]
    result = run_experimental_gtwr(df)
    assert result["status"] == "skipped"
    assert "eventos válidos" in result["reason"] or "mgtwr" in result["reason"]
