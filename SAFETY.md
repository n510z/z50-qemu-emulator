# Safety rules for the Z50 emulator and patched-firmware work

[Русская версия](SAFETY.ru.md)

This file distils every safety rule from the research logs of this repository
(2026-10-30 … 2026-11-16, see [docs/archive/raw/README.md](docs/archive/raw/README.md)).
The project patches Nikon Z50 firmware (EG modules) and runs it in QEMU; some
builds were flashed onto a real camera, several failed on hardware, several
were explicitly rejected. Every rule below carries the date and/or the build
where the logs state it. Do not repeat any experiment from the logs without
reading this file first.

## Flash-forbidden operations

- Never flash a build the logs mark as rejected or "do not flash". Explicit
  cases: S16 (photo-LV regression), S23 (capture error in movie mode, "do not
  ship"), S21-diag (hangs; never reuse for normal tests), S56-diag (guessed
  encoder base 0x24070000), the S57-r0 draft (unconditional pasp breaks
  1080p), the S79 first draft `c236e7b5` (hook at a 2-aligned address with a
  wrong PC load), S95 (comb texture over the whole frame), S130 (out-of-BL-range
  stubs and overwritten instructions, "REJECTED, DO NOT FLASH") — all
  2026-10-31 … 2026-11-10.
- Never hand a diagnostic build to the camera owner before
  `photo_safety_probe` (static gate + boot) passes on it — rule of
  2026-10-31 after the S2x diagnostic series.
- Never flash a third-party kit that does not compile or whose claims cannot
  be reproduced: kit v7 rejected 2026-11-01, the "v10 package" (two .md files,
  no code) rejected 2026-11-02, kit v4 not adopted 2026-10-31.
- Never apply blind manual patches that bypass the generator: all firmware
  edits go through the builders (2026-11-02).
