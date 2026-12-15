# Notes: "Development and modification of Nikon firmware" and NikonFirmwarePatch (31.10.2026)

[Русская версия](nikon-dev.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\NIKON-DEV-NOTES-RU.md.

Source: the user's document `Разработка и модификация прошивок Nikon.docx`
(an overview of EXPEED 6 / SMP T-Kernel / WonderLantern) and the repository
[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch).
The document partly rests on our own findings (EG1630SD addresses, `svc #6`, T_CTSK),
so its claims are not counted as independent confirmation.

## What already matches our work

* The OS is SMP T-Kernel 1.00.01, the calls `ldr ip,=0x80NNAA00; svc #6`; on our side:
  `tools/audit_tkernel_abi.py`, `reports/tkernel-library/`, logger tasks S27+.
* Unpacking/packing of the container — `nikon-fw-key-tool` (on our side `upstream/`).
* The WonderLantern emulators (z30/z6/z7) — on our side the z30 line was ported, the z7
  recipe, the SDES model from z6.

## What can be taken (not done)

1. **The SMP T-Kernel 1.00.01 sources** (tron.org/download, smp-tk-sc01, free
   registration): `include/sys/svc/tkfncd.h` -> automatically annotate all
   `svc #6` wrappers and structures (`T_CTSK`, `T_CSEM`…). Right now we verify manually.
2. **Kernel tracing `td_hok_svc` / `td_hok_dsp` / `td_hok_int`** (T-Kernel/DS):
   a single hook gives a trace of all system calls and task switches on the
   camera itself, into a RAM buffer -> to SD. Suitable for live view and capture
   diagnostics without guessing from registers. First check that the DS calls exist
   in our build.
3. **A module loader from SD (the Fenestra / WonderLantern-z6 scheme)**: flash the EG
   once with a small loader, then deliver diagnostics and experiments as a file
   on the card. Removes the "reflash for every test" loop. A working EXPEED 6
   example — WonderLantern-z6 (Shuttersound/Slowshutter/Grid.BIN).
4. **Building patches from C (clang/arm-none-eabi-gcc)** instead of hand-written
   assembler — as in wonder-lantern-z30 and NikonFirmwarePatch (`patch.py`, a linker
   script with the firmware addresses). Our hooks (S36/S37, loggers) are already at
   the limit of assembler in Python strings.
5. **LV buffers in shared memory** (NV16/Bayer in the "Imaging Heap") — matches our
   pools 0x1b/0x1d; S29–S32 confirmed that live frames do not go through 0x1b/0x20.

## Open gate in NikonFirmwarePatch (Z8, EXPEED 7)

* It exists (`opengate-nraw`): FX 3:2 8256×5504 (encoded as 8268×5512), 24/25/30p,
  **N-RAW only**; ProRes/H.265 3:2 was not done — i.e. they bypassed the ISP resizer
  and the compression, where we are currently blocked.
* The patch: a remaining-time table (height 4652 → 5512, bitrates), the menu (+3 rows
  "[FX 3:2]"), ~12 geometry hooks at runtime (`size_hook`,
  `plan_height_hook`, `crop_hook`, `nctg_*`, `display_size_hook`…; bodies in
  `z8opengate/src/d6_hooks.S`, not read).
* An important comment in `d8_hooks.S`: when only the flag is changed, the geometry
  tables change, but **the sensor mode is not reconfigured** — they had to
  forcibly restart the mode configuration. For us: check that a geometry edit is
  really applied when entering 4K (a register log) — that is exactly what we do
  via S39/S41-diag.
* The Z50 has no N-RAW: an analog of their path is only via the resizer and H.264,
  which is harder.

## Not confirmed / doubtful in the document

* The SLVS-EC numbers (2304 Mbit/s, 6.53 µs per row), "SLog near 0x10052f49",
  `opengate-nraw` as an analog for EXPEED 6 — without verification on the Z50.
* A web interface of the emulator with working LV for the Z50 — not so: our LV in QEMU
  does not start (StartLV 0x1e), see [`research/OPEN-GATE-RU.md`](../../../workspace-2026-12-16/docs/research/OPEN-GATE-RU.md) step 38.

## Detailed reading (31.10.2026, after S42)

**NikonFirmwarePatch, the open gate hooks** (`z8opengate/src/menu_repair_hooks.S`,
`ui_hooks.S`, `d8_hooks.S`): only the heights change — the readout window in RAM
(`readout[4].height` 4688 → 5520, written by `configuration_hook` at every LV state
build), the frame plan height, the 16-byte frontend block (0x7450 → 0x7490),
the recording size 8268×4652 → 8268×5512, the NCTG/proxy heights 4644 → 5504. The
readout index (4) and the plan type (12) stay the same. **There is no scaling** —
N-RAW is written without the resizer; the 1920×1080 proxy is not touched. The sensor
mode (`4115FC3C`) is restarted only if the comparison `40F81010` sees a difference;
for that they added a reason bit. Many intermediate builds broke on the height
desync ("4688 with 5520 rows at the coder"), on stretched frames, on a shutdown hang.

**Porting to the Z50:** our H.264 path necessarily goes through the ISP resizer. Its
vertical step (T2 +0x66/+0x6a) is applied (S42 — a pink screen), which means that
together with it the filter (+0x64/+0x68) and, possibly, the buffers need to be
coordinated. An analog of their "no scaling" approach for the Z50 is a mode where
the resizer is 1:1 vertically (like 1080p, step 1/1), with a frame no taller than
2160 rows.

**Fenestra / WonderLantern-z6:** there are no loader sources for EXPEED 6
(z6 — only binaries for the Z6 C3.80); Fenestra is AArch64, the Z9/ZR profiles. For the Z50
(32-bit ARM Thumb) only the idea and the module format are portable.
