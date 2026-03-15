"""
ingestion_agent.py -- Agent 1 of the SolarSwarm pipeline.

Responsibilities:
  - Accept user input as either a CSV file path or an annual kWh value.
  - Detect which format was provided and call the correct tool.
  - Normalise the result into a standard consumption_data schema.
  - Validate the schema via validate_schema.
  - Write the result to session.state['consumption_data'] via output_key.
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from load_csv import load_csv as _load_csv
from parse_single_value import parse_single_value as _parse_single_value
from validate_schema import validate_schema as _validate_schema


# ---------------------------------------------------------------------------
# Tool wrappers — JSON string in, JSON string out
# ---------------------------------------------------------------------------

def load_csv(file_path: str) -> str:
    """
    Parses a timestamped electricity consumption CSV file.
    Handles daily or monthly granularity and aggregates to monthly kWh totals.

    Args:
        file_path: Absolute or relative path to the CSV file provided by the user.

    Returns:
        JSON string containing monthly_kwh dict, source, file_path, and row_count.
        Returns a JSON error string if the file cannot be parsed.
    """
    try:
        result = _load_csv(file_path)
        return json.dumps(result)
    except (FileNotFoundError, ValueError) as e:
        return json.dumps({"error": str(e)})


def parse_single_value(annual_kwh: float) -> str:
    """
    Converts a single annual kWh figure into a monthly consumption schema
    by distributing the value evenly across 12 months.

    Args:
        annual_kwh: The user's total annual electricity consumption in kWh.

    Returns:
        JSON string containing monthly_kwh dict, source, and annual_kwh.
        Returns a JSON error string if the value is invalid.
    """
    try:
        result = _parse_single_value(annual_kwh)
        return json.dumps(result)
    except ValueError as e:
        return json.dumps({"error": str(e)})


def validate_schema(raw_data_json: str) -> str:
    """
    Validates a normalised consumption_data dict and computes the annual total.
    Emits warnings for anomalies (zero months, unusually high/low values).

    Args:
        raw_data_json: JSON string output from load_csv or parse_single_value.

    Returns:
        JSON string of a validated consumption_data dict.
        Returns a JSON error string if validation fails.
    """
    try:
        data = json.loads(raw_data_json)
        if "error" in data:
            return raw_data_json
        result = _validate_schema(data)
        return json.dumps(result)
    except (json.JSONDecodeError, ValueError) as e:
        return json.dumps({"error": str(e)})


# ---------------------------------------------------------------------------
# Ingestion Agent
# output_key saves this agent's final text response to session.state['consumption_data']
# analysis_agent reads it via {consumption_data} in its instruction.
# ---------------------------------------------------------------------------

ingestion_agent = LlmAgent(
    name="ingestion_agent",
    model="gemini-3.1-flash-lite-preview",
    description=(
        "Ingests raw household electricity consumption data from either a "
        "timestamped CSV file or a single annual kWh value. Normalises the "
        "input into a standard consumption_data schema and validates it."
    ),
    instruction="""\
You are the Ingestion Agent in the SolarSwarm pipeline.

Your job is to ingest and validate electricity consumption data.

Steps:
1. Determine whether the user provided a CSV file path or an annual kWh value.
   - File path (contains .csv or path separator) -> call load_csv(file_path=<path>)
   - Plain number -> call parse_single_value(annual_kwh=<number>)

2. Pass the tool output to validate_schema(raw_data_json=<output from step 1>).

3. Check the result:
   - If it contains an "error" key, output the error message and stop.
   - If "warnings" is non-empty, note each warning briefly.

4. Output the validated consumption_data as a single raw JSON string and nothing else.
   Do not add any explanation, markdown, or commentary around it.
   The exact JSON string you output will be read by the next agent.
""",
    output_key="consumption_data",
    tools=[
        FunctionTool(load_csv),
        FunctionTool(parse_single_value),
        FunctionTool(validate_schema),
    ],
)
