# reports/ — run report samples

[Русская версия](README.ru.md)

Up: [root](../README.md)

Curated run reports (the source set is 426 files): the chronicle of reaching
power state 4 and the accompanying probes. The full JSON contains the state
samples (power, pending_mask, setup_state, lcd), the firmware/QEMU hashes and
the device inputs. For reading conclusions out of these files see also
[docs/history.md](../docs/history.md) (the S157–S167 chronicle) and
[docs/exmcu-cosim.md](../docs/exmcu-cosim.md) (the MCU co-simulation).

| File | Run | What was measured | Outcome |
|---|---|---|---|
| `boot-health-s158-stock.json/.log` | stock, battery+settings only | power, mask, LCD | `[QEMU]` power 0, mask 0xA, `boot_incomplete` |
| `boot-health-s159-bounded-lens-stock-final.json/.log` | + MCU channel 13 (lens-ack) | mask, readiness, power | `[QEMU]` mask 0, readiness 1, power fell back to 1, no OSD |
| `boot-health-s160-nor-stock.json/.log` | + NOR calibration | screen, power | `[QEMU]` "Err" at the bottom, power 1 |
| [`boot-health-s160-sd-nor.json`](boot-health-s160-sd-nor.json) | + NOR + card | power | `[QEMU]` power 1 (before S167) |
| [`boot-full-scene-stock.json`](boot-full-scene-stock.json) | a scene on the frame-device | scene | `[QEMU]` the scene-check baseline |
| [`probe-s157-startwin.json`](probe-s157-startwin.json) | S157: breakpoints on the startup-window chain | `power_sm`, `open_window 0x10410ccc`, `handler 0x101fe95c`, `poll_done` | `[QEMU]` hits recorded; the S158 conclusion — a separate channel-4 type-3 frame was missing |
| [`probe-s157-bootframes.json`](probe-s157-bootframes.json) | S157: breakpoints on the boot frames | `power_sm`, `ch10_receiver`, `key_decoder`, `init_0x1A0C`, `screen_slot5_input`, `set_pending_mask`; kernel_start/end snapshots | `[QEMU]` hits recorded; the last chain event is `set_pending_mask` 5 |
| [`probe-s157-svc13.json`](probe-s157-svc13.json) | S157: breakpoints on service 13 | `ch4_receiver`, `svc_flags`, `svc_process13 0x101f8f12`, `svc_msg13` | `[QEMU]` hits recorded |
| `boot-health-s162-z30sync.json/.log` | S162: control run after the workspace tree was synced with upstream z30-qemu | power/mask/calibration over virtual seconds | `[QEMU]` the startup window no longer completes: power 1, mask 1, LCD off, `boot_incomplete` |
| [`boot-health-s163-vsmoke.json`](boot-health-s163-vsmoke.json) | S163: a short stand smoke check | 4 state samples | `[QEMU]` power 1, LCD off, `boot_incomplete` with no execution error |
| `boot-health-s164-baseline.json/.log` (+ `edge`, `edge-toggle`, `repeat` with logs) | S164: 4 variants of OFF→ON frames per the qemu-expeed recipe (`run_variant.py`), first run in virtual time | the power trajectory 0/1→2→3→1, OSD | `[QEMU]` every variant ends at power 1 and OSD 720×480: the switch front and a status change do not produce the 2→4 transition |
| [`boot-health-s164-bridge.log`](boot-health-s164-bridge.log) | S164: the bridge launch variant | the bridge variables (`Z50_EXMCU_BRIDGE=47150`, 10 ms step) | `[QEMU]` the variant configuration log |
| [`s164-bridge-mcu.log`](s164-bridge-mcu.log) | S164: the MCU-side bridge log | lock-step, SoC↔MCU frames | `[UNI]` the lock-step holds (MCU 4000 ms = QEMU 4001 ms); the first EG frame — a version request "02.60.00 Z 50" — reached the MCU USART2 at 1210 ms; no answer yet (POWER-ON not finished) |
| `boot-health-s165-cosim.json/.log` | S165: a run with the live bridge | power/mask while waiting for the MCU replies | `[QEMU]` power 0, mask 7: EG waits for the MCU replies and does not proceed |
| [`s165-cosim-mcu.log`](s165-cosim-mcu.log) | S165: the MCU-side log on SPI | SoC↔MCU frames | `[UNI]` the MCU answered the version request with "02.10.00" (ch1) and sends initiative frames (ch15 type 0x13, ch16, ch13) — the first reply of the real STM32 firmware in the emulator |
| `s165-wake-trace.log…trace7.log`, [`s165-wake-1500.log`](s165-wake-1500.log), [`s165-wake-2500.log`](s165-wake-2500.log) | S165: MCU wake-up traces (Unicorn), 9 files | RAM/register writes (RCC, TIM10, NVIC, PowMg), periodic state snapshots up to 1500/2500 ms | `[UNI]` the traces located the three model bugs (TIM10 = the "PMIC check" `0x0802E3E8`; the timer CNT; the Unicorn 2.1.4 IT-block bug) — see [docs/exmcu-cosim.md](../docs/exmcu-cosim.md), §8.1 |
| `s166-pdaf-gen-probe.json/.log` | S166: a probe of the PDAF correction-map generator | the targets `generator 0x1025bec0`, `init_A/init_B`, `group_rect`, `item_get/store`; the `group_table`, `item_desc_0c`, `media_bank_0c` dumps | `[QEMU]` `item_get` hits recorded; the bytes of the group table and of the 0x0C item descriptor captured |
| [`boot-health-s167-nor-tg-sd.json`](boot-health-s167-nor-tg-sd.json) | S167: NOR + paired TG + SD | all 8 `boot_health` milestones | `[QEMU]` `passed: true`, power 4, mask 0, LCD/OSD configured (EG1630WO firmware, sha 39cbfe04…) |
| [`rec-ui-probe-s167-nor-tg.json`](rec-ui-probe-s167-nor-tg.json) | S167: the REC button probe | the forbid mask before/after REC, new files on a one-shot card copy | `[QEMU]` the mask 0x4000 before and after; REC does not start (rejected by the firmware, not an emulation error); the card mounts natively (NIKON001.DSC, /DCIM, /NIKON/Z_50) |

