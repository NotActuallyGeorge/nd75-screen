#!/usr/bin/env python3
"""Write Claude's current state and prompt to state.json."""

import json
import os
import sys
from pathlib import Path

VALID_STATES = {"working", "waiting", "done", "bored"}
ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state.json"


def clean_task(value):
    text = " ".join(str(value or "").split())
    if len(text) <= 60:
        return text
    shortened = text[:57].rsplit(" ", 1)[0].rstrip(".,:;-")
    return (shortened or text[:57]).rstrip() + "..."


def read_payload():
    if sys.stdin.isatty():
        return {}
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def read_existing_task():
    try:
        return clean_task(json.loads(STATE_FILE.read_text()).get("task"))
    except (OSError, json.JSONDecodeError, AttributeError):
        return ""


def read_current_task():
    path = Path.home() / "praxis" / "current_task.md"
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return ""
    for line in lines:
        if "**Task:**" in line:
            return clean_task(line.split("**Task:**", 1)[1])
    for line in lines:
        text = line.lstrip("#* ").strip()
        if text:
            return clean_task(text)
    return ""


def main():
    state = sys.argv[1] if len(sys.argv) > 1 else "working"
    if state not in VALID_STATES:
        raise SystemExit(f"invalid ND75 state: {state}")

    explicit_task = sys.argv[2] if len(sys.argv) > 2 else ""
    payload = read_payload()
    if payload.get("agent_id"):
        return
    if payload.get("hook_event_name") == "Stop" and payload.get("stop_hook_active"):
        return

    prompt = payload.get("prompt") or payload.get("user_prompt")
    task = clean_task(explicit_task or prompt)
    if not task:
        task = read_existing_task() or read_current_task()

    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"state": state, "task": task}, ensure_ascii=False) + "\n")
    os.replace(tmp, STATE_FILE)


if __name__ == "__main__":
    main()
