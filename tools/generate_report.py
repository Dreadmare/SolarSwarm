"""
generate_report.py -- Tool for ROI Agent.

Formats the ROI results into a human-readable console report and
writes a machine-readable report.json for downstream use.

Output contract (from README):
    === SolarSwarm ROI Report ===
    Annual consumption:       X,XXX kWh
    Estimated solar output:   X,XXX kWh/year
    Annual energy saved:      X,XXX kWh  (XX% offset)
    Annual cost saved:        $XXX.XX
    Payback period:           XX.X years
    10-year net gain:         ±$X,XXX
    20-year net gain:         ±$X,XXX
"""

import json
import os


def generate_report(
    usage_summary: dict,
    solar_output: dict,
    roi_result: dict,
) -> dict:
    """
    Formats and saves the final SolarSwarm ROI report.

    Prints a human-readable summary to stdout and writes a full
    machine-readable report to the path specified in solar_output
    (from config.yaml, default: report.json in the project root).

    Args:
        usage_summary: Dict from analysis_agent's summarize_usage.
        solar_output:  Dict from estimate_solar_output.
        roi_result:    Dict from compute_roi.

    Returns:
        A dict containing:
            - report_text:   str  -- the formatted console report
            - report_path:   str  -- absolute path to the written report.json
            - success:       bool -- True if file was written successfully
            - error:         str  -- set only if file write failed

    Note:
        This function never raises — file write failures are captured
        and returned in the 'error' field so the agent can still
        surface the report text to the user.
    """
    # ----------------------------------------------------------------
    # Pull values
    # ----------------------------------------------------------------
    annual_demand   = roi_result.get("annual_demand_kwh", 0)
    year_1_output   = roi_result.get("year_1_output_kwh", 0)
    year_1_offset   = roi_result.get("year_1_offset_kwh", 0)
    year_1_savings  = roi_result.get("year_1_savings_usd", 0)
    payback         = roi_result.get("payback_years")
    coverage_pct    = solar_output.get("coverage_pct", 0)
    milestones      = roi_result.get("milestones", {})
    proj_years      = roi_result.get("projection_years", 20)
    install_cost    = solar_output.get("installation_cost", 0)
    tariff          = solar_output.get("electricity_tariff", 0)
    system_kw       = solar_output.get("system_size_kw", 0)
    sun_hours       = solar_output.get("peak_sun_hours_per_day", 0)
    degradation     = solar_output.get("degradation_rate", 0)
    warnings        = usage_summary.get("warnings", [])
    source          = usage_summary.get("source", "unknown")
    net_at_proj     = roi_result.get("net_gain_at_projection", 0)

    # ----------------------------------------------------------------
    # Format helpers
    # ----------------------------------------------------------------
    def fmt_kwh(v):
        return f"{v:,.1f} kWh"

    def fmt_usd(v):
        sign = "+" if v >= 0 else "-"
        return f"{sign}${abs(v):,.2f}"

    def fmt_usd_plain(v):
        return f"${v:,.2f}"

    payback_str = (
        f"{payback:.1f} years"
        if payback is not None
        else f">{proj_years} years (does not break even within projection)"
    )

    # ----------------------------------------------------------------
    # Console report
    # ----------------------------------------------------------------
    lines = [
        "=" * 52,
        "  SolarSwarm ROI Report",
        "=" * 52,
        f"  Data source          : {source}",
        f"  System size          : {system_kw} kW",
        f"  Peak sun hours/day   : {sun_hours} h",
        f"  Electricity tariff   : {fmt_usd_plain(tariff)}/kWh",
        f"  Installation cost    : {fmt_usd_plain(install_cost)}",
        f"  Panel degradation    : {degradation * 100:.2f}% / year",
        "-" * 52,
        f"  Annual consumption   : {fmt_kwh(annual_demand)}",
        f"  Solar output (yr 1)  : {fmt_kwh(year_1_output)}",
        f"  Energy offset (yr 1) : {fmt_kwh(year_1_offset)}  ({coverage_pct:.1f}% covered)",
        f"  Annual cost saved    : {fmt_usd_plain(year_1_savings)}",
        "-" * 52,
        f"  Payback period       : {payback_str}",
    ]

    # Add milestone net gains
    for label, year_key in [("5-year", "year_5"), ("10-year", "year_10"),
                             ("15-year", "year_15"), ("20-year", "year_20")]:
        if year_key in milestones:
            lines.append(
                f"  {label} net gain      : {fmt_usd(milestones[year_key])}"
            )

    if f"year_{proj_years}" not in milestones:
        lines.append(
            f"  {proj_years}-year net gain     : {fmt_usd(net_at_proj)}"
        )

    if warnings:
        lines.append("-" * 52)
        lines.append("  Warnings from ingestion:")
        for w in warnings:
            lines.append(f"    ! {w}")

    lines.append("=" * 52)
    report_text = "\n".join(lines)

    # Print to console so it appears when running main.py
    print(report_text)

    # ----------------------------------------------------------------
    # Write report.json
    # ----------------------------------------------------------------
    report_output_path = solar_output.get("report_output_path", "report.json")

    # Resolve relative paths from the project root (two levels up from tools/)
    if not os.path.isabs(report_output_path):
        project_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..")
        )
        report_output_path = os.path.join(project_root, report_output_path)

    full_report = {
        "summary": {
            "annual_demand_kwh":      annual_demand,
            "year_1_solar_output_kwh": year_1_output,
            "year_1_offset_kwh":      year_1_offset,
            "coverage_pct":           coverage_pct,
            "year_1_savings_usd":     year_1_savings,
            "payback_years":          payback,
            "net_gain_at_projection": net_at_proj,
        },
        "config": {
            "installation_cost":      install_cost,
            "electricity_tariff":     tariff,
            "system_size_kw":         system_kw,
            "peak_sun_hours_per_day": sun_hours,
            "degradation_rate":       degradation,
            "projection_years":       proj_years,
        },
        "milestones":        milestones,
        "yearly_breakdown":  roi_result.get("yearly_breakdown", []),
        "source":            source,
        "warnings":          warnings,
    }

    write_error = None
    try:
        with open(report_output_path, "w") as f:
            json.dump(full_report, f, indent=2)
    except OSError as e:
        write_error = str(e)

    return {
        "report_text": report_text,
        "report_path": report_output_path,
        "success":     write_error is None,
        "error":       write_error,
    }
