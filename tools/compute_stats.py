"""
compute_stats.py -- Tool for Analysis Agent.

Computes descriptive statistics over the monthly_kwh breakdown
produced by the Ingestion Agent.
"""

import math


def compute_stats(consumption_data: dict) -> dict:
    """
    Computes descriptive statistics from a validated consumption_data dict.

    Args:
        consumption_data: The validated dict from validate_schema, containing:
            - monthly_kwh: dict[str, float]
            - annual_total_kwh: float
            - source: str

    Returns:
        A stats dict containing:
            - mean_monthly_kwh:   float  -- average kWh per month
            - std_monthly_kwh:    float  -- population std dev across months
            - min_monthly_kwh:    float  -- lowest monthly consumption
            - max_monthly_kwh:    float  -- highest monthly consumption
            - annual_total_kwh:   float  -- sum of all months
            - month_count:        int    -- number of months in the dataset
            - peak_threshold_kwh: float  -- mean + 1 std dev (used by detect_peaks)
            - source:             str    -- propagated from consumption_data

    Raises:
        ValueError: if consumption_data is missing required fields or has no months.
    """
    if not isinstance(consumption_data, dict):
        raise ValueError(
            f"consumption_data must be a dict, got {type(consumption_data).__name__}"
        )
    if "monthly_kwh" not in consumption_data:
        raise ValueError("consumption_data is missing required field: 'monthly_kwh'")

    monthly_kwh: dict = consumption_data["monthly_kwh"]

    if not monthly_kwh:
        raise ValueError("monthly_kwh is empty -- nothing to compute stats on.")

    values = [float(v) for v in monthly_kwh.values()]
    n = len(values)
    total = sum(values)
    mean = total / n

    # Population std dev (we have the full dataset, not a sample)
    variance = sum((v - mean) ** 2 for v in values) / n
    std_dev = math.sqrt(variance)

    peak_threshold = mean + std_dev

    return {
        "mean_monthly_kwh":   round(mean, 4),
        "std_monthly_kwh":    round(std_dev, 4),
        "min_monthly_kwh":    round(min(values), 4),
        "max_monthly_kwh":    round(max(values), 4),
        "annual_total_kwh":   round(total, 4),
        "month_count":        n,
        "peak_threshold_kwh": round(peak_threshold, 4),
        "source":             consumption_data.get("source", "unknown"),
    }
