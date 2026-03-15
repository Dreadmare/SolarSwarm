"""
estimate_solar_output.py -- Tool for ROI Agent.

Loads config.yaml and estimates the annual kWh a solar panel system
will produce in its first year, using the standard formula:

    annual_output = system_kw × peak_sun_hours × 365

Config values used:
    panel_system_size_kw    -- rated capacity of the solar system
    peak_sun_hours_per_day  -- location-specific daily sun hours
    degradation_rate        -- annual efficiency loss (used in compute_roi)
    installation_cost       -- passed through for compute_roi
    electricity_tariff      -- passed through for compute_roi
    projection_years        -- passed through for compute_roi
"""

import os
import yaml


# Default config path: <project_root>/app/config.yaml
# Resolved relative to this file's location so it works regardless of cwd.
_DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(__file__), "..", "app", "config.yaml"
)


def _load_config(config_path: str) -> dict:
    """Loads and validates config.yaml. Raises clearly on missing fields."""
    path = os.path.abspath(config_path)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"config.yaml not found at: {path}\n"
            "Copy app/config.yaml and fill in your values before running."
        )
    with open(path, "r") as f:
        cfg = yaml.safe_load(f)

    required = [
        "installation_cost",
        "electricity_tariff",
        "panel_system_size_kw",
        "peak_sun_hours_per_day",
        "degradation_rate",
    ]
    missing = [k for k in required if k not in cfg]
    if missing:
        raise ValueError(
            f"config.yaml is missing required fields: {missing}"
        )
    return cfg


def estimate_solar_output(
    usage_summary: dict,
    config_path: str = _DEFAULT_CONFIG_PATH,
) -> dict:
    """
    Estimates the first-year annual kWh output of a solar panel system
    and loads all config values needed by compute_roi.

    Formula:
        year_1_output = panel_system_size_kw
                        × peak_sun_hours_per_day
                        × 365

    Args:
        usage_summary: The usage_summary dict from analysis_agent's
                       summarize_usage tool. Must contain annual_total_kwh.
        config_path:   Path to config.yaml. Defaults to app/config.yaml
                       relative to the project root.

    Returns:
        A dict containing:
            - annual_solar_output_kwh: float  -- year-1 panel output
            - covers_consumption:      bool   -- True if output >= demand
            - coverage_pct:            float  -- output / demand × 100
            - system_size_kw:          float  -- from config
            - peak_sun_hours_per_day:  float  -- from config
            - installation_cost:       float  -- from config (for compute_roi)
            - electricity_tariff:      float  -- from config (for compute_roi)
            - degradation_rate:        float  -- from config (for compute_roi)
            - projection_years:        int    -- from config (for compute_roi)
            - report_output_path:      str    -- from config (for generate_report)

    Raises:
        FileNotFoundError: if config.yaml does not exist.
        ValueError: if config.yaml is missing required fields or values are invalid.
    """
    cfg = _load_config(config_path)

    system_kw    = float(cfg["panel_system_size_kw"])
    sun_hours    = float(cfg["peak_sun_hours_per_day"])
    degradation  = float(cfg["degradation_rate"])
    install_cost = float(cfg["installation_cost"])
    tariff       = float(cfg["electricity_tariff"])
    proj_years   = int(cfg.get("projection_years", 20))
    report_path  = str(cfg.get("report_output_path", "report.json"))

    if system_kw <= 0:
        raise ValueError(f"panel_system_size_kw must be > 0, got {system_kw}")
    if sun_hours <= 0:
        raise ValueError(f"peak_sun_hours_per_day must be > 0, got {sun_hours}")
    if not (0 <= degradation < 1):
        raise ValueError(f"degradation_rate must be in [0, 1), got {degradation}")
    if tariff <= 0:
        raise ValueError(f"electricity_tariff must be > 0, got {tariff}")
    if install_cost <= 0:
        raise ValueError(f"installation_cost must be > 0, got {install_cost}")

    annual_output = system_kw * sun_hours * 365
    annual_demand = float(usage_summary.get("annual_total_kwh", 0))

    coverage_pct = (annual_output / annual_demand * 100) if annual_demand > 0 else 0.0

    return {
        "annual_solar_output_kwh": round(annual_output, 2),
        "covers_consumption":      annual_output >= annual_demand,
        "coverage_pct":            round(coverage_pct, 2),
        "system_size_kw":          system_kw,
        "peak_sun_hours_per_day":  sun_hours,
        "installation_cost":       install_cost,
        "electricity_tariff":      tariff,
        "degradation_rate":        degradation,
        "projection_years":        proj_years,
        "report_output_path":      report_path,
    }
