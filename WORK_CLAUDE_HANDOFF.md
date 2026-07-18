# ND75 Work Claude Handoff

Use this document to set up the owner's Chilkey ND75 status display on the work
computer without importing personal Claude configuration or credentials.

## Paste This Into Claude At Work

```text
Set up the attached ND75 Claude Status Screen kit.

Read README.md and reference/protocol.md before changing anything. First detect
whether this machine is native Windows, WSL/Linux, or locked down by company
policy. Use the standalone nd75-status.html manual setup first. Do not install
packages or request admin access unless I explicitly approve it.

The HID initialization and ACK-paced transfer sequence are hardware-validated.
Do not simplify, parallelize, or reorder that protocol. Do not remove the
15-second flash guard because every upload writes keyboard flash.

If Bash and Python 3 are already available in WSL/Linux, configure the optional
state_server.py + set_state.sh automation and merge only the supplied hooks into
my existing Claude settings. Never overwrite the whole settings file.

Do not copy or request personal credentials, Claude session history, home Praxis
files, or unrelated settings. Report exactly what mode is available, test the
localhost state endpoint, and stop before the first physical keyboard write so
I can approve it.
```

## Included Files

- `nd75-status.html`: required manual application.
- `README.md`: complete behavior, setup, and troubleshooting reference.
- `reference/protocol.md`: byte-level hardware protocol.
- `set_state.sh` and `set_state.py`: optional WSL/Linux Claude/Codex hooks.
- `codex-hooks.json`: optional Codex lifecycle-hook configuration; it can run
  alongside the Claude settings without replacing them.
- `state_server.py`: optional localhost bridge for Auto mode.

The kit intentionally excludes:

- `.git`;
- `state.json`;
- the 1.8 MB official configurator bundle;
- personal Claude settings and credentials;
- transcripts, memory, and the Praxis directory.

## Fastest Work Setup

This path needs no package installation.

1. Save `nd75-status.html` in a user-writable folder.
2. Connect the keyboard over wired USB-C.
3. Close the official ND75 configurator.
4. Open the HTML file in Chrome or Edge.
5. Click **Connect keyboard** and approve the ND75 device.
6. Keep **Auto** disabled.
7. Enter a generic task and press a state button.

Expected first transfer:

- Working/activity: one frame, roughly 3-5 seconds;
- Working after 30 quiet seconds: three frames, roughly 8-14 seconds;
- Waiting/Done: one frame, roughly 3-5 seconds.

The keyboard remains usable during a screen upload.

## Optional Automated Setup

Only use this path when Claude Code runs in WSL/Linux and Python 3 is already
installed. The automation is not yet proven as a native Windows PowerShell
setup.

Place the extracted directory at:

```text
~/nd75-screen
```

Start and verify the bridge:

```bash
cd ~/nd75-screen
chmod +x set_state.sh set_state.py
nohup python3 state_server.py >/tmp/nd75-state-server.log 2>&1 &

printf '%s' \
  '{"hook_event_name":"UserPromptSubmit","prompt":"ND75 work setup test"}' \
  | bash ./set_state.sh working

curl -fsS http://127.0.0.1:8765/state.json
```

Expected JSON:

```json
{"state": "working", "task": "ND75 work setup test", "provider": "claude"}
```

The real file also contains internal session and activity bookkeeping fields.

Merge the hook object from README.md into the existing
`~/.claude/settings.json`. Preserve every unrelated key and existing hook.

After restarting or reloading Claude Code:

1. Open `nd75-status.html` in Windows Chrome or Edge.
2. Connect the keyboard.
3. Enable **Auto**.
4. Submit a short Claude prompt.
5. Confirm `state.json` changes to Working with the submitted prompt.
6. Confirm the keyboard first shows a static task/activity card.
7. Let a tool call run and confirm a `READ`, `EDIT`, `RUN`, or similar row
   appears. If the turn then stays quiet for 30 seconds, confirm it changes to
   a three-frame spinner with one stable verb and cycling dots.
8. Wait for Claude's response and confirm the state becomes Done. A permission
   request or question should become `NEEDS YOU` instead.

## Native Windows Limitation

The current automated helper uses Bash plus Python. The standalone HTML works
on native Windows, but automatic hooks should remain disabled unless those
tools are already approved and available.

Do not claim that an `.exe`, PowerShell bridge, or PyInstaller fallback exists.
None has been built or tested.

## Workplace Privacy

The displayed task may be retained in:

- `state.json`;
- browser local storage;
- the keyboard's persistent LCD flash.

Use generic descriptions rather than customer names, credentials, incident
details, or other confidential text. Before leaving, push a generic Bored or
blank Done screen and close the browser page.

The localhost server rejects non-local browser origins, but it is still better
to avoid sensitive task text.

## Acceptance Checklist

- Chrome or Edge exposes `navigator.hid`.
- Keyboard is wired over USB-C.
- Official configurator is closed.
- Manual Working push succeeds.
- Normal Working is a static activity card and transfers in 16 chunks.
- The prompt and up to four recent tool calls remain readable.
- A running tool prevents the thinking GIF from replacing its card.
- After 30 quiet seconds, Working cycles three frames with one, two, and three dots.
- The thinking transfer is 48 chunks, approximately 11 seconds in the UI.
- Waiting is static and transfers in 16 chunks.
- New Claude prompts replace the task line.
- Claude Stop transitions to Done.
- Auto mode does not re-upload an unchanged state.
- The 15-second flash guard remains enabled.

## Do Not Change

- VID `0x36B5`, PID `0x2BA7`.
- Control usage page `0xFF13`.
- Screen usage page `0xFF68`.
- RGB565 little-endian frame encoding.
- 4096-byte chunk size.
- `04 f0` arming.
- `04 18` begin transaction.
- `04 72` ready check.
- one-chunk-per-ACK pacing.
- `04 02` transfer completion.

If a physical test fails, collect the visible protocol log before editing the
transport code.
