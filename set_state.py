#!/usr/bin/env python3
"""Write Claude's current state, live activity, and agent progress to state.json.

Called by Claude Code hooks (see ~/.claude/settings.json):
  UserPromptSubmit  -> set_state.sh working     (prompt becomes the task line)
  PreToolUse (*)    -> set_state.sh activity    (live "what Claude is doing" line)
  SubagentStop      -> set_state.sh agent_done
  Stop/Notification -> set_state.sh waiting
  SessionEnd        -> set_state.sh bored

The status page only reads {state, task}; the other fields are bookkeeping so
later events can compose the task line (original prompt, agent counts, timestamps).
"""

import json
import os
import re
import sys
import time
from pathlib import Path

VALID_STATES = {"working", "waiting", "done", "bored"}
EVENTS = {"activity", "agent_done"}
ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state.json"

# Min seconds between activity-driven task-line changes. Keeps flash writes bounded:
# the page adds a 30 s push debounce on top and coalesces to the latest text.
ACTIVITY_MIN_S = float(os.environ.get("ND75_ACTIVITY_MIN_S", "45"))

# Bookkeeping tools that aren't worth a flash write.
SKIP_TOOLS = {"TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet",
              "EnterPlanMode", "ExitPlanMode", "ToolSearch"}


def clean_task(value, limit=60):
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    shortened = text[:limit - 3].rsplit(" ", 1)[0].rstrip(".,:;-")
    return (shortened or text[:limit - 3]).rstrip() + "..."


def read_payload():
    if sys.stdin.isatty():
        return {}
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except (OSError, json.JSONDecodeError):
        return {}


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


def strip_markdown(text):
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = text.replace("`", "").replace("**", "")
    text = re.sub(r"^\s*[#>*-]+\s+", "", text, flags=re.M)   # heading/list markers
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)     # [label](url) -> label
    return text


def last_assistant_text(transcript_path):
    """First words of Claude's latest reply — the recap line for the DONE card."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 262144))
            tail = f.read().decode("utf-8", "replace")
    except (OSError, TypeError):
        return ""
    for line in reversed(tail.splitlines()):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") != "assistant":
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = " ".join(c.get("text", "") for c in content
                            if isinstance(c, dict) and c.get("type") == "text")
        else:
            continue
        text = clean_task(strip_markdown(text))
        if text:
            return text
    return ""


def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(data):
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False) + "\n")
    os.replace(tmp, STATE_FILE)


def activity_line(name, tool_input):
    """One short human line for what a tool call is doing."""
    if not name or name in SKIP_TOOLS:
        return ""
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    base = os.path.basename(str(path))
    if name in {"Edit", "Write", "NotebookEdit"}:
        return f"Editing {base}" if base else "Editing files"
    if name == "Read":
        return f"Reading {base}" if base else "Reading files"
    if name == "Bash":
        desc = tool_input.get("description") or tool_input.get("command") or ""
        return clean_task(f"Running: {desc}", 48) if desc else "Running a command"
    if name in {"Grep", "Glob"}:
        return "Searching the code"
    if name == "WebSearch":
        return "Searching the web"
    if name == "WebFetch":
        return "Reading a webpage"
    if name == "Skill":
        skill = tool_input.get("skill") or ""
        return clean_task(f"Skill: {skill}", 40) if skill else "Loading a skill"
    if name.startswith("mcp__"):
        server = name.split("__")[1] if "__" in name[5:] + "__" else name[5:]
        if "chrome" in server.lower():
            return "Driving Chrome"
        if "gmail" in server.lower():
            return "Checking Gmail"
        return clean_task("Using " + server.replace("_", " ").replace("-", " "), 40)
    return clean_task(f"Using {name}", 40)


def compose_task(data):
    """Fold agent progress + activity (or the prompt) into the displayed line."""
    agent = ""
    total = data.get("agents_total", 0)
    if total:
        done = data.get("agents_done", 0)
        agent = f"Agent {done}/{total} done" if done else \
            (f"{total} agents running" if total > 1 else "1 agent running")
    detail = data.get("activity") or data.get("prompt") or ""
    return clean_task(" — ".join(p for p in (agent, detail) if p))


def handle_event(event, payload):
    data = load_state()
    if data.get("state") not in {"working", "waiting"}:
        return

    # Asking the user a question IS the waiting state — show the question itself
    if event == "activity" and payload.get("tool_name") == "AskUserQuestion":
        if payload.get("agent_id"):
            return
        questions = (payload.get("tool_input") or {}).get("questions") or [{}]
        question = clean_task(questions[0].get("question"))
        save_state({"state": "waiting", "task": question or data.get("prompt", ""),
                    "prompt": data.get("prompt", "")})
        return

    # Any other tool call while "waiting" means the question got answered
    if data.get("state") == "waiting":
        if event != "activity" or payload.get("agent_id"):
            return
        data = {"state": "working", "task": data.get("prompt", ""),
                "prompt": data.get("prompt", ""),
                "agents_total": 0, "agents_done": 0, "activity": "", "activity_ts": 0}

    if event == "agent_done":
        data["agents_done"] = data.get("agents_done", 0) + 1
        if data["agents_done"] > data.get("agents_total", 0):
            data["agents_total"] = data["agents_done"]
        data["task"] = compose_task(data)
        save_state(data)
        return

    # activity — ignore tool use inside subagents; they're shown via the counter
    if payload.get("agent_id"):
        return
    name = payload.get("tool_name") or ""
    if name in {"Task", "Agent"}:
        data["agents_total"] = data.get("agents_total", 0) + 1
        data["task"] = compose_task(data)
        save_state(data)
        return
    line = activity_line(name, payload.get("tool_input") or {})
    if not line or line == data.get("activity"):
        return
    if time.time() - data.get("activity_ts", 0) < ACTIVITY_MIN_S:
        return
    data["activity"] = line
    data["activity_ts"] = time.time()
    data["task"] = compose_task(data)
    save_state(data)


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "working"
    payload = read_payload()

    if arg in EVENTS:
        handle_event(arg, payload)
        return

    if arg not in VALID_STATES:
        raise SystemExit(f"invalid ND75 state: {arg}")
    if payload.get("agent_id"):
        return
    if payload.get("hook_event_name") == "Stop" and payload.get("stop_hook_active"):
        return

    explicit_task = sys.argv[2] if len(sys.argv) > 2 else ""
    prev = load_state()

    if arg == "working":
        prompt = payload.get("prompt") or payload.get("user_prompt")
        task = clean_task(explicit_task or prompt) or prev.get("prompt") or read_current_task()
        save_state({"state": "working", "task": task, "prompt": task,
                    "agents_total": 0, "agents_done": 0, "activity": "", "activity_ts": 0})
        return

    if arg == "waiting":
        # NEEDS YOU: show what Claude is asking for (Notification message)
        message = clean_task(strip_markdown(str(payload.get("message") or "")))
        task = clean_task(explicit_task) or message or prev.get("prompt") or prev.get("task") or ""
    elif arg == "done":
        # DONE: show the start of Claude's recap from the session transcript
        recap = last_assistant_text(payload.get("transcript_path"))
        task = clean_task(explicit_task) or recap or prev.get("prompt") or prev.get("task") or ""
    else:  # bored
        # SessionEnd from one session must not clobber another session mid-turn
        if prev.get("state") == "working":
            return
        task = ""  # page shows "feed me a task"
    save_state({"state": arg, "task": task, "prompt": prev.get("prompt", "")})


if __name__ == "__main__":
    main()
