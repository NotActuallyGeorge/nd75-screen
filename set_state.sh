#!/usr/bin/env bash
# Usage: set_state.sh <working|waiting|done|bored|activity|agent_start|agent_done> [task text]
# Claude Code or Codex hook JSON arrives on stdin and is parsed by set_state.py.
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/set_state.py" "$@"
