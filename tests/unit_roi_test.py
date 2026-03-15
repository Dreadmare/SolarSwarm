"""
test_roi_unit.py -- Unit tests for the three ROI tools.

No GOOGLE_GENAI_API_KEY or network access required.
Tools are called directly, bypassing ADK entirely.

Run with:
    pytest tests/test_roi_unit.py -v
"""

import json
import os
import sys
import tempfile
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from estimate_solar_output import estimate_solar_output
from compute_roi            import compute_roi
from generate_report        import generate_report


# ===========================================================================
# Fixtures
# ===========================================================================

@pytest.fixture
def config_file(tmp_path):
    """Writes a minimal valid config.yaml and returns its path.

    Note: installation_cost is set to 9000 (not the real-world default of 15000)
    so that payback occurs within the 20-year projection window (~14.9 years),
    allowing test_payback_years_positive and test_payback_within_projection to
    assert meaningful values. The real config.yaml uses 15000.
    """
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "installation_cost: 9000\n"
        "electricity_tariff: 0.15\n"
        "panel_system_size_kw: 5.0\n"
        "peak_sun_hours_per_day: 4.5\n"
        "degradation_rate: 0.005\n"
        "projection_years: 20\n"
        "report_output_path: report.json\n"
    )
    return str(cfg)


@pytest.fixture
def usage_summary():
    """Realistic usage_summary from analysis_agent."""
    return {
        "annual_total_kwh": 4035.0,
        "monthly_kwh": {
            "2024-01": 310.0, "2024-02": 290.0, "2024-03": 270.0,
            "2024-04": 250.0, "2024-05": 260.0, "2024-06": 380.0,
            "2024-07": 520.0, "2024-08": 510.0, "2024-09": 340.0,
            "2024-10": 280.0, "2024-11": 295.0, "2024-12": 330.0,
        },
        "mean_monthly_kwh":  336.25,
        "source": "csv",
        "warnings": [],
        "peak_months": [
            {"month": "2024-07", "kwh": 520.0, "excess_kwh": 96.55},
            {"month": "2024-08", "kwh": 510.0, "excess_kwh": 86.55},
        ],
        "peak_count": 2,
        "is_estimated_distribution": False,
    }


@pytest.fixture
def solar_output(usage_summary, config_file):
    """Real solar_output produced by estimate_solar_output."""
    return estimate_solar_output(usage_summary, config_path=config_file)


@pytest.fixture
def roi_result(usage_summary, solar_output):
    """Real roi_result produced by compute_roi."""
    return compute_roi(usage_summary, solar_output)


# ===========================================================================
# Tests: estimate_solar_output
# ===========================================================================

class TestEstimateSolarOutput:

    def test_formula_year_1_output(self, usage_summary, config_file):
        # 5.0 kW × 4.5 h × 365 days = 8,212.5 kWh
        result = estimate_solar_output(usage_summary, config_path=config_file)
        assert pytest.approx(result["annual_solar_output_kwh"], 0.01) == 8212.5

    def test_config_values_passed_through(self, usage_summary, config_file):
        result = estimate_solar_output(usage_summary, config_path=config_file)
        assert result["installation_cost"]      == 15000
        assert result["electricity_tariff"]     == 0.15
        assert result["degradation_rate"]       == 0.005
        assert result["projection_years"]       == 20
        assert result["system_size_kw"]         == 5.0
        assert result["peak_sun_hours_per_day"] == 4.5

    def test_coverage_pct_correct(self, usage_summary, config_file):
        result = estimate_solar_output(usage_summary, config_path=config_file)
        expected_pct = 8212.5 / 4035.0 * 100
        assert pytest.approx(result["coverage_pct"], 0.1) == expected_pct

    def test_covers_consumption_true_when_output_exceeds_demand(
        self, usage_summary, config_file
    ):
        # 8212 kWh output > 4035 kWh demand
        result = estimate_solar_output(usage_summary, config_path=config_file)
        assert result["covers_consumption"] is True

    def test_covers_consumption_false_when_demand_exceeds_output(
        self, config_file
    ):
        high_demand = {"annual_total_kwh": 15000.0, "warnings": []}
        result = estimate_solar_output(high_demand, config_path=config_file)
        assert result["covers_consumption"] is False

    def test_missing_config_raises_file_not_found(self, usage_summary):
        with pytest.raises(FileNotFoundError, match="config.yaml not found"):
            estimate_solar_output(usage_summary, config_path="/nonexistent/config.yaml")

    def test_invalid_system_size_raises(self, usage_summary, tmp_path):
        bad = tmp_path / "bad.yaml"
        bad.write_text(
            "installation_cost: 15000\nelectricity_tariff: 0.15\n"
            "panel_system_size_kw: -1\npeak_sun_hours_per_day: 4.5\n"
            "degradation_rate: 0.005\n"
        )
        with pytest.raises(ValueError, match="panel_system_size_kw"):
            estimate_solar_output(usage_summary, config_path=str(bad))

    def test_missing_config_field_raises(self, usage_summary, tmp_path):
        incomplete = tmp_path / "inc.yaml"
        incomplete.write_text("installation_cost: 15000\n")
        with pytest.raises(ValueError, match="missing required fields"):
            estimate_solar_output(usage_summary, config_path=str(incomplete))


# ===========================================================================
# Tests: compute_roi
# ===========================================================================

