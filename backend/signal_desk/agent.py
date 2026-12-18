"""Claude-powered triage agent.

Flow per alert group:
  1. Send the group (as untrusted data) + system prompt + tools to Claude.
  2. Execute any read-only tool calls Claude makes and return results.
  3. Stop when Claude calls `submit_triage` (or the step budget runs out).
  4. Run guardrails over the decision.
"""
from __future__ import annotations

import json
import os
from typing import Any

from .guardrails import apply_guardrails
from .models import AlertGroup, Disposition, Severity, TriageDecision
from .tools import TOOLS, run_tool

DEFAULT_MODEL = os.getenv("SIGNAL_DESK_MODEL", "claude-sonnet-5-5")
MAX_STEPS = int(os.getenv("SIGNAL_DESK_MAX_STEPS", "8"))

