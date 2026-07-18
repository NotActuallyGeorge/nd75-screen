# ND75 Agent Status Screen

A self-contained WebHID page that uses the Chilkey ND75 keyboard's 135x240
LCD as a Claude Code or Codex status display.

The keyboard must be connected over wired USB-C. Screen uploads do not work
over Bluetooth or 2.4 GHz.

## Current Behavior

| State | Display | Frames | Typical upload |
| --- | --- | ---: | ---: |
| Working/activity | Static task, recent tools, and agent progress | 1 | about 3-5 seconds |
| Working/quiet 30s | Three-frame spinner with cycling dots | 3 | about 8-14 seconds |
| Waiting | Static `NEEDS YOU` prompt | 1 | about 3-5 seconds |
| Done | Static completion screen | 1 | about 3-5 seconds |
| Bored | Two-frame idle cursor | 2 | about 5-10 seconds |

Working normally uses one static frame containing the submitted task, the four
most recent main-agent tool calls, running/completed markers, and agent counts.
Hook events are recorded immediately, while physical screen changes are
coalesced behind a 15-second flash guard. This cuts a normal Working update from
48 chunks to 16.

If the turn has no active tool and no meaningful event for 30 seconds, Auto
mode changes once to the three-frame thinking animation. Claude keeps the
orange burst and one stable spinner verb per GIF, including `Booping`,
`Percolating`, `Pondering`, `Sauteing`, and `Vibing`; only its dots and burst
advance. Codex gets the green six-loop knot with a moving highlight and a
`CODEX...` title. A later tool event returns to the static activity card at the
next safe flash slot. Auto mode selects the correct provider look from hook
metadata; the Agent menu allows manual previewing.

The active agent's submitted prompt is used as the task. It is collapsed to one
line, shortened cleanly to 96 characters, and preserved when the state changes
from Working to Waiting. Activity is stored separately, so tool calls no longer
replace the task text.

## Files

- `nd75-status.html`: standalone Chrome/Edge WebHID application.
- `set_state.sh`: small hook-compatible Bash entry point.
- `set_state.py`: validates states, reads Claude or Codex hook JSON, and atomically
  writes `state.json`.
- `codex-hooks.json`: ready-to-install user-level Codex lifecycle hooks.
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

## Automatic Codex Mode

Codex and Claude can be enabled at the same time. They write through the same
local bridge; the most recently submitted main-agent prompt owns the screen.
Session IDs prevent a stale completion from one agent from replacing another
agent that is still active.

Start the bridge:

```bash
cd ~/nd75-screen
chmod +x set_state.sh set_state.py
nohup python3 state_server.py >/tmp/nd75-state-server.log 2>&1 &
curl -fsS http://127.0.0.1:8765/state.json
```

If `~/.codex/hooks.json` does not exist, copy the supplied configuration:

```bash
cp ~/nd75-screen/codex-hooks.json ~/.codex/hooks.json
```

If that file already exists, merge the supplied `hooks` entries into it; do
not replace unrelated hooks. The template assumes this project is located at
`~/nd75-screen`. Adjust its commands if the directory is elsewhere.

Restart Codex, run `/hooks`, review the new definitions, and trust them. Codex
will skip new or changed user hooks until they are trusted. Leave `async` out of
Codex hook definitions: Codex currently parses but skips asynchronous command
hooks. See the [official Codex hooks reference](https://developers.openai.com/codex/hooks).

Codex events map to the screen as follows:

- UserPromptSubmit sets Working, identifies Codex, and displays the submitted
  prompt on a one-frame activity card.
- PreToolUse adds an active row; PostToolUse checks it off and also changes
  NEEDS YOU back to Working after an approved tool finishes.
- PermissionRequest sets NEEDS YOU and displays the approval description.
- SubagentStart/SubagentStop update the agent progress footer.
- Stop sets Done and displays the start of `last_assistant_message`.
- Codex has no SessionEnd hook; an unchanged Done/NEEDS YOU card ages into
  Bored after 20 minutes through `state_server.py`.

Codex lifecycle hooks do not yet intercept every unified shell or built-in web
tool call. The prompt, approval, subagent, and completion transitions still
work; only some intermediate activity rows may be skipped.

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
    "PostToolUse": [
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
    "SubagentStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/nd75-screen/set_state.sh agent_start",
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
polls `http://localhost:8765/state.json` every five seconds and uploads only
when visible card content or the 30-second quiet mode changes.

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

Lifecycle events make the Working card a compact activity dashboard:

- `set_state.sh activity` records up to four main-agent rows such as
  `READ set_state.py`, `EDIT nd75-status.html`, `RUN tests`, and `WEB lookup`.
  PreToolUse marks a row active; PostToolUse changes it to completed. If a
  Claude installation has only PreToolUse configured, the next tool start
  safely completes the previous row.
- Hook events update `state.json` immediately. The page coalesces whatever is
  visible behind a 15-second minimum between physical uploads, so rapid tool
  calls become one current snapshot instead of several stale animations.
- A running tool keeps the static card visible. Once no tool is active and no
  tool/agent event has arrived for 30 seconds, the next poll switches to the
  provider's thinking GIF. A new event switches back at the next safe slot.
- Tool calls made inside subagents carry `agent_id` and are represented by the
  agent footer rather than consuming activity rows. Bookkeeping tools such as
  TodoWrite and TaskUpdate never touch the screen.
- On Stop/Notification the original prompt remains available, so NEEDS YOU
  shows the request the agent wants input on, not the last tool used.

## Hook Data Handling

Claude and Codex command hooks provide JSON on standard input. `set_state.py`
supports current `prompt` and older Claude `user_prompt` fields. For Done,
Codex's stable `last_assistant_message` field is preferred; Claude retains the
transcript fallback. The writer also records `provider`, structured activity
rows, quiet-time timestamps, and agent counts so the browser can choose the
correct static card or Claude/Codex thinking animation.

The handler:

- ignores subagent events so they cannot replace the main task;
- ignores recursive Stop-hook events;
- ignores late activity/completion events from a different active session;
- validates the state name;
- uses proper JSON serialization instead of string concatenation;
- serializes concurrent Claude/Codex hooks and atomically replaces `state.json`;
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
| 3 | 48 | about 11 seconds |
| 6 | 95 | about 21 seconds |

Real hardware varies because flash ACKs take roughly 160-300 ms each.

Imported GIFs are sampled across their complete timeline to at most six upload
frames. This preserves the overall motion better than taking only the first
frames while capping worst-case transfer time.

## Flash Safety

Every screen upload writes persistent keyboard flash. The page therefore:

- uploads only when visible card content or display mode changes;
- enforces a 15-second minimum between successful pushes;
- allows at most one static-to-animation transition for each quiet period;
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

Submit a new Claude or Codex prompt. UserPromptSubmit supplies the new task;
later state events deliberately preserve it. The 15-second flash guard can
delay the physical display update even when `state.json` is already current.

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
