"""
detect_peaks.py -- Tool for Analysis Agent.

Identifies peak electricity consumption months defined as any month
whose kWh exceeds mean + 1 standard deviation.
"""


def detect_peaks(consumption_data: dict, stats: dict) -> dict:
    """
    Identifies peak usage months: any month where kWh > mean + 1 std dev.

    Handles the flat-distribution edge case gracefully: when all months have
    identical values (e.g. input came from parse_single_value), std dev is 0
    and no month exceeds the threshold. In that case, peaks are flagged as
    unavailable and a note explains why.

    Args:
        consumption_data: Validated dict from validate_schema with monthly_kwh.
        stats: Stats dict from compute_stats with mean, std dev, and threshold.

    Returns:
        A dict containing:
            - peak_months: list[dict] -- each with keys:
                  "month"  (str)   -- the month key e.g. "2024-07"
                  "kwh"    (float) -- consumption that month
                  "excess_kwh" (float) -- how much above the threshold
            - peak_threshold_kwh: float -- the threshold used
            - peak_count:         int   -- number of peak months found
            - is_estimated_distribution: bool -- True when all months are equal
            - note:               str   -- human-readable explanation

    Raises:
        ValueError: if required fields are missing.
    """
    if "monthly_kwh" not in consumption_data:
        raise ValueError("consumption_data missing 'monthly_kwh'")
    if "peak_threshold_kwh" not in stats:
        raise ValueError("stats missing 'peak_threshold_kwh'")

    monthly_kwh: dict = consumption_data["monthly_kwh"]
    threshold: float = float(stats["peak_threshold_kwh"])
    std_dev: float = float(stats.get("std_monthly_kwh", 0.0))

    # Flat distribution: single-value input gives std dev ~0 — no peaks exist
    is_estimated = std_dev < 1e-6

    if is_estimated:
        return {
            "peak_months":                [],
            "peak_threshold_kwh":         threshold,
            "peak_count":                 0,
            "is_estimated_distribution":  True,
            "note": (
                "Input was a single annual kWh value distributed evenly across "
                "12 months. All months are identical so no statistical peaks exist. "
                "Provide a timestamped CSV for real peak detection."
            ),
        }

    peaks = []
    for month, kwh in monthly_kwh.items():
        kwh_f = float(kwh)
        if kwh_f > threshold:
            peaks.append({
                "month":      month,
                "kwh":        round(kwh_f, 4),
                "excess_kwh": round(kwh_f - threshold, 4),
            })

    # Sort descending by kWh so the highest peak is first
    peaks.sort(key=lambda x: x["kwh"], reverse=True)

    note = (
        f"Peak months are those exceeding {round(threshold, 2)} kWh "
        f"(mean + 1 std dev). {len(peaks)} month(s) qualify."
    )

    return {
        "peak_months":                peaks,
        "peak_threshold_kwh":         round(threshold, 4),
        "peak_count":                 len(peaks),
        "is_estimated_distribution":  False,
        "note":                       note,
    }
