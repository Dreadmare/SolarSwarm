"""
compute_roi.py -- Tool for ROI Agent.

Calculates the full ROI of a solar panel installation:
  - Annual energy offset (capped at actual household demand)
  - Annual cost savings
  - Payback period (first year cumulative net turns positive)
  - Net gain at each projected year, accounting for panel degradation

Degradation model:
    year N output = year_1_output × (1 - degradation_rate) ^ (N - 1)

This means a panel rated at 8,212 kWh in year 1 produces slightly
less each subsequent year, matching real-world manufacturer specs.
"""


def compute_roi(usage_summary: dict, solar_output: dict) -> dict:
    """
    Computes ROI metrics for a solar installation over the projection period.

    Args:
        usage_summary:  The usage_summary dict from analysis_agent.
                        Must contain: annual_total_kwh.
        solar_output:   The dict from estimate_solar_output.
                        Must contain: annual_solar_output_kwh, installation_cost,
                        electricity_tariff, degradation_rate, projection_years.

    Returns:
        A roi_result dict containing:
            - annual_demand_kwh:      float -- household annual consumption
            - year_1_output_kwh:      float -- panel output in first year
            - year_1_offset_kwh:      float -- min(output, demand)
            - year_1_savings_usd:     float -- offset × tariff
            - payback_years:          float | None -- years to break even (None if never)
            - projection_years:       int
            - yearly_breakdown:       list[dict] -- per-year detail
            - net_gain_at_projection: float -- net at final projection year
            - milestones:             dict  -- net gain at years 5, 10, 15, 20
                                              (only years <= projection_years included)

    Raises:
        ValueError: if required fields are missing or values are invalid.
    """
    # --- Extract and validate inputs ---
    annual_demand = float(usage_summary.get("annual_total_kwh", 0))
    if annual_demand <= 0:
        raise ValueError(
            "usage_summary.annual_total_kwh must be > 0. "
            "Check that analysis_agent ran successfully."
        )

    year_1_output  = float(solar_output.get("annual_solar_output_kwh", 0))
    install_cost   = float(solar_output.get("installation_cost", 0))
    tariff         = float(solar_output.get("electricity_tariff", 0))
    degradation    = float(solar_output.get("degradation_rate", 0))
    proj_years     = int(solar_output.get("projection_years", 20))

    if year_1_output <= 0:
        raise ValueError("annual_solar_output_kwh must be > 0.")
    if install_cost <= 0:
        raise ValueError("installation_cost must be > 0.")
    if tariff <= 0:
        raise ValueError("electricity_tariff must be > 0.")
    if proj_years <= 0:
        raise ValueError("projection_years must be a positive integer.")

    # --- Year-by-year calculation ---
    cumulative_savings = 0.0
    payback_years      = None
    yearly_breakdown   = []
    milestone_years    = {5, 10, 15, 20}
    milestones         = {}

    for year in range(1, proj_years + 1):
        # Panel output degrades each year: output_N = output_1 × (1-d)^(N-1)
        degradation_factor = (1 - degradation) ** (year - 1)
        output_kwh         = year_1_output * degradation_factor

        # Energy offset capped at actual demand — can't save more than you use
        offset_kwh  = min(output_kwh, annual_demand)
        savings_usd = offset_kwh * tariff

        cumulative_savings += savings_usd
        net_gain = cumulative_savings - install_cost

        if payback_years is None and net_gain >= 0:
            # Interpolate: how far through this year did break-even occur?
            prev_net      = net_gain - savings_usd
            fraction      = (-prev_net) / savings_usd if savings_usd > 0 else 1.0
            payback_years = round(year - 1 + fraction, 2)

        yearly_breakdown.append({
            "year":               year,
            "output_kwh":         round(output_kwh, 2),
            "offset_kwh":         round(offset_kwh, 2),
            "savings_usd":        round(savings_usd, 2),
            "cumulative_savings": round(cumulative_savings, 2),
            "net_gain":           round(net_gain, 2),
        })

        if year in milestone_years and year <= proj_years:
            milestones[f"year_{year}"] = round(net_gain, 2)

    year_1 = yearly_breakdown[0]

    return {
        "annual_demand_kwh":      round(annual_demand, 2),
        "year_1_output_kwh":      round(year_1_output, 2),
        "year_1_offset_kwh":      year_1["offset_kwh"],
        "year_1_savings_usd":     year_1["savings_usd"],
        "payback_years":          payback_years,
        "projection_years":       proj_years,
        "net_gain_at_projection": yearly_breakdown[-1]["net_gain"],
        "milestones":             milestones,
        "yearly_breakdown":       yearly_breakdown,
    }
