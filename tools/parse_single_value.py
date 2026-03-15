def parse_single_value(annual_kwh: float) -> dict:
    """
    Wraps a single annual kWh figure into the standard consumption schema
    by distributing the value evenly across 12 months.

    Args:
        annual_kwh: Total annual electricity consumption in kWh.

    Returns:
        A dict with:
          - monthly_kwh: dict mapping "annual-avg" -> float (evenly split)
          - source: "single_value"
          - annual_kwh: the original value passed in

    Raises:
        ValueError: if annual_kwh is not a positive number.
    """
    try:
        annual_kwh = float(annual_kwh)
    except (TypeError, ValueError):
        raise ValueError(f"annual_kwh must be a numeric value, got: {annual_kwh!r}")

    if annual_kwh <= 0:
        raise ValueError(f"annual_kwh must be a positive number, got: {annual_kwh}")

    monthly_value = round(annual_kwh / 12, 4)

    # Use placeholder month keys so downstream agents can still iterate
    months = [
        "01", "02", "03", "04", "05", "06",
        "07", "08", "09", "10", "11", "12",
    ]
    monthly_kwh = {f"avg-{m}": monthly_value for m in months}

    return {
        "monthly_kwh": monthly_kwh,
        "source": "single_value",
        "annual_kwh": annual_kwh,
    }
