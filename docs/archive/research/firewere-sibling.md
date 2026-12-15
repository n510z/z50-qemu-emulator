# The sibling project firewere: what is accepted, what is verified, what is not

[Русская версия](firewere-sibling.ru.md)

> Archival document. Original: [`Z:\proshivka\emulator\docs\research\FIREWERE-SIBLING-RU.md`](../../../workspace-2026-12-16/docs/research/FIREWERE-SIBLING-RU.md), 2026-11-08.

Tags (the tags of the original are given in Latin form): [CAM], [QEMU], [UNI], [STATIC] — evidence classes of the sibling firewere project; the text states they are the same as ours: K — camera, Q — QEMU, U — Unicorn, S — statics (decompiled code/image); [CAM+STATIC] — camera + statics (correlation).
Date: 2026-11-08. Source: `%USERPROFILE%\Desktop\firewere` (the user's personal archive,
a parallel reconstruction session of the same EG Z50 C2.60,
2026-11-06..08). The decompiled code is Nikon-derived, there is NO license
for the project itself, tkernel_2 = T-License 2.x (not OSI): **the archive is
personal, do not publish; do not copy the code verbatim — only knowledge and
verified contracts**.

The structure there: `firmware/auto/` — the entire Ghidra decompiled code, repackaged by
modules (47.9 thousand functions, a provenance header on every file, evidence classes
[CAM]/[QEMU]/[UNI]/[STATIC] — the same as ours); `firmware/src/` —
curated clean C of the contracts; `build/ghidra-typed/` — typed
re-export of Ghidra (57 tk_* signatures applied) + callgraph.json (191,726 edges,
96.7%); `symbols/` — verified.json (296 functions) + 2800 names; `docs/` — their
research. We do NOT accept the EG-RECON images (source-only, 0xFF-filled) or the tkernel_2
clone.

## Verified against our stock (z50-eg-stock 57e834fa…, 2026-11-08)

A spot check by a script against our sample — EVERYTHING matched byte-for-byte:

1. **The resizer area tables = area descriptors {u32 base, u32 count}**:
   T1 @0x1136e4dc, T2 @0x1136e564 (a refinement of our map: these are NOT entries).
   T1: area0 0x1136c414×3, area3 0x1136c87c×3, area4 0x1136cce4, area5
   0x1136ce5c, area7 0x1136cfd4, **area8 0x1136d14c** (= our "T1 type 8" ✓),
   area9 0x1136d2c4, area11 0x1136d43c, area12 0x1136d5b4, area13 0x1136d72c×1;
   T2: area8 **0x1136e0c8** ✓, area0 0x1136db94×3 etc.; T1 entries are 0x178 bytes,
   T2 0x94 bytes; areas 1/2/6/10 are empty (count 0).
2. **The P4 null words 0x0E900000** — all 9 of their DATA addresses are confirmed:
   0x11369b1a, 0x1136b29e, 0x1136b316, 0x1136c412, 0x1136d8a2, 0x1136dba8,
   0x1136dc3c, 0x1136e3c0, 0x11dce2a2 (a pattern of height/width "ladders" nearby).
3. **The P1 templates of the output rectangles 0x11dc*** (stride 0x40):
   header src 3840×2160 + 2304; dstW@+0x0e: 0x11dc1c3e→3984 (full),
   0x11dc1c7e→1024 (small), 0x11dc8416→0, 0x11dc8d06→1920 (1080p preview),
   0x11dc9f2e→3984, 0x11dc9f6e→1024. Correlation [CAM+STATIC] with their imp0 +0x4c8=3984.
4. IMP rect rows 0x11369494..a4 = {3980,2240}×5 (our S118 fixes w→3228) ✓.

## What we accept (knowledge → our docs/tools)

- **P4 mechanics** (the main point): entering playback floods the configuration block of the
  resizer (0x20069d04..efc, ~110 words) with the stub 0x0E900000, and a valid
  configuration is NOT applied — t1/t2_select(area,mode) with mode>=count
  returns 0 → the gate is closed. In live recordings there are NO T1 null words ⇒ the patch
  candidate **B (selector/path: a default write instead of 0 and/or blocking the flooding)**
  has priority over A (editing the write). The missing piece — (area, mode) during
  playback-wide: our ring P4 journals (S115+) give a trace of the calls of the T1 writer
  (r1=0 = the select found nothing) — to capture after S118.
- **The TBB filter of modes 0x10100ecc** in t1/t2_select: areas 2/7/0xb/0xd/0xe/0x10
  always record 0; areas 0/3/0xf: mode 4→1; areas 4/5/6/8/9/0xa/0xc: mode 2→0
  (their diff test 90+90 byte-for-byte; our run — test_sibling_contracts, below).
- **The P1 table 0x11dc*** + the imp0 +0x4c8 correlation: direct candidates for the final
  scaler (our next P1 front after S118).
- **WRITERS-MAP**: owners of constants (stride 6000 → 10 functions, including
  0x101244aa; frame_size 0xcfa440 → 0x1012464a; slot 0x82800000 → 0x101ee276;
  width 3280 → ImageInfoService 0x101baa9c etc.) — input for the eg_query analysis.
- **The task atlas** (34 stock tasks with names: PTPIP, DisSvD00, GuiAfEv1,
  WDC*…) + 489 message IDs (427 classified) + BOOT-SEQUENCE — input for
  A1/A2 (the op-3 consumer, wake queues) and lv_step45_runner.
- **svc#6 = the T-Kernel 2.0 ABI** (0x80NNAA00) — to cross-check with our diag_task_probe.
- **Their A2-LV-RUNBOOK**: the spec of the lv_step46 producer + the EXMCU responder — input
  for our A2 (the SPI0 0x0a02 reply model).

## The borrowing pipeline (gate)

1. Every address/fact — a spot check against our stock (done for items 1–4).
2. Their diff registry (2692 cases: t1/t2_select 90+90, imp_tiles 64, stage_dims
   288, sensor_request 2160) — to be converted into OUR Unicorn tests against the stock
   ([`emulator/test_sibling_contracts.py`](../../../workspace-2026-12-16/emulator/test_sibling_contracts.py)); discrepancies are to be analyzed, not silenced.
3. The typed export + callgraph — copy into
   `reports/ghidra-typed-sibling/` and hook up to eg_atlas/eg_query.
4. Their C sources, EG-RECON, tkernel_2 — reference-only.

## Session competition (a fact of 2026-11-08)

On this tree a SECOND session is working at the same time: its A2 front lives right
here with us (emulator/lv_step46_probe.py + lv_step46_runner.py, the reports
reports/lv-step46-producer-run1..5, live QEMU runs; their runbook —
[firewere/docs/A2-LV-RUNBOOK.md](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/firewere-docs/A2-LV-RUNBOOK.md): the completions setter = **0x10193966** with
a switch on msg[0], case 0xa → flag 5, the killer {op=0,err=5} in 0xc1f99ca4,
the APPCTL dispatcher 0x1005c8a8). Rules: do NOT edit the lv_step46 files, do NOT kill
other people's qemu-system-arm (before linking QEMU check the owner via
Get-CimInstance CommandLine), coordinate the shared files (reports/ptp-virtual-session-test
.json, the QEMU binary, the PRM1 areas). My early taskkills of
QEMU (PIDs 15140/1276/20064, the morning of 2026-11-08) probably broke their runs —
do not repeat.
