# Working run recipe

[Русская версия](usage.ru.md)

← [Table of contents](../README.md)

The proven recipe of the S160/S167 research series (November 2026; sources —
[S167-STATUS.md](archive/project/S167-STATUS.md) and previously recorded facts
of 2026-12-03/04). The scripts are copies in [tools/](../tools); the working
originals live in the working kit (the paths are in "Provenance" at the end).

## Before launching: three hard rules

1. **One QEMU instance at a time.** The model reserves a lot of RAM; two
   instances with Ghidra exhausted memory — a host error, not a firmware
   failure. Machine load spoils timing. `emu_watch.py` itself refuses
   (`REFUSED`) if it sees a running `qemu-system-arm.exe`.
2. **Session directory on local disk.** `emu_watch.py` sets `Z50_SESSION_DIR`
   under `%LOCALAPPDATA%\Temp\...`; on a network drive the frame file is
   rewritten every 100 ms and `OSError 22` happens.
3. **Tell the two `qemu-system-arm.exe` processes apart.** The kernel-build VM
   QEMU uses the same name (the [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md)
   repository). Look at the command line: the emulator has Z50 machine
   arguments and the EG firmware path; the kernel VM has kernel/initrd/DTB.
   **Never kill `qemu-system-arm.exe` by process name.**

## Boot health check (boot_health.py)

Minimal run up to power state 4 (all three notifications cleared):

```powershell
python -I -B -X utf8 tools/boot_health.py `
    --firmware <EG1630WO.BIN> `
    --seconds 90 --lens-ack --calibration-nor --paired-tg `
    --sd-image <sd-lab.img> `
    --output <local dir>/boot-health.json
```

| Flag | What it does | Source |
|---|---|---|
| `--lens-ack` | Experimental MCU channel 0x0d reply (command 1/2 shape from a camera snapshot; no lens data) | S159 |
| `--calibration-nor` | Supplies NOR partition `0x3b` (calibration version 0x23), hashes checked | S160 |
| `--paired-tg` | Paired TG events (IRQ 87) — clears notification 8 (sensor setup timeout); does NOT set pixel timing | S167 |
| `--sd-image` | A card with disposable writes (`snapshot=on`) | — |
| `--virtual-seconds N` | Observe N **virtual** guest seconds (independent of host load, S163) | — |
| `--no-orientation-model` | Disable the experimental orientation-sensor model (MMA8452Q-compatible) | S159 |

Interpretation: exit code 1 with `outcome=boot_incomplete` is a **correct**
result of the current model (which milestones are unmet is in the JSON,
the `unmet`/`milestones` fields). An execution error is reported separately as
`emulation_error`. Passing all milestones does not prove menus, LV or MOV
recording.

## Watching the screen (emu_watch.py)

The working driver of the latest series: lens-ack + NOR + paired TG + card
`snapshot=on`, captures LCD frames into a video (PPM → MP4 via the
`emurec.py` recorder).

```powershell
python -I -B -X utf8 tools/emu_watch.py --seconds 120 --out-mp4 <local path>\watch.mp4
```

- Session: `run_to(0x10035708)` — the same checkpoint as `boot_health.py`.
- The frames are the **screen** (720×480: firmware OSD + live view inset), not
  the video pipeline; the report says so honestly
  (`recording_verified=false`, `live_view_verified=false`).
- A key through the native MCU path: `--key rec@60` (press REC 60 s after the
  checkpoint; `z50_input.live_key`).
- The `emurec.py --watch` recorder writes MP4 in segments; **never kill the
  recorder** — an unclosed MP4 has no moov atom.

A sample screen frame (run S161b; this is a scanout-model frame, not the video
pipeline: the firmware in M mode, REC crossed out, the `[—m—s]` card
indicator, no live image):

![Emulator screen in run S161b: firmware OSD, REC crossed out, no live image](../images/boot-health-s161b-screen.png)

The screen without the error dialog: stock C2.60 with a synthetic test chart on the RAW
sensor ingress (`--sensor-image`, 2026-12-06) — a live-view-style OSD is drawn, the card
indicator shows the remaining recording time (01m31s), but the live image area is black:
the model gives no picture from the sensor (`live_view_verified=false`) `[QEMU]`. The frame
is mirrored back (the raw frame of these runs is mirrored left-to-right):

![Emulator screen: live-view-style overlay without the error dialog, the live image area black](../images/boot-sensor-lv-overlay.png)

### The `Z50_LCD_SCANOUT_TEST` flag — attention

A previously recorded project rule (2026-12-03): **do not set
`Z50_LCD_SCANOUT_TEST`**. The actual behaviour of the current `emu_watch.py`:
the flag is enabled **by default** (the line
`device_env['Z50_LCD_SCANOUT_TEST'] = '1'`), because without it the scanout
model does not write `gui-latest.ppm`. The `--no-scanout` option disables the
flag: screen frames are then not written, while the report and the state
snapshots still are. Conclusion: to comply with the rule, run
`emu_watch.py --no-scanout`, or run `emu_watch.py` deliberately, understanding
that the hypothesis flag is enabled. The script behaviour was not changed; the
flag models the screen presentation (display.c:3382 — without it the frame
write exits immediately).

## Keys and menus

- Keys are delivered through the native MCU model (`z50_input.py`), but **menus
  do not open in QEMU** — the firmware sits in an error state (the same state
  in which REC is rejected). The cause was found neither in the repos nor on
  the web (audit E1–E4; step 0 of the plan is to clear the error state).

  ![Emulator screen: the error dialog and the Err indicator — the state in which menus do not open](../images/boot-error-dialog.png)

  *The error state after the boot of stock C2.60 (2026-12-06): the "Error. Turn camera
  off and then on again." dialog, REC crossed out, "Err" at the bottom. A scanout-model
  frame, mirrored back (the raw frame is mirrored left-to-right) `[QEMU]`.*
- Pressing REC at power state 4: the forbid mask before/after is `0x4000` —
  **matches the camera**; recording still does not start (crossed-out REC,
  `[--m--s]`, "Err" at the bottom). The `rec_ui_probe.py` probe lives in the
  working kit (a document not included in this repository, see "Provenance").

## What to read in a report

Every run saves a JSON with: firmware/QEMU hashes, device and env inputs, the
sample timeline (power, pending_mask, setup_state, lcd) and an honest
`outcome`. Samples — in [reports/](../reports/README.md) of this repo
(S158 → S159 → S160 → S167: power 0 → 1 → 1 → 4). How these runs relate to
the sessions S157–S167 — the chronicle in
[history.md](history.md); the runs with the real-MCU bridge
(`Z50_EXMCU_BRIDGE`, the `-s164` build) and their logs are dissected in
[exmcu-cosim.md](exmcu-cosim.md).

## Provenance

- workspace: [`emulator/emulator`](../workspace-2026-12-16/emulator/) — the working originals of the harness (`boot_health.py`, `session_z50.py`, …).
- workspace: [`isledovania/2026-11-24-socionext-lcd/a2-emulator/src`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a2-emulator/src) — the working original of `emu_watch.py`.
- workspace: [`isledovania/2026-11-24-socionext-lcd/main/emu-video`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/main/emu-video) — the `emurec.py` recorder.
- workspace: [`emulator/emulator/rec_ui_probe.py`](../workspace-2026-12-16/emulator/rec_ui_probe.py) — the REC/menu probe (not copied into the repository).
- workspace: [`линукс/run-qemu.ps1`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/run-qemu.ps1) — the kernel qemu-VM script (z50-linux).
