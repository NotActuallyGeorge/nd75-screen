# Chilkey ND75 Screen Protocol (reverse-engineered from nd75.chilkey.com)

Source: `reference/nd75_bundle.js` (configurator bundle `/assets/index-B9pz2FVL.js`, fetched 2026-07-16).
The official configurator is a WebHID app — everything below was lifted from its JavaScript.

## Device

- USB VID `0x36B5` (14005), PID `0x2BA7` (11175)
- Two HID interfaces used:
  - **Control** — usagePage `0xFF13` (65299), usage 97. 64-byte **feature reports** (report ID 0), commands `[0x04, cmd, ...]`
  - **Screen ("device3")** — usagePage `0xFF68` (65384), usage 97. 4096-byte **output reports** (report ID 0) for bulk image data; sends input-report ACKs
- Upload requires wired USB (configurator is WebHID; screen upload not available over 2.4G/BT)

## Screen

- 135 (w) × 240 (h) portrait TFT
- Max 60 frames per animation (`b.length > 60` → error in configurator), 5 MB source GIF cap
- Uploaded image persists across power cycles ⇒ writes go to flash. **No RAM/live-framebuffer command found in the configurator** — treat every upload as a flash write.

## Connect sequence (REQUIRED before uploads — captured 2026-07-16 from a working official upload)

After opening both interfaces, on **control**:
1. `04 18` → recv (ack `04 18 00 01`)
2. `04 10` with byte[8]=9 → recv (~10 ms)
3. ~100 ms pause, `04 18` → recv, `04 26` byte[8]=9 → recv
4. `04 05` byte[8]=2 → recv, recv **again** (second read = device info; fw version at bytes [8],[9])
5. `04 02` (end transaction, no read)
6. **`04 f0` → recv** — arms the screen interface for bulk transfer.
   **Without 04 f0 the firmware watchdog-resets (brief USB disconnect) on the first 4096-byte chunk.**

A correct upload causes **no disconnect at all** (verified: 16 chunks, 16 ACKs, ~160–300 ms per
chunk ACK — flash-write pacing — ~3 s total for a single frame). Screen-interface ACK payload is
`01 5a 02 00...` (64 B input report). Final `04 02` end command is acked `04 02 00 01`.

## Upload sequence (image/GIF)

1. Encode each frame: canvas `getImageData` (RGBA) → **RGB565 little-endian** (confirmed from
   encoder at bundle offset ~1794005): `v = (r>>3)<<11 | (g>>2)<<5 | b>>3`, emit low byte then
   high byte. 135×240×2 = 64,800 bytes per frame. Alpha ignored.
2. Build payload as `ceil((frameBytes*frameCount + 256) / 4096)` chunks of 4096 bytes:
   - Bytes 0–255 of chunk 0 = header: `[0]` = frame count, `[1..count]` = per-frame delay
     in **2 ms ticks**, rest `0xFF`. The official configurator converts a GIF delay from
     centiseconds with `delay * 10 / 2`; the one-byte maximum is therefore about 510 ms/frame.
   - Frames packed back-to-back starting at offset 256, padded with `0xFF` at the end
3. On **control** interface, **begin-transaction first**: `sendFeatureReport(0, [0x04, 0x18, 0...])`,
   sleep 5 ms, `receiveFeatureReport(0)`. **Skipping 04 18 makes the firmware watchdog-reset**
   (brief USB disconnect, upload discarded). Every configurator transaction (get0410, get0426,
   set0472) opens with 04 18.
   Then: `sendFeatureReport(0, [0x04, 0x72, 0x02, 0,0,0,0,0, lenLo, lenHi, ...])`
   where `len` = chunk count (16-bit, byte 8 = low, byte 9 = high), sleep 5 ms,
   `receiveFeatureReport` for status. 5 ms sleeps between every control-interface step.
4. On **screen** interface: `sendReport(0, chunk[0])`, then on each input-report ACK send the next chunk.
5. After last chunk ACK: on **control** interface `sendFeatureReport(0, [0x04, 0x02, ...])` = end-of-transfer.
   Configurator also calls `get0405`/`hid0402` housekeeping around transfers.

## Other control commands seen (unmapped)

`0x04` + second byte: `0x02` (end/status), `0x05`, `0x10..0x13` (16–19), `0x15` (21), `0x18` (24, frequent — likely RGB), `0x19` (25), `0x26`/`0x27` (38/39), `0x28` (40), `0xF0` (240). Init reads: `get0410`, `get0426`, `get0405`.

## Flash-wear policy (design decision)

Only write when visible card content or display mode changes, debounced ≥15 s
page-side. Hook events may update the local JSON immediately; the browser
coalesces them into the newest one-frame activity snapshot. A Working turn may
make one additional three-frame write after 30 seconds without an active tool
or other meaningful event. Never repeatedly poll-refresh an unchanged card.
