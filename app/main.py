"""
main.py -- SolarSwarm ROI Analyzer entry point.

Wires ingestion_agent -> analysis_agent -> roi_agent and runs
the full pipeline for a single user request.

Usage:
    python app/main.py --input path/to/consumption.csv
    python app/main.py --kwh 4500
"""

import argparse
import asyncio
import os
import re
import sys
import time
import warnings

# Suppress ADK's "non-text parts in the response" logging noise
warnings.filterwarnings("ignore", message=".*non-text parts.*")

# Load environment variables from .env (if present) before any other imports
from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

# Make agents/ and tools/ importable from the project root
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _PROJECT_ROOT)
sys.path.insert(0, os.path.join(_PROJECT_ROOT, "tools"))

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types, errors as genai_errors
from agents.pipeline import pipeline

# ---------------------------------------------------------------------------
# Retry configuration
# ---------------------------------------------------------------------------

_MAX_ATTEMPTS  = 3
_BASE_WAIT_SEC = 60   # fallback wait if API doesn't tell us how long


def _parse_retry_delay(error: Exception) -> float:
    match = re.search(r"retry in\s+([\d.]+)s", str(error), re.IGNORECASE)
    return float(match.group(1)) if match else float(_BASE_WAIT_SEC)


def _is_rate_limit(error: Exception) -> bool:
    """Returns True if this is a retriable 429 quota error."""
    return isinstance(error, genai_errors.ClientError) and "429" in str(error)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def build_message(args: argparse.Namespace) -> types.Content:
    """Builds the initial user Content from CLI arguments."""
    if args.input:
        path = os.path.abspath(args.input)
        text = f"Please analyse my electricity consumption CSV and calculate solar ROI: {path}"
    elif args.kwh is not None:
        text = (
            f"My annual electricity consumption is {args.kwh} kWh. "
            f"Please calculate my solar ROI."
        )
    else:
        raise ValueError("Provide either --input or --kwh.")
    return types.Content(role="user", parts=[types.Part(text=text)])


async def run_pipeline(user_message: types.Content) -> None:
    """Runs the full three-agent pipeline for one turn."""
    session_service = InMemorySessionService()
    runner = Runner(
        agent=pipeline,
        session_service=session_service,
        app_name="solarswarm",
    )
    session = await session_service.create_session(
        app_name="solarswarm",
        user_id="user",
    )

    print("\nSolarSwarm starting pipeline...\n")

    async for event in runner.run_async(
        user_id="user",
        session_id=session.id,
        new_message=user_message,
    ):
        if not (hasattr(event, "content") and event.content):
            continue
        if not event.content.parts:
            continue
        for part in event.content.parts:
            if not hasattr(part, "text") or not part.text:
                continue
            if event.is_final_response():
                print(part.text.strip())


def run_with_retry(user_message: types.Content) -> None:
    """
    Runs the pipeline with exponential backoff on 429 rate-limit errors.
    Waits for the delay suggested by the API, then retries up to _MAX_ATTEMPTS.
    Exits cleanly with a human-readable message on final failure.
    """
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            asyncio.run(run_pipeline(user_message))
            return  # Success — exit retry loop
        except Exception as exc:
            if _is_rate_limit(exc):
                wait = _parse_retry_delay(exc)
                if attempt < _MAX_ATTEMPTS:
                    print(
                        f"\n[SolarSwarm] Rate limit hit (attempt {attempt}/{_MAX_ATTEMPTS}). "
                        f"Waiting {wait:.0f}s before retrying...",
                        flush=True,
                    )
                    time.sleep(wait)
                else:
                    print(
                        f"\n[SolarSwarm] Rate limit hit on all {_MAX_ATTEMPTS} attempts. "
                        f"Please wait a minute and try again, or consider upgrading your "
                        f"Gemini API plan at https://ai.dev/rate-limit",
                        flush=True,
                    )
                    sys.exit(1)
            else:
                # Non-retriable error — surface it cleanly and exit
                print(f"\n[SolarSwarm] Pipeline failed: {exc}", flush=True)
                sys.exit(1)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="SolarSwarm ROI Analyzer — evaluates solar panel ROI from electricity data."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--input", "-i",
        metavar="CSV_PATH",
        help="Path to a CSV file with electricity consumption data (date, kwh columns).",
    )
    group.add_argument(
        "--kwh", "-k",
        type=float,
        metavar="ANNUAL_KWH",
        help="Your total annual electricity consumption in kWh.",
    )
    args = parser.parse_args()

    message = build_message(args)
    run_with_retry(message)


if __name__ == "__main__":
    main()
