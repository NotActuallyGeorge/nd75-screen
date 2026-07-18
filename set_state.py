#!/usr/bin/env python3
"""Write Claude Code or Codex state, activity history, and progress to state.json.

Called by agent lifecycle hooks (see README.md):
  UserPromptSubmit  -> set_state.sh working     (prompt becomes the task line)
  Pre/PostToolUse   -> set_state.sh activity    (live "what the agent is doing")
  PermissionRequest -> set_state.sh waiting
  SubagentStart     -> set_state.sh agent_start
  SubagentStop      -> set_state.sh agent_done
  Stop              -> set_state.sh done
  Notification      -> set_state.sh waiting     (Claude Code)
  SessionEnd        -> set_state.sh bored       (Claude Code)

The status page reads the prompt separately from a short structured activity
history. Screen-flash coalescing happens in the browser, so hook events can be
recorded immediately without causing one keyboard write per tool call.
"""

import fcntl
import json
import os
import re
import sys
import time
from pathlib import Path

VALID_STATES = {"working", "waiting", "done", "bored"}
EVENTS = {"activity", "agent_start", "agent_done"}
ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state.json"
LOCK_FILE = ROOT / ".state.lock"

MAX_ACTIVITIES = 4

# Bookkeeping tools that aren't worth a flash write.
SKIP_TOOLS = {"TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet",
              "EnterPlanMode", "ExitPlanMode", "ToolSearch"}


