def validate_schema(data: dict) -> dict:
    """
    Validates and enriches a normalized consumption_data dict.
    Computes the annual total and flags anomalies.

    Args:
        data: The dict returned by load_csv or parse_single_value.

    Returns:
        A validated consumption_data dict with:
          - monthly_kwh: dict[str, float]   -- monthly kWh breakdown
          - annual_total_kwh: float          -- sum of all monthly values
          - source: str                      -- "csv" or "single_value"
          - valid: bool                      -- always True if no exception raised
          - warnings: list[str]              -- non-fatal anomalies detected

    Raises:
        ValueError: if the schema is missing required fields or data is unusable.
    """
    warnings = []

    if not isinstance(data, dict):
        raise ValueError(f"consumption_data must be a dict, got {type(data)}")

    if "monthly_kwh" not in data:
        raise ValueError("Missing required field: 'monthly_kwh'")

    if "source" not in data:
        raise ValueError("Missing required field: 'source'")

    monthly_kwh = data["monthly_kwh"]

    if not isinstance(monthly_kwh, dict):
        raise ValueError(f"'monthly_kwh' must be a dict, got {type(monthly_kwh)}")

    if len(monthly_kwh) == 0:
        raise ValueError("'monthly_kwh' is empty -- no data to analyse.")

    for month, value in monthly_kwh.items():
        try:
            v = float(value)
        except (TypeError, ValueError):
            raise ValueError(
                f"Non-numeric kWh value for month '{month}': {value!r}"
            )
        if v < 0:
            raise ValueError(
                f"Negative kWh value for month '{month}': {v}. "
                "Electricity consumption cannot be negative."
            )
        if v == 0:
            warnings.append(f"Month '{month}' has zero kWh -- may indicate missing data.")
        if v > 5000:
            warnings.append(
                f"Month '{month}' has unusually high consumption ({v} kWh). "
                "Verify this is correct."
            )

    annual_total = round(sum(float(v) for v in monthly_kwh.values()), 4)

    if annual_total < 100:
        warnings.append(
            f"Annual total is very low ({annual_total} kWh). "
            "Check that units are in kWh, not MWh."
        )
    if annual_total > 50000:
        warnings.append(
            f"Annual total is very high ({annual_total} kWh). "
            "This looks like commercial rather than household usage."
        )

    return {
        "monthly_kwh": {k: round(float(v), 4) for k, v in monthly_kwh.items()},
        "annual_total_kwh": annual_total,
        "source": data["source"],
        "valid": True,
        "warnings": warnings,
    }
