# tools/lab/emulator-tools/s164-exmcu/ — EX MCU co-simulation (S164–S165)

[Русская версия](README.ru.md)

← [tools/lab/](../../README.md)

The tools of two sessions of 2026-11-20 on co-simulating the power MCU
(EX MCU ex1630, STM32F407-class) with the Z50 emulator. Day (S164): OFF→ON
frame variants after the qemu-expeed recipes (`run_variant.py`, virtual time
for the first time), the execution core of the real MCU firmware on Unicorn
(`ex_mcu.py`: SysTick, nested interrupts, USART2, TIM1–TIM14) and the
QEMU↔MCU bridge (`Z50_EXMCU_BRIDGE`, build `-s164`); the tie check: the first
EG frame — a version request — reached the MCU USART2. Evening (S165): three
bugs of the MCU model fixed (TIM10 = the "PMIC check", the timer CNT, the
Unicorn 2.1.4 bug with IT blocks) and the NVIC livelock; the MCU↔SoC line
identified as SPI1/SPI4 slave + DMA2 (not USART2); the MCU passed POWER-ON by
itself and answered the version request with "02.10.00" — the first response
of real STM32 firmware in the emulator `[UNI]` + `[STATIC+QEMU]`.

The results and conclusions —
[docs/exmcu-cosim.md](../../../../docs/exmcu-cosim.md) (§7–§8); the S164/S165
rows of the chronicle — [docs/history.md](../../../../docs/history.md); the run
reports — [reports/](../../../../reports/README.md). The outcome of the series:
boot was later driven to power state 4 by NOR calibration and paired TG
(S167) — without the bridge; an I2C PMIC model with plausible data was never
written `[PLANNED]`.

## Status legend

The tags of the linked `exmcu-cosim` document:

| Tag | Meaning |
|---|---|
| `[CAM]` | confirmed on the physical camera |
| `[QEMU]` | executed by real SoC firmware code in QEMU |
| `[UNI]` | executed in Unicorn / on a host stand |
| `[STATIC]` | derived from image bytes / disassembly — not executed |
| `[STATIC+QEMU]` | static conclusion, checked by execution tied to the QEMU stand |
| `[HYP]` | hypothesis, unverified |
| `[PLANNED]` | planned, not done |

## Contents

The complete list — [FILES.tsv](../../FILES.tsv) (the
`emulator-tools/s164-exmcu/…` paths; all 46 files are dated 2026-11-20).
Groups:

| Group | Files | What it does | Examples |
|---|---|---|---|
| `crash_probe*.py` | 9 | dissecting the POWER-ON crash in `memclr` (near 0x08020572): per-instruction traces (S165) | [`crash_probe.py`](crash_probe.py), [`crash_probe9.py`](crash_probe9.py) |
| `it_iso*.py`, `it_probe*.py`, [`it_emu.py`](it_emu.py) | 11 | isolating the Unicorn 2.1.4 bug: a write hook on a conditional store inside an IT block corrupts the IT state of the next block | [`it_iso6.py`](it_iso6.py), [`it_probe2.py`](it_probe2.py) |
| `link_*.py` | 3 | checking the MCU↔SoC line SPI1/SPI4 + DMA2: delivering one SoC frame after POWER-ON and watching the MCU react (S165) | [`link_test.py`](link_test.py), [`link_test_lib.py`](link_test_lib.py) |
| `patch_*.py` | 3 | patches of the MCU model: NVIC ISER/ICER/ICPR semantics, stopping only for an enabled IRQ, the SPI1/SPI4 constants | [`patch_nvic.py`](patch_nvic.py), [`patch_hb.py`](patch_hb.py) |
| `fix_*.py` | 3 | one-off fixes of local copies (anchors, newline styles, NUL bytes) | [`fix_anchor.py`](fix_anchor.py), [`fix_nul.py`](fix_nul.py) |
| core and bridge | 6 | [`ex_mcu.py`](ex_mcu.py) — the CoMcu core (SysTick, nested interrupts, USART2, TIM1–TIM14); [`bridge.py`](bridge.py) — the MCU side of the `Z50_EXMCU_BRIDGE` socket bridge; [`run_cosim.sh`](run_cosim.sh) — the "MCU + QEMU" lockstep launcher; [`run_variant.py`](run_variant.py) — OFF→ON frame variants without editing `z50_input.py`; [`guard_bridge.py`](guard_bridge.py) / [`apply_bridge_edit.py`](apply_bridge_edit.py) — compiling the bridge only with the real `qemu/sockets.h` and the idempotent insertion of the S164 block into `prepare_z50.py` | [`ex_mcu.py`](ex_mcu.py), [`bridge.py`](bridge.py), [`run_cosim.sh`](run_cosim.sh) |
| other probes and reference | 11 | [`wake_probe.py`](wake_probe.py) (the PowMg 0x10 post = POWER-ON), [`mcu_probe.py`](mcu_probe.py) / [`co_probe.py`](co_probe.py) (the MCU state), `ctx_probe*.py`, [`busy_probe.py`](busy_probe.py), [`tb_probe.py`](tb_probe.py), [`periph_probe.py`](periph_probe.py), [`exdis.py`](exdis.py) (a disassembler with literals), [`blref.py`](blref.py) / [`lits.py`](lits.py) | [`wake_probe.py`](wake_probe.py), [`mcu_probe.py`](mcu_probe.py), [`exdis.py`](exdis.py) |

## How to run

- Interpreter: `python -I -B -X utf8 <script>`; almost everything needs
  `unicorn`, and `crash_probe9.py` and `exdis.py` also need `capstone`.
- **Workspace-only dependency (not included)**: `run_ex1630` — the MCU image
  loader of the Unicorn runs in [`mv10/tmp/exemu/`](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu) (not part of the
  repository); without it `ex_mcu.py`, `mcu_probe.py`, `wake_probe.py` do not
  start. `run_variant.py` expects the neighbouring `z50_input.py` of
  [`tools/lab/`](../../).
- **Workstation paths**: 20 of the 46 scripts carry hard-coded paths of the
  research workstation (the `USERPATH` flag in FILES.tsv) — edit the paths at
  the top of a script before running it.
- **The MCU firmware image is not part of the repository**: `run_cosim.sh`
  (the `FWREF` flag) launches the `-s164` QEMU build and the
  `ex1630_021000.bi` firmware; the lockstep launch is
  `run_cosim.sh VIRTUAL_SECONDS TAG`.

## Status

Historical probes of a single week (2026-11-20), the record of how the S164
and S165 results were obtained. Not maintained; part of the scripts expects
the working tree and will not run outside it. Do not attach RAM write hooks to
the MCU (the Unicorn 2.1.4 IT-block bug, see `it_iso*`) — this rule is kept in
the probe comments.

## License

Licenses — in the file headers, where present (no headers were added or
removed). The repository license is GNU GPL v2.0 or later (the
[COPYING](../../../../COPYING) file in the repository root); the files without a header
are covered by it.

## Provenance

- workspace: [`emulator/emulator/tools/s164-exmcu`](../../../../workspace-2026-12-16/emulator/tools/s164-exmcu/) — the
  originals of these scripts (2026-11-20).
- workspace: [exemu scripts](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu), [exemu2 scripts](https://github.com/n510z/z50-firmware-re/tree/main/tools/research-scripts/exemu2) —
  the EX MCU Unicorn runs on top of which `ex_mcu.py` was built (not
  included).
- workspace: [`emulator/reports`](../../../../workspace-2026-12-16/reports/) — the S164/S165 run reports
  (selected copies: [reports/](../../../../reports/README.md)).
