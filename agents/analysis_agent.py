"""
analysis_agent.py -- Agent 2 of the SolarSwarm pipeline.

Responsibilities:
  - Read consumption_data from session.state via {consumption_data?} in instruction.
  - Call compute_stats, detect_peaks, summarize_usage.
  - Write usage_summary to session.state['usage_summary'] via output_key.
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from compute_stats   import compute_stats   as _compute_stats
from detect_peaks    import detect_peaks    as _detect_peaks
from summarize_usage import summarize_usage as _summarize_usage


# ---------------------------------------------------------------------------
# Tool wrappers — JSON string in, JSON string out
# ---------------------------------------------------------------------------

def compute_stats(consumption_data_json: str) -> str:
    """
    Computes descriptive statistics over the monthly kWh breakdown.

    Args:
        consumption_data_json: JSON string of the validated consumption_data
                               dict produced by ingestion_agent.

    Returns:
        JSON string containing mean, std dev, min, max, annual total, and
        peak_threshold_kwh (mean + 1 std dev).
        Returns a JSON error string on failure.
    """
    try:
        data = json.loads(consumption_data_json)
        if "error" in data:
            return consumption_data_json
        result = _compute_stats(data)
        return json.dumps(result)
    except (json.JSONDecodeError, ValueError) as e:
        return json.dumps({"error": str(e)})


def detect_peaks(consumption_data_json: str, stats_json: str) -> str:
    """
    Identifies peak consumption months: those exceeding mean + 1 std dev.

    Args:
        consumption_data_json: JSON string of validated consumption_data.
        stats_json:            JSON string output from compute_stats.

    Returns:
        JSON string with peak_months list, peak_count, and
        is_estimated_distribution flag.
        Returns a JSON error string on failure.
    """
    try:
        data  = json.loads(consumption_data_json)
        stats = json.loads(stats_json)
        if "error" in data:
            return consumption_data_json
        if "error" in stats:
            return stats_json
        result = _detect_peaks(data, stats)
        return json.dumps(result)
    except (json.JSONDecodeError, ValueError) as e:
        return json.dumps({"error": str(e)})


def summarize_usage(
    consumption_data_json: str,
    stats_json: str,
    peaks_json: str,
) -> str:
    """
    Assembles the final usage_summary dict for the ROI Agent.

    Args:
        consumption_data_json: JSON string of validated consumption_data.
        stats_json:            JSON string from compute_stats.
        peaks_json:            JSON string from detect_peaks.

    Returns:
        JSON string of usage_summary with annual_total_kwh guaranteed at
        the top level.
        Returns a JSON error string on failure.
    """
    try:
        data  = json.loads(consumption_data_json)
        stats = json.loads(stats_json)
        peaks = json.loads(peaks_json)
        for label, obj in [("consumption_data", data), ("stats", stats), ("peaks", peaks)]:
            if "error" in obj:
                return json.dumps({"error": f"Upstream error in {label}: {obj['error']}"})
        result = _summarize_usage(data, stats, peaks)
        return json.dumps(result)
    except (json.JSONDecodeError, ValueError) as e:
        return json.dumps({"error": str(e)})


# ---------------------------------------------------------------------------
# Analysis Agent
# Reads {consumption_data?} from session state (written by ingestion_agent).
# output_key saves this agent's reply to session.state['usage_summary'].
# ---------------------------------------------------------------------------

analysis_agent = LlmAgent(
    name="analysis_agent",
    model="gemini-3.1-flash-lite-preview",
    description=(
        "Analyses validated electricity consumption data. Computes monthly "
        "statistics, detects peak usage months, and assembles a usage_summary."
    ),
    instruction="""\
You are the Analysis Agent in the SolarSwarm pipeline.

The validated consumption data is provided below:
{consumption_data?}

Steps:
1. Call compute_stats(consumption_data_json=<the JSON above>).

2. Call detect_peaks(
       consumption_data_json=<the JSON above>,
       stats_json=<output from step 1>
   ).

3. Call summarize_usage(
       consumption_data_json=<the JSON above>,
       stats_json=<output from step 1>,
       peaks_json=<output from step 2>
   ).

4. Check the result:
   - If it contains an "error" key, output the error message and stop.
   - If is_estimated_distribution is true, append a note that peak detection
     is unavailable for single-value inputs and suggest uploading a CSV.

5. Output the usage_summary as a single raw JSON string and nothing else.
   Do not add any explanation, markdown, or commentary around it.
   The exact JSON string you output will be read by the next agent.
""",
    output_key="usage_summary",
    tools=[
        FunctionTool(compute_stats),
        FunctionTool(detect_peaks),
        FunctionTool(summarize_usage),
    ],
)