def clean_task(value, limit=96):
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
    tmp = STATE_FILE.with_name(f".{STATE_FILE.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False) + "\n")
        os.replace(tmp, STATE_FILE)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass


def same_session(data, payload):
    """Do not let an older parallel session overwrite the active session."""
    current = data.get("session_id")
    incoming = payload.get("session_id")
    return not (current and incoming and current != incoming)


def detect_provider(payload):
    configured = os.environ.get("ND75_PROVIDER", "").strip().lower()
    if configured in {"claude", "codex"}:
        return configured
    model = str(payload.get("model") or "").lower()
    if model.startswith(("gpt-", "o1", "o3", "o4")):
        return "codex"
    return "claude"


def activity_parts(name, tool_input):
    """Return a short (kind, label) pair for a tool call."""
    if not name or name in SKIP_TOOLS:
        return None
    if not isinstance(tool_input, dict):
        tool_input = {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    base = os.path.basename(str(path))
    if name in {"Edit", "Write", "NotebookEdit", "apply_patch"}:
        return "EDIT", base or "files"
    if name == "Read":
        return "READ", base or "files"
    if name == "Bash" or name.endswith("exec_command"):
        desc = tool_input.get("description") or tool_input.get("cmd") or tool_input.get("command") or ""
        return "RUN", clean_task(desc, 42) if desc else "command"
    if name in {"Grep", "Glob"}:
        return "SEARCH", "code"
    if name == "WebSearch":
        query = tool_input.get("query") or "web"
        return "WEB", clean_task(query, 42)
    if name == "WebFetch":
        return "WEB", "reading page"
    if name == "Skill":
        skill = tool_input.get("skill") or ""
        return "SKILL", clean_task(skill, 36) if skill else "loading"
    if name in {"Task", "Agent"}:
        desc = tool_input.get("description") or tool_input.get("prompt") or "starting agent"
        return "AGENT", clean_task(desc, 42)
    if name.startswith("mcp__"):
        server = name.split("__")[1] if "__" in name[5:] + "__" else name[5:]
        if "chrome" in server.lower():
            return "BROWSE", "Chrome"
        if "gmail" in server.lower():
            return "MAIL", "Gmail"
        return "USE", clean_task(server.replace("_", " ").replace("-", " "), 36)

    # Unified Codex wrappers can expose the outer tool name while putting the
    # concrete operation in their source text. Keep these useful when present.
    source = str(tool_input.get("source") or tool_input.get("code") or "")
    if "apply_patch" in source:
        return "EDIT", "files"
    if "exec_command" in source:
        return "RUN", "command"
    if "web__run" in source:
        return "WEB", "lookup"
    return "TOOL", clean_task(name.replace("_", " "), 36)


def activity_line(name, tool_input):
    """Backward-compatible single-line description used by waiting cards."""
    parts = activity_parts(name, tool_input)
    return " ".join(parts) if parts else ""


def event_time():
    return time.time()


def touch_event(data, now=None):
    now = now or event_time()
    data["last_event_ts"] = now
    data["activity_ts"] = now
    return now


def mark_running_done(data, tool_id="", tool_name=""):
    """Complete the newest matching row, or all stale rows as a fallback."""
    activities = data.get("activities") or []
    matched = False
    if tool_id:
        for entry in reversed(activities):
            if entry.get("status") == "running" and entry.get("id") == tool_id:
                entry["status"] = "done"
                matched = True
                break
    if not matched and tool_name:
        for entry in reversed(activities):
            if entry.get("status") == "running" and entry.get("tool") == tool_name:
                entry["status"] = "done"
                matched = True
                break
    if not matched:
        for entry in activities:
            if entry.get("status") == "running":
                entry["status"] = "done"


def append_activity(data, name, tool_input, payload, status="running"):
    parts = activity_parts(name, tool_input)
    if not parts:
        return False
    kind, label = parts
    tool_id = str(payload.get("tool_use_id") or payload.get("tool_call_id") or "")
    activities = list(data.get("activities") or [])
    entry = {"kind": kind, "label": label, "status": status,
             "tool": name, "id": tool_id, "ts": event_time()}
    if activities and all(activities[-1].get(k) == entry.get(k) for k in ("kind", "label", "status")):
        activities[-1].update(entry)
    else:
        activities.append(entry)
    data["activities"] = activities[-MAX_ACTIVITIES:]
    data["activity"] = activity_line(name, tool_input)
    return True


def handle_event(event, payload):
    data = load_state()
    if data.get("state") not in {"working", "waiting"}:
        return
    if not same_session(data, payload):
        return

    if event == "agent_start":
        if data.get("state") == "waiting":
            data["state"] = "working"
            data["activity"] = ""
            data["activity_ts"] = 0
        pending = data.get("pending_agent_starts", 0)
        if pending:
            data["pending_agent_starts"] = pending - 1
        else:
            data["agents_total"] = data.get("agents_total", 0) + 1
        touch_event(data)
        save_state(data)
        return

    # Asking the user a question IS the waiting state — show the question itself
    if event == "activity" and payload.get("tool_name") == "AskUserQuestion":
        if payload.get("agent_id"):
            return
        questions = (payload.get("tool_input") or {}).get("questions") or [{}]
        question = clean_task(questions[0].get("question"))
        save_state({"state": "waiting", "task": question or data.get("prompt", ""),
                    "prompt": data.get("prompt", ""),
                    "provider": data.get("provider", "claude"),
                    "session_id": data.get("session_id"),
                    "turn_id": payload.get("turn_id") or data.get("turn_id")})
        return

    # Any other tool call while "waiting" means the question got answered
    if data.get("state") == "waiting":
        if event != "activity" or payload.get("agent_id"):
            return
        data = {"state": "working", "task": data.get("prompt", ""),
                "prompt": data.get("prompt", ""),
                "provider": data.get("provider", "claude"),
                "session_id": data.get("session_id"),
                "turn_id": payload.get("turn_id") or data.get("turn_id"),
                "agents_total": 0, "agents_done": 0, "pending_agent_starts": 0,
                "activity": "", "activity_ts": 0, "activities": [],
                "started_ts": event_time(), "last_event_ts": event_time()}

    if event == "agent_done":
        data["agents_done"] = data.get("agents_done", 0) + 1
        if data["agents_done"] > data.get("agents_total", 0):
            data["agents_total"] = data["agents_done"]
        for entry in reversed(data.get("activities") or []):
            if entry.get("kind") == "AGENT" and entry.get("status") == "running":
                entry["status"] = "done"
                break
        touch_event(data)
        save_state(data)
        return

    # activity — ignore tool use inside subagents; they're shown via the counter
    if payload.get("agent_id"):
        return
    name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}
    event_name = str(payload.get("hook_event_name") or "")
    is_post = event_name.startswith("PostToolUse")
    tool_id = str(payload.get("tool_use_id") or payload.get("tool_call_id") or "")

    if name in SKIP_TOOLS or not name:
        return

    if is_post:
        mark_running_done(data, tool_id, name)
        touch_event(data)
        save_state(data)
        return

    # Claude may not emit PostToolUse, so a new main-agent tool safely closes
    # the previous row before becoming the active one.
    mark_running_done(data)
    if name in {"Task", "Agent"}:
        data["agents_total"] = data.get("agents_total", 0) + 1
        data["pending_agent_starts"] = data.get("pending_agent_starts", 0) + 1
    if not append_activity(data, name, tool_input, payload):
        return
    touch_event(data)
    save_state(data)


def process(arg, payload, explicit_task=""):
    if arg in EVENTS:
        handle_event(arg, payload)
        return

    if arg not in VALID_STATES:
        raise SystemExit(f"invalid ND75 state: {arg}")
    if payload.get("agent_id"):
        return
    if payload.get("hook_event_name") == "Stop" and payload.get("stop_hook_active"):
        return

    prev = load_state()

    if arg == "working":
        prompt = payload.get("prompt") or payload.get("user_prompt")
        task = clean_task(explicit_task or prompt) or prev.get("prompt") or read_current_task()
        now = event_time()
        save_state({"state": "working", "task": task, "prompt": task,
                    "provider": detect_provider(payload),
                    "session_id": payload.get("session_id"),
                    "turn_id": payload.get("turn_id"),
                    "agents_total": 0, "agents_done": 0, "pending_agent_starts": 0,
                    "activity": "", "activity_ts": 0, "activities": [],
                    "started_ts": now, "last_event_ts": now})
        return

    if not same_session(prev, payload):
        return

    if arg == "waiting":
        # NEEDS YOU: Claude sends message; Codex sends an approval description.
        message = clean_task(strip_markdown(str(payload.get("message") or "")))
        tool_input = payload.get("tool_input") or {}
        description = clean_task(strip_markdown(str(tool_input.get("description") or "")))
        if payload.get("hook_event_name") == "PermissionRequest" and not description:
            activity = activity_line(payload.get("tool_name") or "", tool_input)
            description = clean_task(f"Approval needed — {activity}" if activity else "Approval needed")
        task = clean_task(explicit_task) or message or description or prev.get("prompt") or prev.get("task") or ""
    elif arg == "done":
        # Codex supplies the final message directly; Claude falls back to its transcript.
        recap = clean_task(strip_markdown(str(payload.get("last_assistant_message") or "")))
        recap = recap or last_assistant_text(payload.get("transcript_path"))
        task = clean_task(explicit_task) or recap or prev.get("prompt") or prev.get("task") or ""
    else:  # bored
        # SessionEnd from one session must not clobber another session mid-turn
        if prev.get("state") == "working":
            return
        task = ""  # page shows "feed me a task"
    save_state({"state": arg, "task": task, "prompt": prev.get("prompt", ""),
                "provider": prev.get("provider", detect_provider(payload)),
                "session_id": payload.get("session_id") or prev.get("session_id"),
                "turn_id": payload.get("turn_id") or prev.get("turn_id")})


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "working"
    explicit_task = sys.argv[2] if len(sys.argv) > 2 else ""
    payload = read_payload()
    with LOCK_FILE.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        process(arg, payload, explicit_task)


if __name__ == "__main__":
    main()