A sample emulator screen frame (S161b: the firmware OSD, REC crossed out):
[images/boot-health-s161b-screen.png](../images/boot-health-s161b-screen.png)
(embedded with a caption in [docs/usage.md](../docs/usage.md)).

## reports/open-gate/ — camera-side open-gate probes (2026-11-05)

15 small result files of the open-gate S96–S108 line (the walkthrough:
[docs/open-gate-compare.md](../docs/open-gate-compare.md), the comparison
images: [images/open-gate-compare/](../images/open-gate-compare)).
Important: these are the results of **camera** experiments driven over USB
(PTP/WPD) — not emulator results and not QEMU recordings; the repository keeps
them as hardware evidence of the camera behaviour the emulator models are
checked against (the encoder register protocol and similar). The wall photos
also serve as scene inputs of the `native_pipeline_probe.py` probe
([docs/archive/emulator/README.md](../docs/archive/emulator/README.md)).

| File | Run | What was measured | Outcome |
|---|---|---|---|
| [`filter-sweep-results.json`](open-gate/filter-sweep-results.json) | a resizer filter sweep (11 variants: t2-138, t2-75-nikon, t2-32-z6, t1-75, nikon-both, stock-308, start-38/50/14, imp-3446) | the residual ripple RMS and the period spectrum | `[CAM]` the best is `nikon-both` (RMS 0.502); `imp-3446` is far worse (RMS 11.1) |
| `grid-sweep-results.json/.log` | the T1 width sweep on S108 (4000/3968) | the period 28 and line levels | `[CAM]` T1 4000 + encoder 3280: p28 0.314 — the encoder width is the contributor |
| `grid-encoder-results.json/.log` | the encoder width 3280 vs 3328 | recording, period 28 | `[CAM]` 3280 records (p28 0.981); 3328 fails (`StartMovieRecord: PTP 0xa004`) |
| [`grid-row5.log`](open-gate/grid-row5.log) | the row-5 RAM edit + a 1:1 crop | the recorded picture | `[CAM]` row 5 does not change the recording; 3280×2160, 120 frames, 149.5 Mbps |
| [`preview-compare-strict.json`](open-gate/preview-compare-strict.json) | strict preview repeats: stock (step 0x20004) / box9 (0x20009) / box6 | liveness, 3 frame hashes, residual lines | `[CAM]` stock and box9 are live (lines 1.34–1.42); box6 is not live (`live: false`) |
| [`preview-compare-sweep.json`](open-gate/preview-compare-sweep.json) | a preview taps/coefficients sweep (6 variants of the 9/2 step) | taps, lines | `[CAM]` lines 1.26–1.47, live at 8–9 taps |
| [`preview-strict.log`](open-gate/preview-strict.log), [`preview-strict2.log`](open-gate/preview-strict2.log), [`preview-strict3.log`](open-gate/preview-strict3.log) | three series of strict preview runs | lines, liveness, record/stop commands | `[CAM]` stock 0.58–1.34; box12/box6 not live (`Stall: stopping`); recording starts and stops (`8193`) |
| [`s101-results.json`](open-gate/s101-results.json) | S101: live overrides of the writer fields (ctl/b370/b374/b398/all/150mbps) | ripple, bitrate | `[CAM]` the ripple 0.53 never changes — the `0x2006b370` group is refuted; b374 yields 1920×1080 |
| [`s105-results.json`](open-gate/s105-results.json) | S105: live sizes from a single build (a 3840+pasp, b 3280, c encoder 3840×2560) | MOV recording, bitrate | `[CAM]` a and b record (153.6 / 149.6 Mbps); c fails (WPD `0x800703E3`, no file) |
| [`s108-check.log`](open-gate/s108-check.log) | S108: the stable build check | MOV decoding, USB cycles, preview vs record | `[CAM]` 3 MOVs (3280×2160 23.98/29.97, 1920×1080), 5 USB cycles alive, preview vs record: scale 0.99, dy 6 |
| [`sensor-sweep-results.json`](open-gate/sensor-sweep-results.json) | a sensor input-width sweep (w28…w308, a26…b32) | row lines, brightness | `[CAM]` the narrow windows 26/28/38 have almost no row lines (0–2) |

## Provenance

- workspace: [`emulator/reports`](../workspace-2026-12-16/reports/) — the source set of run reports (426 files) these samples were curated from.
- workspace: [`emulator/hardware-evidence/open-gate`](../workspace-2026-12-16/hardware-evidence/open-gate/) — the source folder of the open-gate camera results (copies: [`open-gate/`](open-gate/), images: [../images/open-gate-compare/](../images/open-gate-compare)); the full log of that series, `run-tests-20261105.log`, stayed in the working kit.