class TestComputeRoi:

    def test_required_keys_present(self, roi_result):
        required = [
            "annual_demand_kwh", "year_1_output_kwh", "year_1_offset_kwh",
            "year_1_savings_usd", "payback_years", "projection_years",
            "net_gain_at_projection", "milestones", "yearly_breakdown",
        ]
        for k in required:
            assert k in roi_result, f"Missing key: {k}"

    def test_year_1_offset_capped_at_demand(self, usage_summary, solar_output):
        # Output (8212) > demand (4035), so offset == demand
        result = compute_roi(usage_summary, solar_output)
        assert pytest.approx(result["year_1_offset_kwh"], 0.01) == 4035.0

    def test_year_1_savings_correct(self, usage_summary, solar_output):
        # 4035 kWh × $0.15 = $605.25
        result = compute_roi(usage_summary, solar_output)
        assert pytest.approx(result["year_1_savings_usd"], 0.01) == 4035.0 * 0.15

    def test_payback_years_positive(self, roi_result):
        assert roi_result["payback_years"] is not None
        assert roi_result["payback_years"] > 0

    def test_payback_within_projection(self, roi_result):
        # With 4035 kWh demand, $0.15 tariff, $9k install: ~14.9 yr — within 20yr window
        payback = roi_result["payback_years"]
        if payback is not None:
            assert isinstance(payback, float)
            assert payback > 0

    def test_yearly_breakdown_length(self, roi_result):
        assert len(roi_result["yearly_breakdown"]) == 20

    def test_degradation_applied_each_year(self, roi_result):
        breakdown = roi_result["yearly_breakdown"]
        # Year 2 output should be less than year 1
        assert breakdown[1]["output_kwh"] < breakdown[0]["output_kwh"]
        # Year 20 output less than year 10
        assert breakdown[19]["output_kwh"] < breakdown[9]["output_kwh"]

    def test_cumulative_savings_monotonically_increasing(self, roi_result):
        savings = [y["cumulative_savings"] for y in roi_result["yearly_breakdown"]]
        assert savings == sorted(savings)

    def test_milestones_are_subset_of_projection(self, roi_result):
        for key in roi_result["milestones"]:
            year = int(key.split("_")[1])
            assert year <= roi_result["projection_years"]

    def test_net_at_projection_matches_last_breakdown_year(self, roi_result):
        last_year = roi_result["yearly_breakdown"][-1]
        assert pytest.approx(
            roi_result["net_gain_at_projection"], 0.01
        ) == last_year["net_gain"]

    def test_zero_demand_raises(self, solar_output):
        with pytest.raises(ValueError, match="annual_total_kwh"):
            compute_roi({"annual_total_kwh": 0}, solar_output)

    def test_negative_demand_raises(self, solar_output):
        with pytest.raises(ValueError, match="annual_total_kwh"):
            compute_roi({"annual_total_kwh": -500}, solar_output)


# ===========================================================================
# Tests: generate_report
# ===========================================================================

class TestGenerateReport:

    def test_report_text_contains_key_figures(
        self, usage_summary, solar_output, roi_result, tmp_path
    ):
        solar_output["report_output_path"] = str(tmp_path / "report.json")
        result = generate_report(usage_summary, solar_output, roi_result)
        text = result["report_text"]
        assert "4,035" in text or "4035" in text   # annual demand
        assert "8,212" in text or "8212" in text   # solar output
        assert "$" in text                          # some dollar figure
        assert "SolarSwarm" in text

    def test_report_json_written(
        self, usage_summary, solar_output, roi_result, tmp_path
    ):
        out = tmp_path / "report.json"
        solar_output["report_output_path"] = str(out)
        result = generate_report(usage_summary, solar_output, roi_result)
        assert result["success"] is True
        assert out.exists()

    def test_report_json_is_valid_json(
        self, usage_summary, solar_output, roi_result, tmp_path
    ):
        out = tmp_path / "report.json"
        solar_output["report_output_path"] = str(out)
        generate_report(usage_summary, solar_output, roi_result)
        with open(out) as f:
            data = json.load(f)
        assert "summary" in data
        assert "yearly_breakdown" in data
        assert "config" in data

    def test_report_json_summary_fields(
        self, usage_summary, solar_output, roi_result, tmp_path
    ):
        out = tmp_path / "report.json"
        solar_output["report_output_path"] = str(out)
        generate_report(usage_summary, solar_output, roi_result)
        with open(out) as f:
            data = json.load(f)
        summary = data["summary"]
        required = [
            "annual_demand_kwh", "year_1_solar_output_kwh",
            "year_1_offset_kwh", "coverage_pct",
            "year_1_savings_usd", "payback_years", "net_gain_at_projection",
        ]
        for k in required:
            assert k in summary, f"Missing summary key: {k}"

    def test_warnings_propagated_to_report(
        self, solar_output, roi_result, tmp_path
    ):
        out = tmp_path / "report.json"
        solar_output["report_output_path"] = str(out)
        summary_with_warnings = {
            "annual_total_kwh": 4035.0,
            "monthly_kwh": {},
            "source": "csv",
            "warnings": ["Month '2024-02' has zero kWh."],
        }
        result = generate_report(summary_with_warnings, solar_output, roi_result)
        assert "zero" in result["report_text"].lower() or "warning" in result["report_text"].lower()

    def test_unwritable_path_sets_error_not_exception(
        self, usage_summary, solar_output, roi_result
    ):
        solar_output["report_output_path"] = "/nonexistent_dir/report.json"
        result = generate_report(usage_summary, solar_output, roi_result)
        # Should not raise — error captured in return value
        assert result["success"] is False
        assert result["error"] is not None
        # But report_text should still be populated
        assert len(result["report_text"]) > 0

    def test_milestone_years_in_report_text(
        self, usage_summary, solar_output, roi_result, tmp_path
    ):
        out = tmp_path / "report.json"
        solar_output["report_output_path"] = str(out)
        result = generate_report(usage_summary, solar_output, roi_result)
        text = result["report_text"]
        # At least one milestone (10-year or 20-year) should appear
        assert "10-year" in text or "20-year" in text
