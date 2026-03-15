"""
roi_agent.py -- Agent 3 of the SolarSwarm pipeline.

Responsibilities:
  - Read usage_summary from session.state via {usage_summary?} in instruction.
  - Call estimate_solar_output, compute_roi, generate_report.
  - Write the final human-readable report to session.state['roi_report'] via output_key.
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from estimate_solar_output import estimate_solar_output as _estimate_solar_output
from compute_roi            import compute_roi            as _compute_roi
from generate_report        import generate_report        as _generate_report


# ---------------------------------------------------------------------------
# Tool wrappers — JSON string in, JSON string out
# ---------------------------------------------------------------------------

def estimate_solar_output(usage_summary_json: str) -> str:
    """
    Loads config.yaml and estimates the year-1 annual kWh output of the
    solar panel system using: system_kw x peak_sun_hours x 365.

    Args:
        usage_summary_json: JSON string of usage_summary from analysis_agent.

    Returns:
        JSON string with solar output estimate and all config values.
        Returns a JSON error string on failure.
    """
    try:
        summary = json.loads(usage_summary_json)
        if "error" in summary:
            return usage_summary_json
        result = _estimate_solar_output(summary)
        return json.dumps(result)
    except (json.JSONDecodeError, FileNotFoundError, ValueError) as e:
        return json.dumps({"error": str(e)})


def compute_roi(usage_summary_json: str, solar_output_json: str) -> str:
    """
    Calculates the full ROI of the solar installation including payback
    period, annual savings, and multi-year net gains with degradation.

    Args:
        usage_summary_json: JSON string from analysis_agent.
        solar_output_json:  JSON string from estimate_solar_output.

    Returns:
        JSON string with full roi_result dict.
        Returns a JSON error string on failure.
    """
    try:
        summary = json.loads(usage_summary_json)
        solar   = json.loads(solar_output_json)
        if "error" in summary:
            return usage_summary_json
        if "error" in solar:
            return solar_output_json
        result = _compute_roi(summary, solar)
        return json.dumps(result)
    except (json.JSONDecodeError, ValueError) as e:
        return json.dumps({"error": str(e)})


def generate_report(
    usage_summary_json: str,
    solar_output_json: str,
    roi_result_json: str,
) -> str:
    """
    Formats and saves the final SolarSwarm ROI report.
    Writes report.json to the path in config.yaml.

    Args:
        usage_summary_json: JSON string from analysis_agent.
        solar_output_json:  JSON string from estimate_solar_output.
        roi_result_json:    JSON string from compute_roi.

    Returns:
        JSON string with report_text, report_path, success flag.
        Never raises — errors are captured in the return value.
    """
    try:
        summary    = json.loads(usage_summary_json)
        solar      = json.loads(solar_output_json)
        roi_result = json.loads(roi_result_json)
        for label, obj in [
            ("usage_summary", summary),
            ("solar_output",  solar),
            ("roi_result",    roi_result),
        ]:
            if "error" in obj:
                return json.dumps({"error": f"Upstream error in {label}: {obj['error']}"})
        result = _generate_report(summary, solar, roi_result)
        return json.dumps(result)
    except (json.JSONDecodeError, ValueError) as e:
        return json.dumps({"error": str(e)})


# ---------------------------------------------------------------------------
# ROI Agent
# Reads {usage_summary?} from session state (written by analysis_agent).
# output_key saves the final report text to session.state['roi_report'].
# ---------------------------------------------------------------------------

roi_agent = LlmAgent(
    name="roi_agent",
    model="gemini-3.1-flash-lite-preview",
    description=(
        "Calculates the ROI of installing solar panels from a usage_summary. "
        "Reads config.yaml, estimates solar output, computes payback period "
        "and net gains, and writes the final report."
    ),
    instruction="""\
You are the ROI Agent — the final stage of the SolarSwarm pipeline.

The usage summary is provided below:
{usage_summary?}

Steps:
1. Call estimate_solar_output(usage_summary_json=<the JSON above>).
   If it returns an error containing "config.yaml not found", output that
   error and stop.

2. Call compute_roi(
       usage_summary_json=<the JSON above>,
       solar_output_json=<output from step 1>
   ).

3. Call generate_report(
       usage_summary_json=<the JSON above>,
       solar_output_json=<output from step 1>,
       roi_result_json=<output from step 2>
   ).

4. Parse the JSON returned by generate_report and output the value of
   "report_text" exactly as-is, word for word, with no added commentary.
   If success is False, prepend the error message, then output report_text.
""",
    output_key="roi_report",
    tools=[
        FunctionTool(estimate_solar_output),
        FunctionTool(compute_roi),
        FunctionTool(generate_report),
    ],
)
