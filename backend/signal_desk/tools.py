"""Read-only investigation tools exposed to Claude.

Every tool here is read-only by design. The agent recommends actions; it never
takes containment actions itself. `submit_triage` is the structured-output tool
the agent must call to finish.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from . import store
from .models import Disposition, Severity

TOOLS: list[dict[str, Any]] = [
    {
        "name": "lookup_asset",
        "description": "Get CMDB context for a host: owner, department, business criticality, OS, notes.",
        "input_schema": {
            "type": "object",
            "properties": {"host": {"type": "string"}},
            "required": ["host"],
        },
    },
    {
        "name": "lookup_user",
        "description": "Get identity context for a user: title, privileged flag, usual location, notes (e.g. travel).",
        "input_schema": {
            "type": "object",
            "properties": {"user": {"type": "string"}},
            "required": ["user"],
        },
    },
    {
        "name": "check_reputation",
        "description": "Threat-intel reputation for an IP, domain or file hash. Returns verdict, score (0-100), tags.",
        "input_schema": {
            "type": "object",
            "properties": {"indicator": {"type": "string"}},
            "required": ["indicator"],
        },
    },
    {
        "name": "get_disposition_history",
        "description": "How analysts previously closed alerts from the same rule, optionally scoped to a host, user or domain.",
        "input_schema": {
            "type": "object",
            "properties": {
                "rule": {"type": "string"},
                "host": {"type": "string"},
                "user": {"type": "string"},
                "domain": {"type": "string"},
            },
            "required": ["rule"],
        },
    },
    {
        "name": "submit_triage",
        "description": "Submit the final triage decision for this alert group. Call exactly once, after investigating.",
        "input_schema": {
            "type": "object",
            "properties": {
                "severity": {"type": "string", "enum": [s.value for s in Severity]},
                "disposition": {"type": "string", "enum": [d.value for d in Disposition]},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "summary": {"type": "string", "description": "One or two sentences an analyst can read at a glance."},
                "rationale": {"type": "array", "items": {"type": "string"}, "description": "Reasoning steps, each tied to evidence."},
                "evidence": {"type": "array", "items": {"type": "string"}, "description": "Concrete facts gathered from tools, with source."},
                "recommended_actions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["severity", "disposition", "confidence", "summary", "rationale", "evidence"],
        },
    },
]

HANDLERS: dict[str, Callable[..., Any]] = {
    "lookup_asset": lambda host: store.get_asset(host) or {"error": f"no asset record for {host}"},
    "lookup_user": lambda user: store.get_user(user) or {"error": f"no user record for {user}"},
    "check_reputation": lambda indicator: store.get_reputation(indicator),
    "get_disposition_history": lambda rule, host=None, user=None, domain=None: (
        store.get_history(rule, host, user, domain) or {"result": "no prior dispositions"}
    ),
}


def run_tool(name: str, args: dict[str, Any]) -> str:
    handler = HANDLERS.get(name)
    if handler is None:
        return json.dumps({"error": f"unknown tool {name}"})
    try:
        return json.dumps(handler(**args))
    except TypeError as e:
        return json.dumps({"error": f"bad arguments: {e}"})
