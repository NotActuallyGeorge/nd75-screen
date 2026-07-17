# ND75 Claude Status Screen

A self-contained WebHID page that uses the Chilkey ND75 keyboard's 135x240
LCD as a Claude Code status display.

The keyboard must be connected over wired USB-C. Screen uploads do not work
over Bluetooth or 2.4 GHz.

## Current Behavior

| State | Display | Frames | Typical upload |
| --- | --- | ---: | ---: |
| Working | Three-frame spinner with cycling dots | 3 | about 8-14 seconds |
| Waiting | Static `NEEDS YOU` prompt | 1 | about 3-5 seconds |
| Done | Static completion screen; manual button only | 1 | about 3-5 seconds |
| Bored | Two-frame idle cursor | 2 | about 5-10 seconds |

Working uses three 500 ms frames: `Working.`, `Working..`, and `Working...`.
The complete loop is about 1.5 seconds and transfers in 48 chunks.

Claude's submitted prompt is used as the task line. It is collapsed to one
line, shortened cleanly to 60 characters, and preserved when the state changes
from Working to Waiting.

## Files

- `nd75-status.html`: standalone Chrome/Edge WebHID application.
- `set_state.sh`: small hook-compatible Bash entry point.
- `set_state.py`: validates states, reads Claude hook JSON, and atomically
  writes `state.json`.
- `state_server.py`: localhost-only bridge polled by the page's Auto mode.
- `reference/protocol.md`: reverse-engineered HID protocol and safety notes.
- `WORK_CLAUDE_HANDOFF.md`: workplace setup and agent handoff instructions.

`reference/nd75_bundle.js` is the archived official configurator bundle used
for reverse engineering. It is not required to run or transfer the project.

## Manual Setup

This is the portable, no-install path for a work computer.

1. Copy `nd75-status.html` to a user-writable folder.
2. Plug the ND75 directly into the computer with USB-C.
3. Close the official ND75 configurator and any other tabs using the keyboard.
4. Open the HTML file in a current Chrome or Edge browser.
5. Click **Connect keyboard** and approve the ND75 in the WebHID picker.
6. Enter a task if desired, then click a state button or **Push to screen**.
7. Leave **Auto** unchecked unless the local state bridge is configured.

Firefox and Safari do not provide the required WebHID API. Corporate browser
policy can also disable WebHID.

## Automatic Claude Mode

Automatic mode is tested with Claude Code running in WSL/Linux and Chrome or
Edge running on the Windows host.

Start the bridge:

```bash
cd ~/nd75-screen
chmod +x set_state.sh set_state.py
nohup python3 state_server.py >/tmp/nd75-state-server.log 2>&1 &
curl -fsS http://127.0.0.1:8765/state.json
```

Merge these hooks into `~/.claude/settings.json` without replacing unrelated
settings or hooks:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/nd75-screen/set_state.sh working",
            "async": true,
            "timeout": 5
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/nd75-screen/set_state.sh activity",
            "async": true,
            "timeout": 5
          }
        ]
      }
    ],
    "SubagentStop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/nd75-screen/set_state.sh agent_done",
            "async": true,
            "timeout": 5
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/nd75-screen/set_state.sh done",
            "async": true,
            "timeout": 5
          }
        ]
      }
    ],
    "Notification": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/nd75-screen/set_state.sh waiting",
            "async": true,
            "timeout": 5
          }
        ]
      }
    ],
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/nd75-screen/set_state.sh bored",
            "async": true,
            "timeout": 5
          }
        ]
      }
    ]
  }
}
```

Then open the HTML page, connect the keyboard, and enable **Auto**. The page
polls `http://localhost:8765/state.json` every five seconds and only uploads
when the state or task changes.

State mapping: Stop maps to Done (Claude finished its turn), Notification maps
to NEEDS YOU (Claude is blocked on input or permission), and the state server
serves a Done/NEEDS YOU state older than 20 minutes as Bored, so an abandoned
keyboard asks for work. SessionEnd sets Bored directly but never overrides
another session that is actively working.

The cards show real content, not just labels:

