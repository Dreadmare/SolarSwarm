"""
test_analysis_integration.py -- Integration test for analysis_agent via ADK.

Requires:
  - GOOGLE_GENAI_API_KEY set in your environment
  - pip install google-adk pandas pyyaml

Run with:
    GOOGLE_GENAI_API_KEY=your_key pytest tests/test_analysis_integration.py -v -s

Skipped automatically if no API key is set.
"""

import json
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

pytestmark = pytest.mark.skipif(
    not os.getenv("GOOGLE_GENAI_API_KEY"),
    reason="GOOGLE_GENAI_API_KEY not set -- skipping integration tests",
)


# ---------------------------------------------------------------------------
# Shared test data
# ---------------------------------------------------------------------------

SEASONAL_CONSUMPTION = {
    "monthly_kwh": {
        "2024-01": 310.0,
        "2024-02": 290.0,
        "2024-03": 270.0,
        "2024-04": 250.0,
        "2024-05": 260.0,
        "2024-06": 380.0,
        "2024-07": 520.0,
        "2024-08": 510.0,
        "2024-09": 340.0,
        "2024-10": 280.0,
        "2024-11": 295.0,
        "2024-12": 330.0,
    },
    "annual_total_kwh": 4035.0,
    "source": "csv",
    "valid": True,
    "warnings": [],
}

FLAT_CONSUMPTION = {
    "monthly_kwh": {f"avg-{str(m).zfill(2)}": 400.0 for m in range(1, 13)},
    "annual_total_kwh": 4800.0,
    "source": "single_value",
    "valid": True,
    "warnings": [],
}


# ---------------------------------------------------------------------------
# ADK runner helper
# ---------------------------------------------------------------------------

def run_analysis_agent(consumption_data: dict) -> str:
    """
    Runs analysis_agent for one turn, passing consumption_data as a JSON string.
    Returns the final text response from the agent.
    """
    from google.adk.runners import InMemoryRunner
    from google.genai import types
    from agents.analysis_agent import analysis_agent
    import asyncio

    message = (
        f"Please analyse this consumption data and calculate the solar ROI: "
        f"{json.dumps(consumption_data)}"
    )

    runner = InMemoryRunner(
        agent=analysis_agent,
        app_name="solarswarm_analysis_test",
    )

    async def _run():
        session = await runner.session_service.create_session(
            app_name="solarswarm_analysis_test",
            user_id="test_user",
        )
        content = types.Content(role="user", parts=[types.Part(text=message)])
        final_response = ""
        async for event in runner.run_async(
            user_id="test_user",
            session_id=session.id,
            new_message=content,
        ):
            if event.is_final_response() and event.content:
                for part in event.content.parts:
                    if hasattr(part, "text"):
                        final_response += part.text
        return final_response

    return asyncio.run(_run())


# ===========================================================================
# Integration Test 1: Seasonal CSV data -> peaks detected + ROI stub report
# ===========================================================================

class TestAnalysisAgentSeasonalData:

    def test_response_is_non_empty(self):
        response = run_analysis_agent(SEASONAL_CONSUMPTION)
        assert response, "Agent returned an empty response"
        assert len(response) > 40

    def test_response_mentions_annual_total(self):
        response = run_analysis_agent(SEASONAL_CONSUMPTION)
        # Annual total is 4035 kWh -- agent should reference it
        assert any(s in response for s in ["4035", "4,035"]), (
            f"Response does not mention annual total 4035 kWh.\nResponse: {response}"
        )

    def test_response_mentions_peak_months(self):
        response = run_analysis_agent(SEASONAL_CONSUMPTION)
        # July and August are clear peaks -- at least one should be mentioned
        assert any(
            term in response
            for term in ["July", "August", "2024-07", "2024-08", "peak", "summer"]
        ), (
            f"Response does not mention peak months.\nResponse: {response}"
        )

    def test_response_mentions_roi_or_savings(self):
        response = run_analysis_agent(SEASONAL_CONSUMPTION)
        assert any(
            term in response.lower()
            for term in ["roi", "savings", "solar", "payback", "report"]
        ), (
            f"Response does not mention ROI-related terms.\nResponse: {response}"
        )


# ===========================================================================
# Integration Test 2: Flat single-value data -> estimated distribution flagged
# ===========================================================================

class TestAnalysisAgentFlatData:

    def test_response_is_non_empty(self):
        response = run_analysis_agent(FLAT_CONSUMPTION)
        assert response, "Agent returned an empty response"

    def test_response_mentions_annual_total(self):
        response = run_analysis_agent(FLAT_CONSUMPTION)
        assert any(s in response for s in ["4800", "4,800"]), (
            f"Response does not mention annual total 4800 kWh.\nResponse: {response}"
        )

    def test_agent_flags_estimated_distribution(self):
        response = run_analysis_agent(FLAT_CONSUMPTION)
        # Agent should note that peaks are unavailable / data is estimated
        assert any(
            term in response.lower()
            for term in [
                "estimated", "identical", "single", "uniform",
                "no peak", "unavailable", "csv", "timestamped",
            ]
        ), (
            f"Agent did not flag estimated distribution.\nResponse: {response}"
        )
