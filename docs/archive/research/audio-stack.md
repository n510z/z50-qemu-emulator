# Audio in the Nikon Z50 C2.60: what has been found (2026-11-12, updated 2026-11-13)

[Русская версия](audio-stack.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\AUDIO-STACK-RU.md.

Tags (the tags of the original are given in Latin form): [CAM] — verified on the camera (state read over USB, reports/s141); [STATIC] — statics: read from the image/decompiled code; [QEMU] — executed in QEMU (reports/s142/audio-message-probe.json); [UNI] — Unicorn model written from the decompiled code (not the camera); [UNKNOWN] — not verified on the camera.
**Read starting from §7:** sections 3 and 6 were written before the full analysis and are partly
wrong (corrections in §7).

Goal: output our own sound (PCM) to the camera speaker from an NKA application (a NES emulator).
Status: **statics only** — the decompiled code has been read, nothing was executed either in the
emulator or on the camera. QEMU has no audio path, so verification is only possible on the camera.

## 1. Layers

| Layer | Message identifiers | Where the code is | What it does |
|---|---|---|---|
| AudioApplication | `0x0418xxxx` | `0x10072000…0x10075000`, `0x101c84ee` (analysis) | interface sounds, audio recording in video, "memo" |
| CSoundService | `0x4314xxxx` | `0x10173b80…0x10174900` | wrapper: microphone recording, levels, playback |
| **BAudioService** | `0x420401xx` | `0x100db000…0x100de000`, analysis of `0x100dd2dc` | the general audio driver: recording, playback, signal |
| I2S/DMA interface | `0x420407xx` | dispatch `0x100daeba` | stream of samples |
| codec chip | `0x420409xx` | dispatch `0x100dba7c` | paths, volume |

Service identifiers are taken from the name table (`BAudioService` = 4 in group 0x42,
`CSoundService` = 0x14 in group 0x43). In the automatic annotation of the tree these functions are
wrongly assigned to `drivers/tg`, `services/clock`, `lib`.

A message is the structure `T_MSG` + `{+0xc callback, +0x10 code, +0x14 parameters, +0x18 context}`;
sending to BAudioService: `0x100dbc02(msg)`.

## 2. The stock "beep" is no good for music

`AudioApplicationServiceBeep.c`: the table `0x112fca60` — entries `{duration ms, flag, number}`;
the setting `0x4204010f` takes three bytes: enabled, volume, pitch. There are two pitches (the menu
item "high/low"). This is a tone generator, not a sample player.

## 3. PCM playback in BAudioService (from the analysis of `0x100dd2dc`)

| Code | Handler | Meaning (derived from the code) |
|---|---|---|
| `0x42040104` | `0x100dd95e` | format: frequency (table `0x10645f41`), bit depth, channels |
| `0x4204010b` | `0x100dcd56` | codec path selection (4 bytes via table `0x10645f38…3e`) |
| `0x42040102` | `0x100dd162` | gains/volumes |
| `0x4204010e` | `0x100dd83c` | playback buffer parameters: 9 words → `0xc1d497fc…0xc1d49814`; `[1]` size, `[5]` buffer, `[6]` callback |
| `0x4204010c` | `0x100dd8d2` | open playback: mode 0/2 → format 5; calls `0x100ddb0a` (lower-layer setup; requires `0x…10e` to have been sent earlier) |
| `0x4204010d` | — | start (`0x100dbece(1)` → `0x42040703`) |
| `0x42040112` | — | event "block played": calls the callback from `[6]` with three words |
| `0x42040115` | `0x100dd818` | stop event |
| `0x42040123` | — | stop (`0x100dbece(0)`, `0x42040705`) |

Recording is arranged as a mirror (`0x…105`, `0x…109`, `0x…107`, `0x…111/113`, `0x…114`); video
recording uses it — it is known to work on the camera, which makes it a reference for cross-checking
structures.

Driver state in RAM: `0xc1808b44…0xc1808b90` (mode, format indexes, flags "recording in progress"
`…b51`, "playback in progress" `…b52`, callbacks), buffer parameters `0xc1d497dc…0xc1d49814`.
They can be read over USB while a clip with sound plays back normally.

## 4. What is not known

- the exact fields of the `0x4204010e` structure (`[0]`, `[2]`, `[4]`) and the buffer requirements
  (DMA-capable memory, multiple-of size, ring or one-shot blocks);
- which paths and volumes turn the speaker on (`0x4204010b`, `0x42040102`) — the easiest way is to
  capture the values from RAM during normal playback;
- whether playback is possible in shooting mode: in video mode the recording path is occupied by the
  microphone (level indicator);
- frequency limitations (for the NES, 22–32 kHz mono is enough).

## 5. Plan

1. Finish reading the lower layer (`0x100dbe54`, `0x100dbdfe`, the `0x420407xx` handlers) — the
   buffer contract.
2. Over USB, capture `0xc1808b44…b90` and `0xc1d497dc…814` while a clip with sound plays on the
   camera: ready-made working values of format, paths, sizes.
3. A trial application (a file on the card, no reflashing): a 440 Hz tone for 1 s, each step writes
   its result code to a file on the card. Risk: silence or a hang until the battery is removed.
4. The NES sound processor in the core (`nes_core.c`): two square waves, triangle, noise; verified
   on a PC by writing to WAV. Connection to the output after step 3.

## 6. Camera 2026-11-12: capturing the state over USB (read-only)

Tools: `tools/z50_usb/s141_audio_state.py`, `s141_unlock.py`, analysis in
`tools/z50_usb/s141_diff.py`.
Data: `reports/s141/audio-idle`, `reports/s141/audio-playback-2` (318 snapshots over 132 s; at
second 132 the connection dropped, HRESULT 0x8007001F — cause not determined).

The Play button is locked while USB is connected. It unlocks after the sequence
`D1F0=1 → 9201 → 920A → 920B → 9202` (`s141_unlock.py`) **[CAM]**.

**Correction to section 3.** The camera plays a clip NOT via `0x4204010c/0d/0e` but via the same
stream as the microphone: `0x42040105` (open) → `0x42040109` (buffer) → `0x42040107` (start). The
direction is set by the first word of the buffer parameters:

| | `[0]` | `[1]` size | `[3]` | `[4]` | `[5]` buffer | `[6]` callback |
|---|---|---|---|---|---|---|
| shooting mode (microphone, level indicator) | 5 | 0x17760 | 0x5dd8 | 1 | `0xc9a80200` | `0x101744af` |
| clip playback | 4 | 0x17760 | 0x5dd8 | 1 | `0xf4575c00` | `0x100e5dcb` |

0x17760 = 96,096 bytes = 24,024 samples × 2 channels × 16 bits (half a second at ~48 kHz).
The parameters live in `0xc1d497dc…0xc1d497f8`; word `[3]` is computed by the driver itself.

During playback: status byte `0xc1808b51` = 3, `0xc1808b64` = 1; word `0xc1808b3c` = `00VVVV05`,
where VV is the playback volume (it changed 0x0f…0x1e together with the adjustment);
the same values in `0xc1d49760/68/78` and in the path records `0xc1f8c634/3c/44`.

**The client is the clip player**, calls to CSoundService (`core/runtime 0x100e5a3a…0x100e5ebe`):

| Message | Handler | Parameters |
|---|---|---|
| `0x43140014` | `0x100e5bf8` | format: 4 bytes (0..3, 0..6, 0..2, 0..2) |
| `0x43140015` | `0x100e5c54` | open: index byte, `+4` client callback |
| `0x43140017` | `0x100e5ce6` | volume/paths: 0x20 bytes |
| `0x4314001a` | `0x100e5dd8` | buffer: `{buffer, size, 4, 0, 1}` |
| `0x43140016` | `0x100e5c9c` | start |
| `0x4314001b` | (event) | "block played", 4 words from the driver |

**Consequence for the application.** In shooting mode this stream is occupied by the microphone.
Either stop it and open it for output, or use the second stream (`0x4204010c/0d/0e`, messages
`0x43140028…2c`), whose purpose has not been determined.

**Still not known:** what the 4 words of the `0x4314001b` event mean and how much of the buffer
must be refilled on it; how to stop the microphone stream and restore it after exiting.

## 7. Full analysis and the S142 build (2026-11-13)

### 7.1 Corrections to sections 3 and 6

- `0x42040103` is the **output** format (handler `0x100dd9bc`): bytes
  `{frequency, bit depth, channels, 0}` into `0xc1808b4b/4c/4d/50`, state 2. `0x42040104` is the
  **microphone** format (`0x100dd95e`), state 4.
- `0x42040105` is **open and start output** (`0x100dd912`): registers the stream callbacks, sets up
  the ring (`0x42040708`), opens codec path 5 (speaker), starts DMA (`0x42040702`), state 3.
  `0x42040106` is the same for the microphone (`0x100dcfa6`), state 5.
- `0x42040107` is **stopping output**, not start. `0x42040108` is stopping the microphone. After
  both, state 1.
- Every command is checked against the table `0x106330f8 + state×0x2c` **[STATIC]**, read from the
  image:

| State | Allowed |
|---|---|
| 1 (free) | 0x103, 0x104 |
| 2 (output format set) | 0x102, 0x105, 0x107 |
| 3 (output running) | 0x102, 0x107 |
| 4 (microphone format set) | 0x101, 0x102, 0x106, 0x108 |
| 5 (microphone running) | 0x101, 0x102, 0x108 |

- Status byte `0xc1808b51`. In video mode it is 5, in view mode 1, during clip playback
  1 → 2 → 3 → 1 **[CAM]** (`reports/s141`).
- Parameters of `0x42040109` (ring): `[0]` number of blocks, `[1]` bytes per block, `[2]` starting
  block, `[4]` 1 = wrap around, `[5]` memory, `[6]` "block finished", `[7]` "error"; `[3]` is
  computed by the driver itself. The camera player: 4 blocks of 0x17760 bytes each (24,024 stereo
  samples, 0.5 s) **[CAM]**.
- "Block finished": the DMA driver calls the stream function, which sends `0x42040110`; the
  dispatcher calls the client `(block address, —, block number, 0)`. DMA reads the memory at the
  moment of playback; the next two blocks are queued in advance by addresses only **[STATIC]**.
- Volume `0x42040102` (16 bytes): `[0]` path set 0, `[4]` speaker on, `[8]` volume; the camera
  player sends `{0; 1,0,0,0; V,0,V,V}`, V = 15…30 **[CAM]**.
- Format of the camera player: `{5, 1, 5, 0}` = 48 kHz, 16 bits, stereo **[CAM]**.

### 7.2 What `tools/nka/z50_audio.h` does

In video mode the only stream is occupied by the microphone (level indicator). The application
repeats what the camera itself does when Play is pressed and when returning to shooting:

```
start: save from RAM everything about the microphone → 0x108 → wait for state 1
       → 0x103 {5,1,5,0} → 0x102 volume → 0x109 ring 4×0x17760 → 0x105 → state 3
stop:  0x107 → wait for state 1
       → 0x104 (format and level-meter callback from memory) → 0x109 (microphone ring)
       → 0x101 (microphone gains) → 0x106 → state 5
```

- Messages are sent to the driver queue `0x100dbc02`; the reply is a call of our function from the
  driver task.
- For `0x107` and `0x108` the callback is not passed (the driver keeps its pointer even after the
  application exits); completion is seen from the status byte.
- After a refusal or driver silence (2 s) nothing more is sent; the game runs without sound.
- If the stream is occupied by something other than the microphone (state not 1, 4, 5), the
  application does not touch it.
- Samples are written into the ring 60 ms ahead of the playback position. The position is the
  number of the last finished block plus the time on the core clock.
- Application volume 0…10 → 0…30 codec units; NES samples are multiplied by 3 with clamping.

### 7.3 Evidence

| What | Class |
|---|---|
| Format, ring, volume values; state sequence of the player and the microphone | [CAM] reading over USB, [`reports/s141`](../../../workspace-2026-12-16/reports/s141/) |
| Queue address, message layout, reply `(code, context)`, refusal per the state table | [QEMU] [`reports/s142/audio-message-probe.json`](../../../workspace-2026-12-16/reports/s142/audio-message-probe.json): in state 1 the driver answered `0x102` and `0x105` within 1 and 3 ms, result word of `0x105` = 0 |
| Our command order, returning the driver memory to its original state, a ring without gaps, a 440 Hz tone at the output | [UNI] driver model in [`emulator/test_apps_s142.py`](../../../workspace-2026-12-16/emulator/test_apps_s142.py) (the model was written from the decompiled code — this is not the camera) |
| Sound from the speaker; stopping and restoring the microphone with commands outside the stock client; DMA from `malloc` memory | **[UNKNOWN] not verified on the camera** |

What the first run risks: silence; no sound in video recording until the mode is changed (if the
microphone has not been restored); a hang of the sound task (then switching the camera off may
require removing the battery). CSoundService meanwhile believes the microphone worked the whole
time (we do not change its state). The log `A:\NESLOG.TXT` shows at which step it stopped: the line
`SOUND STEP:STATE`; a successful run and exit from video mode —
`0:5 8:1 3:2 2:2 9:2 5:3 7:1 4:4 9:4 1:4 6:5`.

## 8. Gamepad: what is possible (2026-11-13, statics only)

- **USB.** The camera connector works only as a device (PTP/MTP). The image has no USB host stack
  (no hub, HID, or host-controller strings), and the camera does not supply power to the connector.
  A wired gamepad is also a device. It cannot be connected.
- **Bluetooth.** The stack (in the image of the communication processor, area `0x11a0…`) contains
  L2CAP, SDP, RFCOMM and GATT — client and server (`CAM_GATTC_DISCOVER_SERVICE`,
  `CAM_GATTC_NOTIFY_UPDATE`, "LE Discover peripheral"). There is no HID profile in it. The 8BitDo
  Pro 2, as far as I know (from memory, not verified), works over classic Bluetooth HID (Switch,
  X-input, D-input, macOS modes), not over BLE. It needs its own HID host on top of L2CAP:
  discovery, pairing, two channels (control and interrupt), report parsing. Whether the main
  processor has access to "raw" L2CAP via the `CAM_*` commands is not known.
- Summary: there is no gamepad in S142. This is a separate investigation (the protocol between the
  processors, the `CAM_*` commands), with verification only on the camera; the result is not
  guaranteed.
