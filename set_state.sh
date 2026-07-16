#!/usr/bin/env bash
# Usage: set_state.sh <working|waiting|done|bored> [task text]
# Writes state.json for the ND75 status page (served by state_server.py on :8765).
# Called by Claude Code hooks; task defaults to the current focus in ~/praxis/current_task.md.
STATE="${1:-working}"
TASK="${2:-}"
if [ -z "$TASK" ] && [ -f "$HOME/praxis/current_task.md" ]; then
  TASK=$(grep -m1 -oP '(?<=\*\*Task:\*\*).*' "$HOME/praxis/current_task.md" 2>/dev/null | sed 's/^ *//')
  [ -z "$TASK" ] && TASK=$(grep -m1 -vE '^\s*(#|$)' "$HOME/praxis/current_task.md" | sed 's/^[#* ]*//')
fi
TASK=$(printf '%s' "$TASK" | tr -d '"\\' | cut -c1-60)
TMP="$HOME/nd75-screen/state.json.tmp"
printf '{"state":"%s","task":"%s"}\n' "$STATE" "$TASK" > "$TMP" && mv "$TMP" "$HOME/nd75-screen/state.json"
