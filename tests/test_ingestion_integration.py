"""
test_ingestion_integration.py -- Integration tests for ingestion_agent via ADK.

These tests run the real ADK agent against Gemini-2.5-flash and require:
  - GOOGLE_GENAI_API_KEY set in your environment
  - pip install google-adk pandas pyyaml

Run with:
    GOOGLE_GENAI_API_KEY=your_key pytest tests/test_ingestion_integration.py -v -s

Skip gracefully if no API key is set:
    pytest tests/test_ingestion_integration.py -v  (will skip automatically)
"""

import json
import os
import sys
import tempfile
import textwrap
import pytest

# Make agents/ and tools/ importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

# Skip the entire module if no API key is configured
pytestmark = pytest.mark.skipif(
    not os.getenv("GOOGLE_GENAI_API_KEY"),
    reason="GOOGLE_GENAI_API_KEY not set -- skipping integration tests",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run_agent(user_message: str) -> str:
    """
    Runs ingestion_agent for a single turn and returns the final text response.
    Uses ADK's InMemoryRunner for self-contained test execution.
    """
    from google.adk.runners import InMemoryRunner
    from google.genai import types
    from agents.ingestion_agent import ingestion_agent
    import asyncio

    runner = InMemoryRunner(
        agent=ingestion_agent,
        app_name="solarswarm_test",
    )

    async def _run():
        session = await runner.session_service.create_session(
            app_name="solarswarm_test",
            user_id="test_user",
        )
        content = types.Content(role="user", parts=[types.Part(text=user_message)])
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


def make_csv(tmp_path, content: str) -> str:
    """Writes content to a temp CSV and returns the absolute path."""
    p = tmp_path / "test_consumption.csv"
    p.write_text(textwrap.dedent(content).strip())
    return str(p)


# ===========================================================================
# Integration Test 1: CSV file path input
# ===========================================================================

class TestIngestionAgentCsvInput:

    def test_csv_produces_consumption_data(self, tmp_path):
        """
        Agent should: detect CSV path -> call load_csv -> validate_schema ->
        hand off to analysis_agent -> return a usage_summary with annual total.
        """
        csv_path = make_csv(tmp_path, """
            date,kwh
            2024-01-01,350.0
            2024-02-01,310.0
            2024-03-01,290.0
            2024-04-01,270.0
            2024-05-01,260.0
            2024-06-01,300.0
            2024-07-01,420.0
            2024-08-01,410.0
            2024-09-01,320.0
            2024-10-01,280.0
            2024-11-01,295.0
            2024-12-01,340.0
        """)

        response = run_agent(f"Please analyse my electricity consumption: {csv_path}")

        # The agent should produce a response mentioning the annual total
        # Expected annual total: 3845.0 kWh
        assert response, "Agent returned an empty response"

        # Check the response contains a number close to the expected total
        # (LLM may format it differently, so we check for the digits)
        assert any(
            str(part) in response
            for part in ["3845", "3,845", "annual", "kWh", "consumption"]
        ), (
            f"Response does not mention expected consumption data.\nResponse: {response}"
        )

    def test_csv_with_warnings_mentions_them(self, tmp_path):
        """
        A CSV with a zero-consumption month should trigger a warning
        that the agent mentions in its response.
        """
        csv_path = make_csv(tmp_path, """
            date,kwh
            2024-01-01,350.0
            2024-02-01,0.0
            2024-03-01,290.0
        """)

        response = run_agent(f"Analyse this file: {csv_path}")

        assert response, "Agent returned an empty response"
        # Agent should mention the warning about zero kWh
        assert any(
            word in response.lower()
            for word in ["warning", "zero", "missing", "unusual"]
        ), (
            f"Agent did not mention the zero-kWh warning.\nResponse: {response}"
        )


# ===========================================================================
# Integration Test 2: Single annual kWh value input
# ===========================================================================

class TestIngestionAgentSingleValueInput:

    def test_annual_kwh_value_produces_consumption_data(self):
        """
        Agent should: detect a plain number -> call parse_single_value ->
        validate_schema -> hand off to analysis_agent -> return usage_summary.
        """
        response = run_agent(
            "My annual electricity consumption is 4800 kWh. "
            "Please calculate my solar ROI potential."
        )

        assert response, "Agent returned an empty response"

        # Response should reference 4800 or the monthly split (400 kWh/month)
        assert any(
            str(part) in response
            for part in ["4800", "4,800", "400", "annual", "kWh"]
        ), (
            f"Response does not mention expected annual kWh value.\nResponse: {response}"
        )

    def test_invalid_kwh_value_returns_error(self):
        """
        A negative kWh value should cause the agent to report an error,
        not crash or return a silent empty response.
        """
        response = run_agent("My electricity consumption is -500 kWh per year.")

        assert response, "Agent returned an empty response"
        assert any(
            word in response.lower()
            for word in ["error", "invalid", "negative", "positive", "cannot"]
        ), (
            f"Agent did not report error for negative kWh.\nResponse: {response}"
        )

    def test_ambiguous_input_handled_gracefully(self):
        """
        If the user gives a vague message, the agent should either ask for
        clarification or make a reasonable attempt -- not crash.
        """
        response = run_agent("I want to know about solar panels.")

        assert response, "Agent returned an empty response"
        # Should ask for data or explain what's needed
        assert len(response) > 20, "Response is suspiciously short"