- NEEDS YOU shows what Claude is asking: the Notification message ("Claude
  needs your permission to use Bash") or, for AskUserQuestion tool calls, the
  question text itself. The next tool call flips the card back to Working.
- DONE shows the first line of Claude's recap, read from the session
  transcript (`transcript_path` in the Stop hook payload, markdown stripped,
  latest text entry in the last 256 KB).

## Live Activity and Agent Progress

Two extra events make the Working card show what Claude is actually doing
instead of a static task line:

- `set_state.sh activity` (PreToolUse, all tools) rewrites the task line from
  the tool call — `Editing set_state.py`, `Running: Check repo status`,
  `Searching the web`, `Driving Chrome`, and so on. Spawning a subagent via the
  Task tool switches the line to agent progress: `2 agents running`, then
  `Agent 1/2 done` as SubagentStop events arrive via `set_state.sh agent_done`.
- Activity changes are throttled to one per 45 seconds
  (`ND75_ACTIVITY_MIN_S` overrides) so flash writes stay bounded; the page's
  10-second push debounce coalesces on top of that. State transitions and agent
  counts always apply immediately.
- Tool calls made inside subagents carry `agent_id` and are ignored; the
  counter is their representation. Bookkeeping tools (TodoWrite, task tools)
  never touch the screen.
- On Stop/Notification the original prompt returns as the task line, so
  NEEDS YOU shows the request Claude wants input on, not the last tool used.

## Hook Data Handling

Claude command hooks provide JSON on standard input. `set_state.py` supports
both current `prompt` and older documented `user_prompt` fields.

The handler:

- ignores subagent events so they cannot replace the main task;
- ignores recursive Stop-hook events;
- validates the state name;
- uses proper JSON serialization instead of string concatenation;
- atomically replaces `state.json`;
- preserves the prompt-derived task for Waiting, Done, and Bored states.

Manual testing:

```bash
printf '%s' \
  '{"hook_event_name":"UserPromptSubmit","prompt":"Test the ND75 task line"}' \
  | bash ./set_state.sh working

curl -fsS http://127.0.0.1:8765/state.json
```

## Upload Timing

The firmware accepts raw RGB565 frames. Each full frame is 64,800 bytes and
requires 16 ACK-paced 4096-byte chunks. There is no compression or delta-frame
command in the official configurator.

Approximate transfer sizes:

| Frames | Chunks | UI estimate |
| ---: | ---: | ---: |
| 1 | 16 | 3-4 seconds |
| 2 | 32 | about 7 seconds |
| 6 | 95 | about 21 seconds |

Real hardware varies because flash ACKs take roughly 160-300 ms each.

Imported GIFs are sampled across their complete timeline to at most six upload
frames. This preserves the overall motion better than taking only the first
frames while capping worst-case transfer time.

## Flash Safety

Every screen upload writes persistent keyboard flash. The page therefore:

- uploads only when state or task changes;
- enforces a 30-second minimum between successful pushes;
- never refreshes the same state on a timer;
- sends every chunk only after the keyboard acknowledges the previous chunk.

Do not remove the flash guard or pipeline chunks without hardware evidence.

## Local Bridge Security

`state_server.py` binds only to `127.0.0.1`. It serves only `/state.json` and
allows browser reads from:

- a local `file://` page (`Origin: null`);
- `http://localhost`;
- `http://127.0.0.1`;
- equivalent local HTTPS origins.

Other browser origins receive HTTP 403. Task text still persists in
`state.json`, browser local storage, and the keyboard display. Use generic task
names for confidential workplace material and overwrite the display before
leaving.

## Troubleshooting

### WebHID unavailable

Use current Chrome or Edge. If the browser is company-managed, check whether
the WebHID enterprise policy is disabled.

### ND75 not found

- Use wired USB-C, not Bluetooth or 2.4 GHz.
- Close the official configurator and other ND75 tabs.
- Reload the page and approve both ND75 HID interfaces.

### Keyboard refused transfer or briefly disconnected

Unplug and reconnect USB-C, reload the page, and connect once. Do not repeatedly
modify or replay the initialization sequence.

### Auto mode does not update

```bash
curl -i http://127.0.0.1:8765/state.json
pgrep -af '[s]tate_server.py'
```

Confirm the Auto checkbox is enabled and the hook paths match the project
location.

### Task line is old

Submit a new Claude prompt. UserPromptSubmit supplies the new task; later state
events deliberately preserve it. The 30-second flash guard can delay the
physical display update even when `state.json` is already current.

### Upload feels slow

The delay is hardware flash pacing, not browser download speed. Static states
are fastest. Adding one animation frame adds another 64,800 bytes.

## Protocol Invariants

The following sequence was captured from a successful official-configurator
upload and should not be casually refactored:

1. Open both HID interfaces.
2. Run the one-time control initialization.
3. Send `04 f0` to arm screen transfer mode.
4. Begin each transfer with `04 18`.
5. Require the ready flag from `04 72`.
6. Send one 4096-byte screen chunk per ACK.
7. Finish with `04 02`.

See `reference/protocol.md` for byte-level details.

## Verification

Hardware-independent checks:

```bash
sed -n '/^<script>$/,/^<\/script>$/p' nd75-status.html \
  | sed '1d;$d' | node --check -
bash -n set_state.sh
python3 -m py_compile set_state.py state_server.py
python3 -m json.tool state.json
```

Final acceptance still requires one real push on the wired keyboard.
