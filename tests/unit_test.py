"""
test_ingestion_unit.py -- Unit tests for the three ingestion tools.

These tests do NOT require a GOOGLE_GENAI_API_KEY or any network access.
They call the underlying tool functions directly, bypassing ADK entirely.

Run with:
    pytest tests/test_ingestion_unit.py -v
"""

import json
import os
import sys
import tempfile
import pytest

# Make /tools importable regardless of where pytest is invoked from
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from load_csv import load_csv
from parse_single_value import parse_single_value
from validate_schema import validate_schema


# ===========================================================================
# Fixtures
# ===========================================================================

@pytest.fixture
def daily_csv(tmp_path):
    """Creates a temporary CSV with daily granularity spanning 3 months."""
    content = (
        "date,kwh\n"
        "2024-01-05,10.0\n"
        "2024-01-15,12.5\n"
        "2024-01-25,11.0\n"  # Jan total: 33.5
        "2024-02-05,9.0\n"
        "2024-02-20,8.5\n"   # Feb total: 17.5
        "2024-03-10,15.0\n"
        "2024-03-20,14.0\n"  # Mar total: 29.0
    )
    p = tmp_path / "consumption.csv"
    p.write_text(content)
    return str(p)


@pytest.fixture
def monthly_csv(tmp_path):
    """Creates a temporary CSV with monthly granularity."""
    content = (
        "date,kwh\n"
        "2024-01-01,350.0\n"
        "2024-02-01,310.0\n"
        "2024-03-01,290.0\n"
        "2024-04-01,270.0\n"
        "2024-05-01,260.0\n"
        "2024-06-01,300.0\n"
        "2024-07-01,420.0\n"
        "2024-08-01,410.0\n"
        "2024-09-01,320.0\n"
        "2024-10-01,280.0\n"
        "2024-11-01,295.0\n"
        "2024-12-01,340.0\n"
    )
    p = tmp_path / "monthly.csv"
    p.write_text(content)
    return str(p)


@pytest.fixture
def alternate_columns_csv(tmp_path):
    """CSV using 'timestamp' and 'consumption' column names."""
    content = (
        "timestamp,consumption\n"
        "2024-01-10,200.0\n"
        "2024-02-10,180.0\n"
    )
    p = tmp_path / "alt.csv"
    p.write_text(content)
    return str(p)


# ===========================================================================
# Tests: load_csv
# ===========================================================================

class TestLoadCsv:

    def test_daily_csv_aggregates_to_monthly(self, daily_csv):
        result = load_csv(daily_csv)
        assert result["source"] == "csv"
        assert "monthly_kwh" in result
        monthly = result["monthly_kwh"]
        assert pytest.approx(monthly["2024-01"], 0.01) == 33.5
        assert pytest.approx(monthly["2024-02"], 0.01) == 17.5
        assert pytest.approx(monthly["2024-03"], 0.01) == 29.0

    def test_monthly_csv_passthrough(self, monthly_csv):
        result = load_csv(monthly_csv)
        monthly = result["monthly_kwh"]
        assert len(monthly) == 12
        assert pytest.approx(monthly["2024-07"], 0.01) == 420.0

    def test_alternate_column_names(self, alternate_columns_csv):
        result = load_csv(alternate_columns_csv)
        assert "2024-01" in result["monthly_kwh"]
        assert "2024-02" in result["monthly_kwh"]

    def test_file_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            load_csv("/nonexistent/path/file.csv")

    def test_missing_date_column_raises(self, tmp_path):
        bad = tmp_path / "bad.csv"
        bad.write_text("reading,kwh\n1,100\n")
        with pytest.raises(ValueError, match="date column"):
            load_csv(str(bad))

    def test_missing_kwh_column_raises(self, tmp_path):
        bad = tmp_path / "bad2.csv"
        bad.write_text("date,watts\n2024-01-01,100\n")
        with pytest.raises(ValueError, match="kWh column"):
            load_csv(str(bad))


# ===========================================================================
# Tests: parse_single_value
# ===========================================================================

class TestParseSingleValue:

    def test_annual_split_evenly(self):
        result = parse_single_value(4800.0)
        assert result["source"] == "single_value"
        assert result["annual_kwh"] == 4800.0
        monthly = result["monthly_kwh"]
        assert len(monthly) == 12
        for v in monthly.values():
            assert pytest.approx(v, 0.01) == 400.0

    def test_integer_input_accepted(self):
        result = parse_single_value(3600)
        assert result["annual_kwh"] == 3600.0

    def test_string_number_accepted(self):
        # User might pass "4500" as a string — agent should coerce
        result = parse_single_value("4500")
        assert result["annual_kwh"] == 4500.0

    def test_zero_raises(self):
        with pytest.raises(ValueError, match="positive"):
            parse_single_value(0)

    def test_negative_raises(self):
        with pytest.raises(ValueError, match="positive"):
            parse_single_value(-100)

    def test_non_numeric_raises(self):
        with pytest.raises(ValueError):
            parse_single_value("not_a_number")


# ===========================================================================
# Tests: validate_schema
# ===========================================================================

class TestValidateSchema:

    def _make_data(self, monthly_kwh, source="csv"):
        return {"monthly_kwh": monthly_kwh, "source": source}

    def test_valid_csv_data_passes(self, monthly_csv):
        raw = load_csv(monthly_csv)
        result = validate_schema(raw)
        assert result["valid"] is True
        assert result["annual_total_kwh"] > 0
        assert isinstance(result["warnings"], list)

    def test_valid_single_value_data_passes(self):
        raw = parse_single_value(4800)
        result = validate_schema(raw)
        assert result["valid"] is True
        assert pytest.approx(result["annual_total_kwh"], 0.1) == 4800.0

    def test_annual_total_correct(self, daily_csv):
        raw = load_csv(daily_csv)
        result = validate_schema(raw)
        # 33.5 + 17.5 + 29.0 = 80.0
        assert pytest.approx(result["annual_total_kwh"], 0.01) == 80.0

    def test_missing_monthly_kwh_raises(self):
        with pytest.raises(ValueError, match="monthly_kwh"):
            validate_schema({"source": "csv"})

    def test_missing_source_raises(self):
        with pytest.raises(ValueError, match="source"):
            validate_schema({"monthly_kwh": {"2024-01": 300}})

    def test_negative_kwh_raises(self):
        bad = self._make_data({"2024-01": -100})
        with pytest.raises(ValueError, match="Negative"):
            validate_schema(bad)

    def test_zero_month_adds_warning(self):
        data = self._make_data({"2024-01": 0, "2024-02": 300})
        result = validate_schema(data)
        assert any("zero" in w.lower() for w in result["warnings"])

    def test_high_monthly_value_adds_warning(self):
        data = self._make_data({"2024-01": 6000})
        result = validate_schema(data)
        assert any("high" in w.lower() for w in result["warnings"])

    def test_very_low_annual_adds_warning(self):
        data = self._make_data({"2024-01": 5})
        result = validate_schema(data)
        assert any("low" in w.lower() for w in result["warnings"])

    def test_empty_monthly_kwh_raises(self):
        with pytest.raises(ValueError, match="empty"):
            validate_schema({"monthly_kwh": {}, "source": "csv"})

    def test_non_numeric_value_raises(self):
        bad = self._make_data({"2024-01": "not_a_number"})
        with pytest.raises(ValueError, match="Non-numeric"):
            validate_schema(bad)

    def test_source_preserved_in_output(self):
        raw = parse_single_value(3000)
        result = validate_schema(raw)
        assert result["source"] == "single_value"
