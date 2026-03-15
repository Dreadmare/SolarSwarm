"""
test_analysis_unit.py -- Unit tests for the three analysis tools.

No GOOGLE_GENAI_API_KEY or network access required.
Tools are called directly, bypassing ADK entirely.

Run with:
    pytest tests/test_analysis_unit.py -v
"""

import math
import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from compute_stats   import compute_stats
from detect_peaks    import detect_peaks
from summarize_usage import summarize_usage


# ===========================================================================
# Shared fixtures
# ===========================================================================

@pytest.fixture
def realistic_consumption():
    """12-month dataset with clear seasonal variation (summer peaks)."""
    return {
        "monthly_kwh": {
            "2024-01": 310.0,
            "2024-02": 290.0,
            "2024-03": 270.0,
            "2024-04": 250.0,
            "2024-05": 260.0,
            "2024-06": 380.0,
            "2024-07": 520.0,   # peak
            "2024-08": 510.0,   # peak
            "2024-09": 340.0,
            "2024-10": 280.0,
            "2024-11": 295.0,
            "2024-12": 330.0,
        },
        "annual_total_kwh": 4035.0,
        "source": "csv",
        "warnings": [],
    }


@pytest.fixture
def flat_consumption():
    """Single-value input: all 12 months identical (std dev == 0)."""
    monthly = {f"avg-{str(m).zfill(2)}": 400.0 for m in range(1, 13)}
    return {
        "monthly_kwh": monthly,
        "annual_total_kwh": 4800.0,
        "source": "single_value",
        "warnings": [],
    }


@pytest.fixture
def realistic_stats(realistic_consumption):
    return compute_stats(realistic_consumption)


@pytest.fixture
def flat_stats(flat_consumption):
    return compute_stats(flat_consumption)


# ===========================================================================
# Tests: compute_stats
# ===========================================================================

class TestComputeStats:

    def test_annual_total_correct(self, realistic_consumption):
        stats = compute_stats(realistic_consumption)
        assert pytest.approx(stats["annual_total_kwh"], 0.01) == 4035.0

    def test_mean_correct(self, realistic_consumption):
        stats = compute_stats(realistic_consumption)
        assert pytest.approx(stats["mean_monthly_kwh"], 0.01) == 4035.0 / 12

    def test_min_max_correct(self, realistic_consumption):
        stats = compute_stats(realistic_consumption)
        assert stats["min_monthly_kwh"] == 250.0
        assert stats["max_monthly_kwh"] == 520.0

    def test_std_dev_positive_for_varied_data(self, realistic_consumption):
        stats = compute_stats(realistic_consumption)
        assert stats["std_monthly_kwh"] > 0

    def test_std_dev_near_zero_for_flat_data(self, flat_consumption):
        stats = compute_stats(flat_consumption)
        assert stats["std_monthly_kwh"] < 1e-6

    def test_peak_threshold_is_mean_plus_std(self, realistic_consumption):
        stats = compute_stats(realistic_consumption)
        expected = stats["mean_monthly_kwh"] + stats["std_monthly_kwh"]
        assert pytest.approx(stats["peak_threshold_kwh"], 0.001) == expected

    def test_month_count(self, realistic_consumption):
        stats = compute_stats(realistic_consumption)
        assert stats["month_count"] == 12

    def test_source_propagated(self, realistic_consumption):
        stats = compute_stats(realistic_consumption)
        assert stats["source"] == "csv"

    def test_missing_monthly_kwh_raises(self):
        with pytest.raises(ValueError, match="monthly_kwh"):
            compute_stats({"source": "csv"})

    def test_empty_monthly_kwh_raises(self):
        with pytest.raises(ValueError, match="empty"):
            compute_stats({"monthly_kwh": {}, "source": "csv"})

    def test_non_dict_input_raises(self):
        with pytest.raises(ValueError):
            compute_stats("not_a_dict")


# ===========================================================================
# Tests: detect_peaks
# ===========================================================================

