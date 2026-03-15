"""
pipeline.py -- SequentialAgent orchestrator for the SolarSwarm pipeline.

Wires ingestion_agent -> analysis_agent -> roi_agent in a guaranteed
linear sequence using ADK's SequentialAgent. Agents communicate via
shared session state (output_key / {state_key?} templating) rather than
LLM delegation, making the execution order deterministic.
"""

import time
from google.adk.agents import SequentialAgent
from google.adk.agents.callback_context import CallbackContext

from agents.ingestion_agent import ingestion_agent
from agents.analysis_agent  import analysis_agent
from agents.roi_agent       import roi_agent

# ---------------------------------------------------------------------------
# Rate limit delay — seconds to wait before each agent starts.
# Free tier (15 RPM): 5s gives ~12 RPM headroom across 3 agents.
# Set to 0 once billing is enabled.
# ---------------------------------------------------------------------------
INTER_AGENT_DELAY_SEC = 15


def _rate_limit_delay(callback_context: CallbackContext) -> None:
    agent_name = callback_context.agent_name
    if INTER_AGENT_DELAY_SEC > 0:
        print(
            f"  [rate-limit] waiting {INTER_AGENT_DELAY_SEC}s before {agent_name}...",
            flush=True,
        )
        time.sleep(INTER_AGENT_DELAY_SEC)


pipeline = SequentialAgent(
    name="solarswarm_pipeline",
    description=(
        "End-to-end solar ROI analysis pipeline. "
        "Ingests electricity data, analyses usage patterns, "
        "and produces a full ROI report."
    ),
    sub_agents=[
        ingestion_agent,   # Step 1: ingest + validate -> consumption_data
        analysis_agent,    # Step 2: stats + peaks     -> usage_summary
        roi_agent,         # Step 3: ROI + report      -> roi_report
    ],
    before_agent_callback=_rate_limit_delay,
)

# Alias used by agent.py (adk web) and main.py
root_agent = pipeline
