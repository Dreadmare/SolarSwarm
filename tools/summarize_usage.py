"""
summarize_usage.py -- Tool for Analysis Agent.

Assembles the final usage_summary dict that the ROI Agent consumes.
All upstream results are merged into one clean, flat structure.
"""


def summarize_usage(
    consumption_data: dict,
    stats: dict,
    peaks: dict,
) -> dict:
    """
    Assembles the usage_summary dict for the ROI Agent.

    Merges validated consumption data, computed statistics, and peak detection
    results into a single flat structure. The ROI agent must be able to read
    annual_total_kwh directly from the top level without digging into nested keys.

    Args:
        consumption_data: Validated dict from validate_schema.
        stats: Stats dict from compute_stats.
        peaks: Peaks dict from detect_peaks.

    Returns:
        usage_summary dict containing:
            - annual_total_kwh:          float  -- required by ROI agent
            - mean_monthly_kwh:          float
            - std_monthly_kwh:           float
            - min_monthly_kwh:           float
            - max_monthly_kwh:           float
            - month_count:               int
            - peak_threshold_kwh:        float
            - peak_months:               list[dict]
            - peak_count:                int
            - is_estimated_distribution: bool
            - monthly_kwh:               dict[str, float]
            - source:                    str
            - warnings:                  list[str]   -- propagated from ingestion
            - peak_note:                 str

    Raises:
        ValueError: if annual_total_kwh cannot be resolved from either source.
    """
    # Resolve annual total — prefer consumption_data (set by validate_schema),
    # fall back to the stats computation.
    annual_total = consumption_data.get("annual_total_kwh") or stats.get("annual_total_kwh")
    if annual_total is None:
        raise ValueError(
            "Cannot resolve annual_total_kwh from consumption_data or stats. "
            "Ensure validate_schema and compute_stats ran successfully."
        )

    return {
        # --- Core figure the ROI agent needs most ---
        "annual_total_kwh":          round(float(annual_total), 4),

        # --- Monthly breakdown (passed through for ROI charting) ---
        "monthly_kwh":               consumption_data.get("monthly_kwh", {}),

        # --- Descriptive stats ---
        "mean_monthly_kwh":          stats.get("mean_monthly_kwh"),
        "std_monthly_kwh":           stats.get("std_monthly_kwh"),
        "min_monthly_kwh":           stats.get("min_monthly_kwh"),
        "max_monthly_kwh":           stats.get("max_monthly_kwh"),
        "month_count":               stats.get("month_count"),
        "peak_threshold_kwh":        stats.get("peak_threshold_kwh"),

        # --- Peak detection results ---
        "peak_months":               peaks.get("peak_months", []),
        "peak_count":                peaks.get("peak_count", 0),
        "is_estimated_distribution": peaks.get("is_estimated_distribution", False),
        "peak_note":                 peaks.get("note", ""),

        # --- Provenance ---
        "source":                    consumption_data.get("source", "unknown"),
        "warnings":                  consumption_data.get("warnings", []),
    }