class TestDetectPeaks:

    def test_peaks_identified_for_seasonal_data(
        self, realistic_consumption, realistic_stats
    ):
        result = detect_peaks(realistic_consumption, realistic_stats)
        peak_months = [p["month"] for p in result["peak_months"]]
        # July and August are clear outliers in the fixture
        assert "2024-07" in peak_months
        assert "2024-08" in peak_months

    def test_peaks_sorted_descending(self, realistic_consumption, realistic_stats):
        result = detect_peaks(realistic_consumption, realistic_stats)
        kwhs = [p["kwh"] for p in result["peak_months"]]
        assert kwhs == sorted(kwhs, reverse=True)

    def test_excess_kwh_correct(self, realistic_consumption, realistic_stats):
        result = detect_peaks(realistic_consumption, realistic_stats)
        threshold = realistic_stats["peak_threshold_kwh"]
        for peak in result["peak_months"]:
            assert pytest.approx(peak["excess_kwh"], 0.01) == peak["kwh"] - threshold

    def test_all_peaks_above_threshold(self, realistic_consumption, realistic_stats):
        result = detect_peaks(realistic_consumption, realistic_stats)
        threshold = realistic_stats["peak_threshold_kwh"]
        for peak in result["peak_months"]:
            assert peak["kwh"] > threshold

    def test_flat_data_returns_no_peaks(self, flat_consumption, flat_stats):
        result = detect_peaks(flat_consumption, flat_stats)
        assert result["peak_count"] == 0
        assert result["is_estimated_distribution"] is True
        assert result["peak_months"] == []

    def test_flat_data_note_explains_why(self, flat_consumption, flat_stats):
        result = detect_peaks(flat_consumption, flat_stats)
        assert "single annual" in result["note"].lower() or "identical" in result["note"].lower()

    def test_peak_count_matches_list_length(self, realistic_consumption, realistic_stats):
        result = detect_peaks(realistic_consumption, realistic_stats)
        assert result["peak_count"] == len(result["peak_months"])

    def test_missing_monthly_kwh_raises(self, realistic_stats):
        with pytest.raises(ValueError, match="monthly_kwh"):
            detect_peaks({"source": "csv"}, realistic_stats)

    def test_missing_threshold_raises(self, realistic_consumption):
        with pytest.raises(ValueError, match="peak_threshold_kwh"):
            detect_peaks(realistic_consumption, {"mean_monthly_kwh": 300})


# ===========================================================================
# Tests: summarize_usage
# ===========================================================================

class TestSummarizeUsage:

    def test_annual_total_at_top_level(
        self, realistic_consumption, realistic_stats
    ):
        peaks = detect_peaks(realistic_consumption, realistic_stats)
        result = summarize_usage(realistic_consumption, realistic_stats, peaks)
        # Must be top-level -- ROI agent reads it directly
        assert "annual_total_kwh" in result
        assert pytest.approx(result["annual_total_kwh"], 0.01) == 4035.0

    def test_all_required_roi_keys_present(
        self, realistic_consumption, realistic_stats
    ):
        peaks = detect_peaks(realistic_consumption, realistic_stats)
        result = summarize_usage(realistic_consumption, realistic_stats, peaks)
        required = [
            "annual_total_kwh", "monthly_kwh",
            "mean_monthly_kwh", "std_monthly_kwh",
            "min_monthly_kwh",  "max_monthly_kwh",
            "month_count",      "peak_threshold_kwh",
            "peak_months",      "peak_count",
            "is_estimated_distribution", "peak_note",
            "source",           "warnings",
        ]
        for key in required:
            assert key in result, f"Missing key: {key}"

    def test_monthly_kwh_passthrough(
        self, realistic_consumption, realistic_stats
    ):
        peaks = detect_peaks(realistic_consumption, realistic_stats)
        result = summarize_usage(realistic_consumption, realistic_stats, peaks)
        assert result["monthly_kwh"] == realistic_consumption["monthly_kwh"]

    def test_source_preserved(self, realistic_consumption, realistic_stats):
        peaks = detect_peaks(realistic_consumption, realistic_stats)
        result = summarize_usage(realistic_consumption, realistic_stats, peaks)
        assert result["source"] == "csv"

    def test_warnings_propagated(self, realistic_stats):
        data_with_warnings = {
            "monthly_kwh": {"2024-01": 300, "2024-02": 0},
            "annual_total_kwh": 300.0,
            "source": "csv",
            "warnings": ["Month '2024-02' has zero kWh -- may indicate missing data."],
        }
        stats = compute_stats(data_with_warnings)
        peaks = detect_peaks(data_with_warnings, stats)
        result = summarize_usage(data_with_warnings, stats, peaks)
        assert len(result["warnings"]) == 1

    def test_flat_distribution_flagged(self, flat_consumption, flat_stats):
        peaks = detect_peaks(flat_consumption, flat_stats)
        result = summarize_usage(flat_consumption, flat_stats, peaks)
        assert result["is_estimated_distribution"] is True
        assert result["peak_count"] == 0

    def test_missing_annual_total_raises(self, realistic_stats):
        bad_data = {
            "monthly_kwh": {"2024-01": 300},
            "source": "csv",
            "warnings": [],
            # no annual_total_kwh
        }
        stats = compute_stats(bad_data)
        peaks = detect_peaks(bad_data, stats)
        # annual_total_kwh missing from consumption_data but stats has it
        result = summarize_usage(bad_data, stats, peaks)
        # Should fall back to stats value
        assert result["annual_total_kwh"] == stats["annual_total_kwh"]
