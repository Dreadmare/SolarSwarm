import pandas as pd
from pathlib import Path


def load_csv(file_path: str) -> dict:
    """
    Parses a CSV file containing electricity consumption data with timestamps.
    Handles both daily and monthly granularity and aggregates to monthly kWh totals.

    Args:
        file_path: Path to the CSV file.

    Returns:
        A dict with:
          - monthly_kwh: dict mapping "YYYY-MM" -> float (kWh)
          - source: "csv"
          - file_path: the original path
          - row_count: number of raw rows parsed

    Raises:
        ValueError: if the file is missing required columns or cannot be parsed.
        FileNotFoundError: if the file path does not exist.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {file_path}")

    try:
        df = pd.read_csv(path)
    except Exception as e:
        raise ValueError(f"Could not read CSV file: {e}")

    # Normalise column names: lowercase + strip whitespace
    df.columns = [c.strip().lower() for c in df.columns]

    # Find the date column (accept: date, datetime, timestamp, time)
    date_col = None
    for candidate in ["date", "datetime", "timestamp", "time"]:
        if candidate in df.columns:
            date_col = candidate
            break
    if date_col is None:
        raise ValueError(
            f"CSV must have a date column named one of: date, datetime, timestamp, time. "
            f"Found columns: {list(df.columns)}"
        )

    # Find the kWh column (accept: kwh, kwh_consumed, consumption, energy, usage)
    kwh_col = None
    for candidate in ["kwh", "kwh_consumed", "consumption", "energy", "usage"]:
        if candidate in df.columns:
            kwh_col = candidate
            break
    if kwh_col is None:
        raise ValueError(
            f"CSV must have a kWh column named one of: kwh, kwh_consumed, consumption, energy, usage. "
            f"Found columns: {list(df.columns)}"
        )

    df[date_col] = pd.to_datetime(df[date_col], format="mixed")
    df[kwh_col] = pd.to_numeric(df[kwh_col], errors="coerce")

    if df[kwh_col].isna().all():
        raise ValueError("kWh column contains no valid numeric values.")

    # Drop rows where kWh is NaN after coercion (bad rows)
    df = df.dropna(subset=[kwh_col])

    # Aggregate to monthly totals
    df["month"] = df[date_col].dt.to_period("M").astype(str)  # "YYYY-MM"
    monthly = df.groupby("month")[kwh_col].sum().round(4)

    return {
        "monthly_kwh": monthly.to_dict(),
        "source": "csv",
        "file_path": str(file_path),
        "row_count": len(df),
    }