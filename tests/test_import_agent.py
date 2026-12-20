import os
import sys
import time

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))

from import_agent import describe_freshness, import_acled  # noqa: E402


def _write_acled_xlsx(path, topic_rows):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        pd.DataFrame(topic_rows).to_excel(writer, sheet_name="Data", index=False)


def test_import_acled_merges_three_topics(tmp_path):
    base_row = {
        "Country": "Ukraine", "ISO3": "UKR", "Admin1": "Donetsk Oblast", "Admin1 Pcode": "UA14",
        "Admin2": "Bakhmutskyi", "Admin2 Pcode": "UA1402", "Month": "January", "Year": "2024",
    }
    _write_acled_xlsx(
        tmp_path / "ukraine_hrp_civilian_targeting_events_and_fatalities_by_month-year_as-of-01jan2025.xlsx",
        [{**base_row, "Events": 3, "Fatalities": 5}],
    )
    _write_acled_xlsx(
        tmp_path / "ukraine_hrp_demonstration_events_by_month-year_as-of-01jan2025.xlsx",
        [{**base_row, "Events": 1}],
    )
    _write_acled_xlsx(
        tmp_path / "ukraine_hrp_political_violence_events_and_fatalities_by_month-year_as-of-01jan2025.xlsx",
        [{**base_row, "Events": 4, "Fatalities": 2}],
    )

    result = import_acled(tmp_path)
    assert result["status"] == "ok"
    assert result["rows"] == 1
    assert len(result["files_used"]) == 3

    merged = pd.read_parquet(tmp_path / "ukraine_acled_monthly.parquet")
    row = merged.iloc[0]
    assert row["civilian_targeting_events"] == 3
    assert row["civilian_targeting_fatalities"] == 5
    assert row["demonstration_events"] == 1
    assert row["political_violence_events"] == 4
    assert row["political_violence_fatalities"] == 2


def test_import_acled_picks_most_recent_export_per_topic(tmp_path):
    base_row = {
        "Country": "Ukraine", "ISO3": "UKR", "Admin1": "Kharkiv Oblast", "Admin1 Pcode": "UA63",
        "Admin2": "Kharkivskyi", "Admin2 Pcode": "UA6310", "Month": "March", "Year": "2025",
    }
    old_path = tmp_path / "ukraine_hrp_civilian_targeting_events_and_fatalities_by_month-year_as-of-01jan2025.xlsx"
    new_path = tmp_path / "ukraine_hrp_civilian_targeting_events_and_fatalities_by_month-year_as-of-01mar2025.xlsx"
    _write_acled_xlsx(old_path, [{**base_row, "Events": 1, "Fatalities": 0}])
    time.sleep(0.05)
    _write_acled_xlsx(new_path, [{**base_row, "Events": 9, "Fatalities": 9}])

    result = import_acled(tmp_path)
    assert result["status"] == "ok"
    assert new_path.name in result["files_used"]
    assert old_path.name not in result["files_used"]

    merged = pd.read_parquet(tmp_path / "ukraine_acled_monthly.parquet")
    assert merged.iloc[0]["civilian_targeting_events"] == 9


def test_import_acled_skips_cleanly_when_no_files(tmp_path):
    result = import_acled(tmp_path)
    assert result["status"] == "skip"
    assert "reason" in result


def test_describe_freshness_reports_missing_credentials(monkeypatch, tmp_path):
    monkeypatch.delenv("FIRMS_MAP_KEY", raising=False)
    monkeypatch.delenv("UCDP_ACCESS_TOKEN", raising=False)
    config = {"output_data_dir": tmp_path}
    rows = describe_freshness(config)
    firms_row = next(r for r in rows if r["source"] == "firms")
    assert firms_row["exists"] is False
    assert "FIRMS_MAP_KEY" in firms_row["missing_env"]


def test_describe_freshness_flags_stale_file(tmp_path, monkeypatch):
    monkeypatch.setenv("UCDP_ACCESS_TOKEN", "x")
    ucdp_file = tmp_path / "UCDP_Ukraine_2022_Plus.csv"
    ucdp_file.write_text("id,year\n1,2024\n")
    old_time = time.time() - 40 * 86400  # 40 dias, acima do limite de 30
    os.utime(ucdp_file, (old_time, old_time))
    config = {"output_data_dir": tmp_path}
    rows = describe_freshness(config)
    ucdp_row = next(r for r in rows if r["source"] == "ucdp")
    assert ucdp_row["exists"] is True
    assert ucdp_row["stale"] is True
