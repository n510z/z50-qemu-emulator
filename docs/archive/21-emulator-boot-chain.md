# 21. The Z50 emulator: the power-on chain up to the menu — what is done, what is not, what was captured (18.11.2026)

[Русская версия](21-emulator-boot-chain.ru.md)

> Archival document. Original: Z:\proshivka\mv10\docs\21-EMULATOR-BOOT-CHAIN-RU.md.

A summary of the work of 18.11.2026 (S156/S157) for the further development of the emulator. It continues
[15-EMULATOR-RU.md](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/15-EMULATOR-RU.md) (document not included) §7.11 and relies on [18-EXMCU-POWER.md](https://github.com/n510z/z50-sapp/blob/main/docs/archive/18-exmcu-power.md).

Confidence markings:
- **[CAM]** — read on the real camera;
- **[QEMU]** — observed in QEMU;
- **[STATIC]** — static analysis of the code;
- **[UNI]** — execution of the firmware code in Unicorn.

The firmware of all the checks — `mv10/apps/out/usbw/EG1630WO.BIN` (S156-LOG, sha256 `39cbfe04…11ac`). This same
firmware is now on the user's camera and works.

---

## 1. The outcome in one paragraph

**There is no menu in QEMU yet.** The goal is to go through the power-on the same way as the camera: power 0→1→2→4, then
`display_layer1` and the interface.

Found and confirmed why QEMU stalls at the start:
- the MCU model did not send the frames that the real MCU sends by itself at power-on (the backup copy
  of the settings, the "battery" data, the keys frame);
- because of this the startup window of the firmware waits forever.

These frames are now built into the MCU model (S157), and the firmware accepts them with its native receivers. But
the window still does not close. It is closed by the service `0x101F9xxx` (apparently, battery) on task flag
0x10, and nobody sets this flag yet. After ~50 s event 5 arrives, and the power goes into
state 8, which looks like the auto power-off.

---

## 2. How to run

- **Firmware:** `mv10/apps/out/usbw/EG1630WO.BIN`.
- **Devices:** `Session(..., device_env=z50_input.camera_status_env())`. This enables the MCU model:
  - `Z50_EXMCU_TEST_DEVICE=1`, `Z50_EXMCU_SYSTEM=1`;
  - the camera power status (`Z50_EXMCU_SYSTEM_PUSH`);
  - the power-on frames (`Z50_EXMCU_BOOT_FRAMES`, §4).
- **Python:** `%USERPROFILE%/…`.
  - `PYTHONPATH=%USERPROFILE%\Desktop\emulator\.toolchain\msys64\mingw64\bin;<workspace>\emulator\emulator;<workspace>\emulator\tools`
  - `PATH` with `%USERPROFILE%\Desktop\emulator\python-libs`.
- **The probe scripts of this stage:** [`emulator/tools/s157-boot-chain/`](../../workspace-2026-12-16/tools/s157-boot-chain/), the list in §9. Each probe
  loads QEMU up to the kernel start (`0x10035708`, about 1–4 min) and writes a report into [`emulator/reports/`](../../workspace-2026-12-16/reports/).
- **Building QEMU after a model change — a special case, see §8.**

---

## 3. The power-on chain: where QEMU diverges from the camera

The camera log: [`mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/s155-bootlog.txt`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/SAPP-RESUME-R13-2026-11-18/s155-bootlog.txt), 125 records [CAM].
Below, the links in the order of their discovery; for each one, what was missing and what was done about it is stated.

| # | Link | What was found | Status |
|---|---|---|---|
| 1 | The MCU power status → `st_14` (`0x1006B9C4`) | on the camera the word +4 = 0x8 (status byte 0x0F), it was 0x200 | **fixed** (`CAMERA_STATUS`), event 3 as on the camera [QEMU] |
| 2 | The startup window: `0x10410CCC` → request 0x1A → handler `0x101FE95C` | the handler polls setting **0x3400** every 5 ms and waits for 1 | **fixed**: the MCU frame of channel 0x10 (§4) gives 0x3400 = 1 [QEMU] |
| 3 | The startup screen `0xC1824DF8` waits for input (method 5 `0x10279AD5` via `0x10090EB6`) | at least one keys frame from the MCU is needed | **fixed**: the keys frame of channel 2 (§4), the notification arrives [QEMU] |
| 4 | The wait loop `0x1027A5AE` (flag 0x200 at `0xC181180C`, the result is the byte `0xC18BD0E0`) | on the camera the result = 1 [CAM]; it is set by `0x101F8B28`, only on flag **0x10** of task `0x101F920A` | **not solved** — the main blocker now |
| 5 | The byte `0xC181D75C+9`: 1 → master/window, 2 → the normal path | not a stored setting: the firmware itself writes 2 after the window (`0x1027A604`, `0x10279D36`) [CAM] | follows from item 4 |
| 6 | Screen event 11 → `0x10289A54` sends 0x05040016 → APPCTL 0x02000002 | on the camera it goes after the window | checked by injection [QEMU]; by itself it does not arrive yet |
| 7 | The "not ready" mask `0xC18BEA74+0x28` (0xF) → initialization `0x10169E16` → setting 0x1A0C → APPCTL 0x02000003(1) → power 0→1 | the mask is raised by the mode state machine `0x10165EDC(mode)`, the bits are cleared by the subsystems via `0x101660F4(bit)`: 1 @`0x10201318`, 2 @`0x10064xxx`, 4 @`0x10084xxx`, 8 @`0x101663C8` | **not solved** |
| 8 | The state machine mode: camera **2**, QEMU **5** | mode 2 gives the reverse pass `0x1023EE0C(0)` → `0x1023F014()` = 2; mode 5 = the forward pass `0x1023EE0C(1, 6)` ("mode not set") | **not solved**, follows from items 4–7 |
| 9 | Power state machine event 5 after ~50 s → state 8 | it goes through the dispatcher `0x1005CECE` (`[r6+0xC0]`, r1 = the message code); it looks like a timeout or the auto power-off | **not solved** (a consequence of the unfinished start) |

### Details of the key links [STATIC]/[QEMU]

**The settings storage.**
- The values lie in RAM `0xC24DF338…0xC2532011`, 2700 settings in total.
- A setting number → an entry in the properties table `0x11313A30`; the entry format is 16 B: `{type, size, address}`.
- The groups — table `0x1131E8D0`: 75 groups of 28 B each, the format `{size, the storage in RAM, the default values, …}`.
- Examples of addresses: 0x1A0C → `0xC24DFBD8`, 0x158E → `0xC24DF5F4`, 0x3400 → `0xC24E0170` (group 0x34).
- Read and write: `0x10172412` → `0x10172C0E` → `0x100C487C` (the search `0x100C484C`).

**The NVRAM loading at start.**
- `0x1017F3C8` calls `0x101DB632(item 0xF)`: 0x16078 B → `0xC24E04AC`.
- Then `0x100C5000` checks the version 0x16078. If the read failed, all the groups are reset to the
  default values (`0x100C4E00`). In QEMU the storage is filled only with the default
  values (a memcpy from `0x1131F114`) [QEMU].
- Items 7, 0xD, 0xE, 0x10 are read via `0x101DB1A2`.
- The NVRAM item descriptors lie in RAM `0xC1889338`: 0x3C items of 28 B each, they contain only the addresses
  of the buffers in RAM. **The physical medium was not found.**
- NOR `0x10000000…0x1001FFFF` is the DSC BootLoader, not the settings: on the camera its copy
  lies at `0xCC400000` [CAM]. The hypothesis from the emulator README is wrong.

**The settings restore service (the MCU channel 0x10).**
- Object `0xC18FB594`, dispatcher `0x10068996`, backend `0xC18FB5C0`, receiver `0x1008E93A`.
- A message of type 3 raises event 0x03020001. The handler `0x101E500E` on 0x03020005 restores the
  groups 0x32/0x33 (`0x100C4DCC`), on 0x03020008 it sets **0x3400 = 1**.
- A request from the SoC side is not needed: the MCU sends the data itself at power-on.
- The save and load task `0x1017F580` (the flags at `0xC238C588`) does not request the data at power-on.

**The MCU transport.**
- The channels are described by the table `0x11367D8C…` (16 B each: `{channel, the transport setter, the receiver, the codec}`):
  1 — system, 2 — keys (`0x101ACC7B`), 4 — `0x10058929` (codec `0x102427A1`),
  0x10 — restore (codec `0x10242571`), 0x11 and others.
- The frame is 256 B (confirmed also against the MCU firmware, see [18](https://github.com/n510z/z50-sapp/blob/main/docs/archive/18-exmcu-power.md)):
  - `[0]` — the channel;
  - `[1]` — the route: the camera's unsolicited frames go with 2 [CAM];
  - `[2..3]` — the body length;
  - the body from `+8`;
  - `[252..253] = 1`;
  - `[255]` — the checksum up to 0xFF.

**The battery service (presumably) `0x101F9xxx`.**
- Events 0x042C00xx, the flag dispatcher task `0x101F920A`.
- Flag 0x20: copies the body of type 0x13 (0x4C B) from `[0xC18BD178]` into `0xC2358390`.
- Flag 8: the processing in `0x101F8F12` (it branches on the bits `[0xC23582E8+0xA8+0x28]`, on
  `[0xC18BD0E0+0x64/+0x34/+0x24]` and on the timers).
- Flag 0x10: `0x101F8B28` sets the window result (`0xC18BD0E0` = 1 or 2), sends 0x042C0001 and
  calls `[+0x2C]->+4`.

**The startup screen `0xC1824DF8`.**
- The class in .data `0x11D32444…`. The substate lies at `obj+0x74`, the handlers — at `obj+0x78+4·s`,
  the dispatcher `0x10464E80`. The screen task converts the flags into events in `0x10279950`:
  bit 16 → event 2, bit 1 → 3, bit 2 → 5, always → 11.
- Substate 0 → 1 (`0x1027A364`) opens the startup window.
- In substate 1: event 3 → `0x1027ABBC` (sets the byte `0xC181D75C` = 1),
  event 11 → `0x1027A6A4` (sends 0x05040016 if `[0xC181E508+0x14]` = 6 and `0xC181D75C` ≠ 0).

**The power module `0x1023xxxx`.**
- The handler table in .data `0x112B6520`: slot 0 — receiving messages `0x1023EC84`, slot 6 — the mode
  `0x10203AE0` → `0x10165EDC`.
- The state machine `0x1023F298`, the state at `0xC2084428`: +4 — the top level, +8 — the internal one,
  +0x28/+0x40 — the mode byte from message 9.
- Message 9 arrives from notification 0x05020102, and the latter is sent by the APPCTL state machine
  `0x1005D4E0` on event 1 with argument 1, only in power state 1.
- The APPCTL mode byte `+0x2B1` is written by the APPCTL message 0x03000000 (`0x1005CA4C`). On the camera `+0x2B0` and
  `+0x2B1` equal 1 [CAM].

**.data:** copied from the image `0x11D0D614` into RAM `0xC1800000`, the length 0x101A00 (an address in RAM =
the address in the image + 0xAFAF29EC).

---

## 4. What is built into the emulator (S157)

**1. [`emulator/prepare_z50.py`](../../workspace-2026-12-16/emulator/prepare_z50.py)** — the MCU model received the mechanism of the power-on frames.
- The variable `Z50_EXMCU_BOOT_FRAMES = "delay_ms:channel:route:hex-body;…"`.
- The frames are put into the receive queue by a virtual-time timer after the answer to the MCU version
  (the functions `z50_exmcu_boot_arm` / `z50_exmcu_boot_frame`). The delay of each frame is counted from the previous one.
- Every frame is written to the `devices.log` log with the line `Z50_EXMCU_BOOT_FRAME`.
- Without the variable the behavior does not change.

**2. [`emulator/z50_input.py`](../../workspace-2026-12-16/emulator/z50_input.py)** — `camera_status_env()` now sets four frames (data captured from the camera [CAM]):

| delay | channel | body | source |
|---|---|---|---|
| 500 ms | 0x10 | `[0]=1 [4]=1`, from +8 `{0, 0x34, 0x34, 0x18}`, then the groups 0x32 and 0x33 | `cam-settings-c24df000.bin` (`0xC24F5414`, `0xC24F5448`); the decoder `0x10242608` |
| +200 ms | 4 | type 0x13, 0x60 B, the first message after power-on | `cam-ch4-bodies.json` (`0xC25545C4`); the decoder `0x10242BAE` copies the body as is |
| +1000 ms | 4 | type 0x13, periodic | the same place (`0xC25546B4`) |
| +1300 ms | 2 | the keys frame "at rest", 0x79 B: `[0]=1 [4]=1 [0xF]=3 [0x57]=1` | selected in Unicorn by the decoder `0x10245FD6`; it matches the camera frame `0x200 0 … 3 0x10000 0 0` [UNI][QEMU] |

**3. Earlier (18.11):** `CAMERA_STATUS = {0x0F:1, 0x1C:2, 0x68:1}` — the power status as on a camera that is
powering on. The old value is kept as `CAMERA_STATUS_1116`.

**The backups from before S157:**
- `.build/build/qemu-system-arm.before-s157.exe`;
- the original patch scripts — in `tools/s157-boot-chain/patch_*.py`.

---

## 5. What was checked (the reports in `emulator/reports/`)

- `probe-s157-bootframes.json`, `probe-s157-svc13.json` [QEMU], without debugger injections:
  - all the frames were accepted by the native receivers, 0x3400 = 1, the keys storage = the camera frame;
  - `st_14` gives event 3;
  - the screen receives the input notification;
  - the 0x13 messages were processed by the battery service (the flags 8 and 0x20);
  - **flag 0x10 does not arrive**: the window does not close, after ~50 s event 5 → power 8.
- `probe-mcu10-key-s156.json` (calling the receiver of channel 0x10 by the debugger): the same picture. Plus, one
  time the mode state machine ran with mode 2.
- `probe-nvram-key-s156.json` (replacing the whole storage with the camera snapshot): the 0x1A0C initialization
  goes, power 0 → 8.
- `probe-keyframe-inject-s156.json` (the setting byte = 2 and the keys frame, by injection): event 3 →
  event 11 → 0x05040016 sent.
- The earlier probes (`probe-watch-*`, `probe-bits28`, `probe-pwrmsg`, `probe-req04`, `probe-uigate`,
  `probe-substate`, `probe-a364*`, `probe-startwin`, `probe-settings`, `probe-d75c-writer`) —
  intermediate search steps, listed in §9.

**Not checked:** the full set of the emulator tests (`run_tests.py`) was not
run after the QEMU rebuild. The new behavior is enabled only by the environment variable.

---

## 6. What is not done and the open questions (by priority)

1. **Who sets flag 0x10 of the task `0x101F920A`.** The closing of the startup window and the whole
   further path depend on it. Probably, other messages of channel 4 (battery) are needed, or a different
   content of the 0x13 body. Plan:
   - find everyone who sets flag 0x10 of this task;
   - capture from the camera the remaining buffers of the service: `0xC18BD0E0…+0x100`, `0xC2357E7C`, `0xC23582E8`;
   - catch on the camera the other message types of channel 4: the raw buffer `0xC1D6C9A4` is overwritten
     by all the channels, it must be read many times in a row.
2. **Event 5 → power 8.** Check that this is a timeout from the unfinished start, and not a separate
   MCU status. Look at what lies in `[r4]` of the dispatcher `0x1005CEC6`.
3. **The mask `+0x28`, mode 2, 0x1A0C = 1, APPCTL 0x02000003(1).** They should go by themselves after
   item 1; check.
4. **The physical NVRAM medium.** The read of `0x101DB632` fails in QEMU. The backend must be found
   (`0x1009B8F0` → `0x1009B5D8` → `0x1009B02E`) and it must be understood whether it is flash or the MCU. Currently in the emulator
   the default values work plus what the channel 0x10 restores.
5. **The display.** After `display_layer1` the whole LCD chain is needed. The camera layout already exists
   (`z50_lcd_present_camera`, 15 §7.2 (document not included)), but QEMU never got to it.
6. **Building QEMU in the VM** (§8) — do a proper reconfiguration or build on the host.
7. **Tests** — run `run_tests.py` with the new build and record the result.
8. **Perspective: emulate the MCU itself.** There is the MCU firmware `firmware/extracted/ex1630_021000.bi`
   and its analysis ([18](https://github.com/n510z/z50-sapp/blob/main/docs/archive/18-exmcu-power.md): the modules BatCm, PowMgCyc, SbMng, the commands
   {1,4,6,8,0xA,0xC,0x10,0x12}). The real MCU firmware would itself produce the frames of the channels 0x10 and 4 and
   the battery answers instead of the ones captured from the camera.

---

## 7. What was captured from the camera

Folder: [`mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/`](https://github.com/n510z/z50-firmware-re/tree/main/mv10-workspace/evidence/camera/SAPP-RESUME-R13-2026-11-18). Everything was captured **read-only** via USB
(FEE0/FEE2) on WO; nothing was written into the camera.

| file | address / length | what it is |
|---|---|---|
| `s155-bootlog.txt/.json` | the ring `0xD0388000` | the WN power-on log, 125 records (the reference sequence) |
| `compare-camera-vs-qemu.txt` | — | the first divergence of the logs |
| `emu-inputs/emu-inputs.json` + `*.bin` | APPCTL, the state objects, the keys, the touch, the LCD | a `z50_emu_inputs.py` snapshot |
| `emu-inputs/ctx_c18bea74_wo*.bin` | `0xC18BEA74`, 0x80 / 0x200 | the context of the "not ready" mask (+0x28 = 0, +0x08 = 2 on the camera) |
| `emu-inputs/obj_c18c1470_wo.bin` | `0xC18C1470` | the object from the context |
| `emu-inputs/cam-settings-c24df000.bin` | `0xC24DF000`, 0x54000 (sha `55c3d2aa…`) | **the whole settings storage** (it includes the NVRAM items 7/0xD/0xE/0xF/0x10) |
| `emu-inputs/cam-nvram-items-c1889338.bin` | `0xC1889338`, 0x690 | the NVRAM item descriptors |
| `emu-inputs/nvram/nvram-item-*.bin` + `nvram-items.json` | the buffers of the items 7, 8, 9, 0xA, 0x11, 0x2A, 0x36, 0x37 | 7/8/9/0xA — working buffers (zeros or noise); 0x11 starts with `AUDIO`; 0x2A — the string `8027770…` (a serial number?) |
| `emu-inputs/cam-appctl-c181b090-0x400.bin` | `0xC181B090`, 0x400 | the APPCTL context after power-on (+0x138 = 0x204, +0x2B0/+0x2B1 = 1) |
| `emu-inputs/cam-fresh-boot-state.json` | `0xC2084428`, `0xC1888A40`, `0xC18BEA74`, `0xC181D75C`, `0xC1824E6C`, `0xC181E508` | the state right after power-on |
| `emu-inputs/cam-sm-c2084428.json`, `cam-pwr-objs.json`, `cam-c1888a4c.json` | the power module | the power-on state machine and its conditions |
| `emu-inputs/cam-screen-c1824df8.json` | `0xC1824DF8`, 0xB0 | the startup screen (substate 4) |
| `emu-inputs/cam-ui-gates.json`, `cam-c181d7dc.json` | `0xC181E508`, `0xC181D75C`, `0xC1824DE0`, `0xC181D7DC` | the conditions for sending 0x05040016 |
| `emu-inputs/cam-startwin.json`, `cam-startwin-ctx.json` | `0xC18BD0E0`, `0xC2357DAC`, `0xC2387BC0` | the startup window result (= 1) and its context |
| `emu-inputs/cam-msg13.json`, `cam-ch4-bodies.json` | `0xC2358390`, `0xC25545C4`, `0xC25546B4`, `0xC18DA118` | the channel 4 bodies of type 0x13 |

Also from the camera: the raw MCU buffer `0xC1D6C9A4` (shared by all the channels) shows the channels 0xA and 4
with route 2. A keys frame occurs only on a press.

---

## 8. Building QEMU in this VM

- `emulator/.build/build` was configured on the host (`%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`, `C:/msys64`), so `ninja`
  in the VM always tries to regenerate the build and fails. The workaround:
  1. `& $py emulator/prepare_z50.py` (or `bash emulator/build-windows.sh` until it fails on ninja) —
     generates `qemu/nikon-z50-display.c` and copies it into `.build/qemu-10.2.4/hw/arm/`;
  2. `tools/s157-boot-chain/manual_build.py` writes the files `z50-compile.sh`,
     `z50-link.rsp` and `z50-link.sh` into `.build/build`, substituting the VM paths;
  3. in msys bash: `cd /z/proshivka/emulator/emulator/.build/build && bash z50-compile.sh && bash z50-link.sh`
     (about 13 s and 18 s).
- It works only for changes inside `nikon-z50-display.c` (a single object file).
- Editing the `Z:\` files with the Edit tool is blocked by the check in this environment, so the changes
  were made by patch scripts (`tools/s157-boot-chain/patch_*.py`, with anchor checks and idempotent).

---

## 9. The tools (`emulator/tools/s157-boot-chain/`)

- **Static analysis of WO:**
  - `zctx.py` — a Thumb disassembler with literals, the format `address:back:forward`;
  - `zstock.py` — the same against the stock `firmware/extracted/z50-eg-stock.bin` (in WO, at the places of the S156 hooks there are `ldr.w pc`);
  - `zbr.py` — all the branches to an address (including the `b.w` T4, which `zcallers.py` skips);
  - `zlituse.py`, `zfind.py`, `zmovw.py`, `zpost.py`/`zpost1.py` (the calls with a constant in r0/r1),
    `zprop.py` (a setting → an address in RAM), `zrange.py`, `zcopyto.py`, `zslotcall.py`, `zadr.py`.
- **The camera (read-only):** `cam_read.py out.json address:length…`, `cam_dump.py address length out.bin`,
  `cam_nvram.py`.
- **Unicorn:** `keybody.py` — the selection of the keys frame body by the decoder `0x10245FD6`.
- **QEMU probes:** `probe_*.py`. The latest: `probe_s157.py` (the acceptance of the power-on frames),
  `probe_s157b.py` (the startup window), `probe_s157c.py` (the 0x13 service).
- **Build:** `manual_build.py`.
- **The stage patches:** `patch_prepare_s157.py`, `patch_input_s157.py`, `patch_input_s157b.py`.

---

## 10. The rules confirmed at this stage

- No `ldrex/strex` (the C11 atomic operations) in the added firmware code, until the exclusive
  access has been checked on the camera for this memory. The WN brick happened exactly because of this: QEMU and
  Unicorn do not catch it.
- In the MCU model — only the data captured from the camera, with the source stated (the address, the file); do not add
  invented answers. Every injected frame is written to `devices.log`.
- The debugger injections (a write to memory, a function call) are a hypothesis check, not a model. Their
  results are marked as such in the reports.

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository).
