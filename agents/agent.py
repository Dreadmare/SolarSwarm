"""
agent.py -- ADK web UI entry point for SolarSwarm.

Usage (run from the PROJECT ROOT):
    adk web                  # Mac/Linux
    adk web --no-reload      # Windows
"""

import os
import sys

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
if os.path.join(_PROJECT_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(_PROJECT_ROOT, "tools"))

from agents.pipeline import root_agent  # noqa: F401, E402
