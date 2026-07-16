# ND75 Claude Status Screen — Design

**Goal:** Use the Chilkey ND75's 135×240 LCD as a Claude Code agent status display —
state + current task — usable both at home (automated) and at work (no install allowed).

## Constraints

- ND75 firmware is proprietary (no QMK). Screen accepts image uploads over a reverse-engineered
  WebHID/HID protocol (see `reference/protocol.md`). Wired USB-C required.
- Every upload is a **flash write** — no live-framebuffer path exists. Writes happen only on
  state transitions, debounced ≥30 s, never on a timer.
- Work machine: no pip/npm/admin. Home: Claude Code runs in WSL; keyboard is on the Windows host.

## Architecture — one protocol, two thin clients

```
reference/protocol.md          ← single source of truth (portable "details")
nd75-status.html               ← client 1: self-contained WebHID page (work + home testing)
cli/ (Python, hidapi, later)   ← client 2: Windows-side CLI, called by Claude Code hooks from WSL
```

### Client 1 — `nd75-status.html` (built first, validates protocol)

Single self-contained HTML file, no external resources. Runs in Chrome/Edge via WebHID
(file:// or localhost). Features:
- Connect button (WebHID picker; auto-reconnects via `getDevices()` on revisit)
- Status buttons: Working / Waiting for input / Done / Custom text → renders a 135×240
  status card on canvas (state color, icon, wrapped task text, timestamp) → pushes to screen
- Rotation setting (0/90/180/270, persisted in localStorage) in case panel orientation differs
- Image-file upload for arbitrary pictures (fit-to-screen)
- Debounce guard (30 s min between pushes) + verbose protocol log panel for debugging

### Client 2 — Python CLI + Claude Code hooks (after client 1 validates)

`nd75 status <state> [task]` on Windows (hidapi). Claude Code hooks in WSL call it via
Windows interop. Packaged with PyInstaller if needed elsewhere. Transition-only writes.

## Error handling

- ACK timeout (30 s) aborts upload with visible error; safe to retry (transfer is
  restarted from the 04 72 command, keyboard discards partial data on new start)
- Wrong/missing device → clear message; work-Chrome-blocks-WebHID fallback = PyInstaller exe

## Testing

Protocol validation is empirical: push a card, confirm it renders correctly (orientation,
colors). RGB565-LE already confirmed from the configurator source, so first push should be close.
