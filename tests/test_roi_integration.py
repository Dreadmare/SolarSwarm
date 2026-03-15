"""
test_roi_integration.py -- End-to-end integration test for the full
SolarSwarm pipeline: ingestion_agent -> analysis_agent -> roi_agent.

Requires:
  - GOOGLE_GENAI_API_KEY set in your environment
  - app/config.yaml filled in with valid values
  - pip install google-adk pandas pyyaml

Run with:
    GOOGLE_GENAI_API_KEY=your_key pytest tests/test_roi_integration.py -v -s

Skipped automatically if no API key is present.
"""

import json
import os
import sys
import tempfile
import textwrap
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

pytestmark = pytest.mark.skipif(
    not os.getenv("GOOGLE_GENAI_API_KEY"),
    reason="GOOGLE_GENAI_API_KEY not set -- skipping integration tests",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_csv(tmp_path, content: str) -> str:
    p = tmp_path / "consumption.csv"
    p.write_text(textwrap.dedent(content).strip())
    return str(p)


def run_full_pipeline(user_message: str) -> str:
    """
    Runs the entire pipeline from ingestion_agent through to roi_agent
    and returns the final text response.
    """
    from google.adk.runners import InMemoryRunner
    from google.genai import types
    from agents.ingestion_agent import ingestion_agent
    import asyncio

    runner = InMemoryRunner(
        agent=ingestion_agent,
        app_name="solarswarm_roi_test",
    )

    async def _run():
        session = await runner.session_service.create_session(
            app_name="solarswarm_roi_test",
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


# ===========================================================================
# Integration Test 1 — Full pipeline with CSV input
# Validates the complete ingestion -> analysis -> ROI chain.
# ===========================================================================

class TestFullPipelineCsvInput:

    def test_pipeline_returns_non_empty_response(self, tmp_path):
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
        response = run_full_pipeline(
            f"Analyse my electricity usage and give me a solar ROI report: {csv_path}"
        )
        assert response, "Pipeline returned empty response"
        assert len(response) > 50

    def test_pipeline_mentions_annual_consumption(self, tmp_path):
        # Annual total = 3845 kWh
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
        response = run_full_pipeline(
            f"Please calculate my solar ROI: {csv_path}"
        )
        assert any(s in response for s in ["3845", "3,845"]), (
            f"Expected annual total 3845 in response.\nResponse: {response}"
        )

    def test_pipeline_mentions_roi_terms(self, tmp_path):
        csv_path = make_csv(tmp_path, """
            date,kwh
            2024-01-01,400.0
            2024-02-01,380.0
            2024-03-01,360.0
            2024-04-01,340.0
            2024-05-01,330.0
            2024-06-01,370.0
            2024-07-01,500.0
            2024-08-01,490.0
            2024-09-01,410.0
            2024-10-01,360.0
            2024-11-01,370.0
            2024-12-01,390.0
        """)
        response = run_full_pipeline(
            f"Calculate the ROI of solar panels for my home: {csv_path}"
        )
        roi_terms = ["payback", "savings", "roi", "solar", "annual", "year"]
        assert any(t in response.lower() for t in roi_terms), (
            f"Response does not mention ROI-related terms.\nResponse: {response}"
        )

    def test_report_json_written_to_disk(self, tmp_path):
        """
        Checks that report.json is created on disk after the pipeline runs.
        The path is defined in app/config.yaml.
        """
        csv_path = make_csv(tmp_path, """
            date,kwh
            2024-01-01,350.0
            2024-06-01,450.0
            2024-12-01,400.0
        """)
        run_full_pipeline(
            f"Analyse this CSV and calculate solar ROI: {csv_path}"
        )
        # Default report path from config.yaml (relative to project root)
        project_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..")
        )
        report_path = os.path.join(project_root, "report.json")
        assert os.path.exists(report_path), (
            f"report.json was not written to {report_path}"
        )
        with open(report_path) as f:
            data = json.load(f)
        assert "summary" in data
        assert "yearly_breakdown" in data


# ===========================================================================
# Integration Test 2 — Full pipeline with single kWh value input
# Validates the single-value path and estimated distribution handling.
# ===========================================================================

class TestFullPipelineSingleValueInput:

    def test_pipeline_handles_single_kwh_value(self):
        response = run_full_pipeline(
            "My annual electricity usage is 5000 kWh. What is my solar ROI?"
        )
        assert response, "Pipeline returned empty response"
        assert any(s in response for s in ["5000", "5,000"]), (
            f"Expected 5000 kWh in response.\nResponse: {response}"
        )

    def test_pipeline_notes_estimated_distribution(self):
        """
        When a single value is used, analysis_agent should note that
        peak detection is unavailable. This should be mentioned somewhere
        in the pipeline's response.
        """
        response = run_full_pipeline(
            "I use 4800 kWh per year. Please give me my solar panel ROI."
        )
        assert response, "Pipeline returned empty response"
        assert any(
            term in response.lower()
            for term in [
                "estimated", "uniform", "identical", "single",
                "no peak", "csv", "timestamped", "even"
            ]
        ), (
            f"Pipeline did not flag estimated distribution.\nResponse: {response}"
        )