- Never flash a build that violates a proven hardware law (see "Lessons from
  failed builds") just to "see what happens": S52, S53, S55 and S63…S72 each
  produced a hang, a battery pull or a pink 4K screen
  (2026-11-01…2026-11-03).

## Camera-forbidden operations

- Never write to the EG image region at run time: a Data abort (DFSR 0x81d)
  fires on any store there (probe of 2026-10-31).
- Never call the buffer allocator `0x100e4dcc` from a logger hook
  (S24-diag, 2026-10-31).
- Never use `ldrex`/`strex` on camera in pool RAM `0xd038xxxx`: the first
  armed read froze S91 (2026-11-04); a plain counter in S91-r1 works.
- Never let a debug feature run in photo mode: read-only, or gated to movie
  mode (`state[0]==1`; the verified gate is setting `0x158e == 1`,
  2026-11-02; the S69 gate `0x2100` stayed unverified and was replaced).
  Standing owner requirement (2026-11-02): about 70 blind flash cycles are
  unacceptable — build a live USB debugger instead of re-flashing blindly.
- Never touch the Nikon service sub-commands that change NVRAM (F001/F02E)
  for debugging: they modify camera memory on Z6/Z7 (2026-11-02). The
  debugger uses its own read-only sub-commands FEE0…FEE6.
- Before any state-changing USB command, verify the firmware identity with
  the 40-ROM-window identity tool (2026-11-03 correction: the magic `S70R` is
  the protocol name, not a build id; the morning "S70R" reads had been made
  on S77).
- Never record 4K over USB on a build known to hang 4K (2026-11-02). After a
  failed recording the camera may answer MTP-only or vanish for ~30 s — wait
  (2026-11-04).
- Respect the hardware ceiling: the camera is UHS-I only; stock HIGH quality
  (~160 Mbit/s in 4K) is the hard ceiling for any larger open-gate frame
  (owner limit, 2026-11-04). Do not rerun long parameter sweeps that leave
  the camera recording or locked (the 180+ step sweep was stopped,
  2026-11-04).

## Honesty policy

- A QEMU result is not a camera result, and a Unicorn/host-stand result is
  neither. Never claim "camera-tested" without a hardware run, and never
  present fixture tests as native task/SD success: the S27 lesson
  (2026-10-31) requires running `diag_task_probe` and inspecting the
  extracted FAT bytes.
- Report rejected, unknown and emulation-error outcomes separately; expected
  bytes from a native reader, a passed start predicate, a booted QEMU or a
  displayed remaining time is not proof that video records.
- Never turn an unmodeled peripheral into an unreported success stub; honest
  stalls are recorded as stalls (the QEMU stop at the unmodeled TG read,
  2026-10-31).
- Hardware reports remain separate from model predictions: a failing hardware
  report is never refuted by a passing isolated test.
- Measure before you claim: run the movie-frame analyser on any MOV before
  fps/liveness claims ("S24 even frames are live at 14.985 fps" was wrong,
  corrected 2026-10-31); repeat record tests in P/A/S/M or AUTO, never only
  in an effects mode (the S58…S60 "liveness" was the "Photo illustration"
  effect, 2026-11-01).
- Never compare a stop dump with a live read (S100, 2026-11-04) and never
  trust a conclusion from a broken fixture ("OPEN-GATE-RU steps 35–37" voided
  by a byte-order fixture bug, 2026-10-31).
- Ghidra output is reconstructed C, not Nikon source; named fields are
  research annotations; xref scans are candidates; TRON/T-Kernel standards
  describe candidate APIs, not Nikon addresses (2026-10-31).

## Working rules (emulator, builds, sessions)

- Run one QEMU instance at a time, and keep the active session directory on
  local disk (`Z:` is a slow network drive).
- Use the actual selected EG bytes and record SHA-256 for every build;
  containers and decoded EG modules are different inputs; keep originals and
  saved builds intact (workflow log header).
- Modify QEMU device code only through the `prepare_z50.py` generator and
  build through the documented script: `ninja` alone misses header-only
  model edits and breaks the `z50-build.json` provenance witness
  (2026-11-05/06).
- Never re-extract a backup archive over a working tree: a second full unzip
  wiped the v10 edits on 2026-11-02; the tree is guarded by git now.
- Do not edit a job script on a (rented) server while it runs (Ghidra runs,
  2026-11-01); cleanups happen only with recorded lists (2026-11-02/11-04).
- Before changing video firmware, read the current documentation and the
  connected contracts (menu quality, recorder config, mode rows, time and
  file-count tables, start predicate, encoder parameters, downstream
  services); compatibility is not inferred from a matching bitrate or one
  literal (log header; menu HIGH=1 vs native HIGH=0; the S11 4K quality
  coercion, verified 2026-10-30, must not be removed again).
- Never call an unverified code path "working" until QEMU-verified — this
  applies to the USB debugger too (2026-11-02).

## Video gate and USB debugger rules

- Every feature that alters recording must be gated so the disarmed behaviour
  is stock: pasp only in open-gate 4K (S57 gates on the RAW size word
  `0x0e9015e0`, 2026-11-01); live-parameter blocks are armed explicitly and
  zeroed before use — an uninitialised `0x55` fill acted as a bitrate
  override and locked the camera (2026-11-05, fixed by zeroing P overrides).
- Debugger reads are read-only by default; write commands (FEE3+) exist only
  in dedicated builds and are armed per experiment (S73 2026-11-03;
  FEE5/FEE6 in S84/S100).
- Never accept a preview variant without two distinct consecutive frames and
  a read of `0x20069ed0` (2026-11-05).

## Lessons from failed builds

- Three builds with the same symptom (S14B, S18, S19, 2026-10-31): native
  configuration agreement does not predict hardware; after the second
  identical failure, get on-camera evidence instead of another blind patch.
- The resizer stalls at ~8 lines whenever its output width differs from 4000
  with the stock vertical filter parameter (S63…S72, 2026-11-03); the filter
  `b` value must change with the width (b=738 fixed it, S73). Validated
  windows: (4000, 280…506), (3446, 738…1392); outside windows the resizer
  refuses (camera-verified refusal, 2026-11-05).
- Vertical polyphase limits: 1/3/4/5 phases work, 7 fails (S53, 2026-11-01);
  with output 2268 the maximum full-height step is 13/8 (S54); all consumer
  heights must agree or the encoder crashes (S52, 2026-11-01).
- The IMP output rectangle must fit the input: `W_rect = W_in − 20` (root
  cause of the 0x2000 fault, 2026-11-04, S88).
- The horizontal T1 filter must store a full cycle: `S ≥ 12` and `S ≥ a + 2`;
  a 10-slot cycle breaks the engine while the same filter stored as two
  cycles is clean (S131, camera 2026-11-10).
- Pyramid/quarter-buffer tables must follow the T2 output width, never T1
  (S126, grid fixed on camera 2026-11-09).
- The sensor window start row must satisfy "start + RAW y + TG = 9 mod 12";
  start 26 removed the line defect (S96/S97, 2026-11-04).
- Hook hygiene: replaced bytes must end on an instruction boundary; a `bl`
  from an appended stub must reach its target (constant + `blx` otherwise) —
  S130 was rejected for exactly these two mistakes (2026-11-10).

## Related documents

- [docs/history.md](docs/history.md) — chronology of every build and test
  ([docs/history.ru.md](docs/history.md) — Russian).
- [docs/firmware-and-builds.md](docs/firmware-and-builds.md) — what the
  firmware files in this project are and how builds are produced.
- [docs/archive/raw/README.md](docs/archive/raw/README.md) — the verbatim logs
  this file was distilled from.
