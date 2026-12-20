"""Módulo ACLED opcional: desligado por omissão, ligado por config ou USE_ACLED."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

import common  # noqa: E402
import raion_context  # noqa: E402


def test_acled_off_by_default(monkeypatch):
    monkeypatch.setattr(common, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv("USE_ACLED", raising=False)
    assert common.acled_enabled({}) is False
    assert common.acled_enabled({"use_acled": False}) is False
    assert common.acled_enabled({"use_acled": True}) is True


def test_acled_env_overrides_config(monkeypatch):
    monkeypatch.setattr(common, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("USE_ACLED", "1")
    assert common.acled_enabled({"use_acled": False}) is True
    monkeypatch.setenv("USE_ACLED", "0")
    assert common.acled_enabled({"use_acled": True}) is False


def test_load_reference_skips_acled_when_off(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(raion_context, "load_boundaries", lambda d: "fronteiras")
    monkeypatch.setattr(raion_context, "load_monthly", lambda d: called.append(1) or pd.DataFrame())
    monkeypatch.setattr(raion_context, "load_access", lambda d: None)
    off = raion_context.load_reference(tmp_path, use_acled=False)
    assert off["monthly"] is None and not called
    on = raion_context.load_reference(tmp_path, use_acled=True)
    assert on["monthly"] is not None and called
