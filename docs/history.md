# History of the Z50 emulator and patched-firmware experiments

[Русская версия](history.ru.md)

This page is the complete chronology of the patched-firmware (EG builds `S…`)
and emulator work on the Nikon Z50, reconstructed from the two append-only
research logs of this project (see
[archive/raw/README.md](archive/raw/README.md)). One row per build: what was
changed, how it was verified, the outcome, and what it led to. Builds are
grouped into periods by date of their decisive verification. The S157–S167
rows were additionally restored from the session status documents and run
reports kept in the repository
([archive/project/README.md](archive/project/README.md),
[../reports/](../reports)): the verbatim log copies end at S154d.

## Status legend

| Tag | Meaning |
|---|---|
| `[CAM]` | confirmed on the physical camera (log lines, files, photos) |
| `[QEMU]` | executed by real firmware code in QEMU |
| `[UNI]` | executed in Unicorn / host stand with stub services |
| `[STATIC]` | derived from image bytes / disassembly / decompiled C — not executed |
| `[HYP]` | hypothesis, unverified |
| `[PLANNED]` | planned, not done |

## Scope

- The preserved logs contain dated entries from **2026-10-30** (first
  hardware verification of the quality builds S11/S13) to **2026-11-16**
  (emulator screen/input session S154d); the S157–S167 rows are dated from the
  status documents and the run-report file stamps and carry the chronicle up
  to **2026-11-23** (the S167 run). Earlier quality builds (S5, S7, S8)
  appear without their own dates.
- Build numbers **S113–S125, S132–S153 and S155–S156 are absent** from the
  preserved sources; S122 is mentioned only in passing (as the base of S126).
  Their history is outside these sources.
- Verification classes are taken from the logs: a `[CAM]` row always means a
  hardware run was recorded; `[QEMU]`/`[UNI]` results are explicitly not
  camera results.

---

## 2026-10-30 — quality menu and long recording (S5…S13)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S5 | Long-recording build | `[CAM]` (owner report) | recording past 30 minutes reported | direction merged into the S8/S10 line |
| S7 | NORMAL-quality build | `[CAM]` | NORMAL recording failed | superseded by S8/S10 |
| S8 | 4K NORMAL build (`a5c5a819…`) | `[CAM]` | 4K NORMAL also fails | hook removed in S10 |
| S10 | `EG1630SA.BIN` (`03eef9b5…`) — S8 without the hook, 4K both 180/150 | `[CAM]` | 4K NORMAL still fails ("Запись отменена"); 4K HIGH and 1080p NORMAL record (MOV and MP4) | quality coercion identified as the cause |
| S11 | `EG1630SB.BIN` — keeps the 4K quality coercion (0x1014cdb6 derives 0x151c and forces HIGH=1 in 4K; removal attempt 0x1014cdfa undone) | `[CAM]` 2026-10-30 | VERIFIED: 4K NORMAL `DSC_0020` 134.5 Mbit/s, 4K HIGH `DSC_0022` 167.3 Mbit/s (H.264 High@5.1, 29.97p) | coercion rule became permanent; bitrate reference for later work |
| S13 | `EG1630SD.BIN` (`b3cb6829…`) — three-row quality menu (High/Normal/Low) with labels on first open | `[CAM]` 2026-10-30 | VERIFIED: all three values record | S13 became the reference build (its QEMU trace: 1003 MMIO writes; later the "no line rows" baseline) |

---

## 2026-10-31 — first open-gate attempts (S14…S19)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S14 | `EG1630SE.BIN` (`44bd4e23…`) — 1080p type-3 experiment (photo-LV readout for movies) | `[CAM]` | FAILS: 1080p preview alternates normal/black, no 1080p file, recovery only via battery pull; photo and 4K unchanged | bisected into S14A/S14B |
| S14A | `EG1630SH` (`f7c774c0…`) — only 0x10101672 changed 5→3 | `[CAM]` | preview blinks/hangs | — |
| S14B | `EG1630SI` (`f3b0380c…`) — only 0x10101694 changed 9→3 | `[CAM]` | preview fine; recording green/purple and shrinking; stop needs battery pull | base of S18 |
| S16 | (`305a683b…`) earlier variant | `[CAM]` | REJECTED — photo-LV regression; preserved separately with a warning | never flash |
| S16-r1 | `EG1630SG.BIN` (`aeb9739c…`) — capture packets + ISP fix | `[CAM]` | FAILS exactly like S14 → the fault is elsewhere (sensor timing / statistics / LV display / encoder), not proven which | `pipeline_consistency_lab.py` introduced |
| S17 | (`81fb83ba…`) | `[STATIC]` | superseded by S18 | — |
| S18 | `EG1630SK.BIN` (`5272590c…`) — S14B + S16 packet/ISP hooks + photo-LV statistics record at 0x10175078 | `[CAM]` | all three stages consistent, yet FAILS like S14B → the 3-stage lab is necessary, not sufficient | next: post-ISP geometry table 0x113691e0; buffer readers mapped (0x10125248, 0x10126074, 0x101271c4); lab checks buffer 0x1b and matches all 5 hardware results |
| S19 | `EG1630SL.BIN` (`ebdf01ff…`) — post-hooks on both builders returning native photo-LV output for 1080p record type 3; 45 tests | `[CAM]` | FAILS like S14B/S18 → three builds with identical symptom: native configuration agreement does not predict hardware; green/purple = Y with zero/garbage chroma, likely no frames written at all | blind alignment patches stopped; on-camera evidence (SD loggers / USB service reads) required |

---

## 2026-10-31 — on-camera diagnostic loggers (S20…S32)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S20-diag | `EG1630SM.BIN` (`6b818f75…`, +352 bytes) — logger after 0x10126074 writing `A:\WD<m><id>.BIN`; file API addresses from the ha1vk Z50 patch | `[CAM]` | movie mode hangs after the first log write; appended bytes ARE loaded and the file API works; real 4K state (area 2, buffers) matches the emulator | logging approach proven; S20-r1 narrows the gate |
| S20-r1 | `EG1630SN.BIN` (`2d77abdb…`) — logs only the 1080p record branch (`WD11B.BIN`) | `[CAM]` | 4K works, 1080p record hangs; all S15–S19 guards TRUE, buffer 0x1b rewritten to photo layout → hooks DO fire on hardware ("hooks never fire" REFUTED); the aligned configuration still fails | cause lies in unconfigured/unmodeled stages |
| S21-diag | `EG1630SO.BIN` (`6039e4e7…`, +2732 bytes) — logger + 1251 capture registers (firmware-written only per QEMU traces) | `[CAM]` | both log files written, then BOTH 4K and 1080p hang (do not reuse S21 for normal tests); 116/1251 registers differ; KEY: TG window 0x2006123c = 3174 rows (4K) vs 1058 (1080p); RAW 0x2006850c = 5600x3174 vs 5600x1058 → at buffer-config time the sensor still delivers the stock band | writers identified: 0x100d97be (TG), 0x101159d8 (RAW); caveat: snapshot may predate record-time TG reprogramming |
| S22-diag | `EG1630SP.BIN` (`d6c97daf…`) — dumps the request, cfg 0xc296e8b8, all 24 sensor mode records | `[CAM]` | 4K works, 1080p fails as before; sensor mode table extracted (mode 13 = 5600x3174 4K; 15/17 = 5600x1058 1080p; 19 = 1864x1242 photo LV; 21 = 5600x3728 with 4K line timing) | lab models the sensor stage from this table; request type at 1080p record = 6 |
| S23 | `EG1630SQ.BIN` (`5f993000…`) — sensor table columns 14/15 → modes 18/19 + preview type 5→3; 51 tests | `[CAM]` | FAILS: entering 1080p movie mode shows a black window and the Nikon "turn off and on again" error; camera responds to power-off; photo works → firmware detects a capture error with sensor mode 19 in movie timing | DO NOT SHIP; mechanism analysed in S23-diag |
| S23-diag | `EG1630SR.BIN` (`a733ca2e…`) — logger gate 1080p preview/record + 133 registers + sensor block; 52 tests | `[CAM]` | same error, NO log written → the error precedes the buffer builder; correction tables are keyed by request type → mode 19 under request 6 is inconsistent; lab rule: sensor mode must equal its request column; owner recovery trick: enter the menu quickly at power-on to switch movie size back to 4K | — |
| S24 | `EG1630SS.BIN` (`568bd592…`) — 0x1011e122 `movs r0,#6 → #8` (1080p movie request = photo LV type 8) + preview type 5→3; 52 tests | `[CAM]` 2026-10-31 | FIRST OPEN-GATE FRAMES: 4K fine; 1080p records `DSC_0035.MOV` 1920x1080 29.97p with audio; even frames = full 3:2 sensor squeezed to 16:9, odd frames = garbage → one ping-pong buffer still laid out the old way | PC desqueeze tool [`open_gate_fix.py`](../workspace-2026-12-16/tools/open_gate_fix.py); builder sweep → buffers 0x22/0x24 examined in S25 |
| S24-diag | `EG1630SU.BIN` (`a0e4141c…`) — logger buffers 0x1b/0x2c + pool table + 64 KiB heap window; 55 tests | `[CAM]` | only WD11B written; pool table facts recorded; buffer 0x1b = 2 slots (ping-pong, later corrected: post-record state) | — |
| S25 | `EG1630ST.BIN` (`fbbb7f7b…`, +200 bytes) — post-hooks giving photo-LV geometry under builders 0x22/0x24; 54 tests | `[CAM]` | WORSE: preview freezes; recording alternates the same frozen good frame and garbage → 0x22/0x24 take part in frame updates, but photo-LV geometry there stalls the pipeline; garbage hypothesis NOT confirmed | best open-gate build remains S24 |
| S26-diag | `EG1630SV.BIN` (`72553e2a…`) — S24 + background T-Kernel logger task (intended: pool + 4x64 KiB pixels to `WT<s>.BIN`) | `[CAM]` + `[QEMU]` | FAILED: no WK/WT/WD logs; native QEMU reproduces the root cause — 0x10035e70 is `tk_chg_slt`, NOT `tk_sta_tsk`; task created but never started; repeat creation → 0xffbb0000 | historical builder/test preserved; not a working logger |
| S27-diag | `EG1630SW.BIN` (`beaedc25…`) — correct task start 0x10036444, per-slot TA_ONAME names, bounded `WT<s>.BIN`; native QEMU `diag_task_probe` with real kernel + FAT/SD; 64 tests | `[QEMU]` + `[CAM]` | QEMU: two lifecycles, 530800-byte WT, eight synthetic windows matched; camera 2026-10-31: logger task WORKS (WKC/WKD + WTC/WTD) but files closed only when the clip ended; both 0x1b slots stride 1392, slot1 = scene, slot0 = vertical streaks; frame analyser: S27 `DSC_0036` identical to S24 `DSC_0035` (18–19 distinct frames, ~5 fps) → "S24 even frames = 14.985 fps live" was WRONG; T-Kernel lesson: standards describe candidate APIs, not Nikon ABI; never present fixture tests as native task/SD success | byte-level ABI check [`audit_tkernel_abi.py`](../workspace-2026-12-16/tools/audit_tkernel_abi.py) preserved |
| S28-diag | `EG1630SX.BIN` (`942e3603…`) — single WLSAMP task, 128 x 33 ms memory samples, native cache clean+invalidate, `WS<s>.BIN` | `[QEMU]` + `[CAM]` | camera: bright vs dark 1080p identical → exposure hypothesis REFUTED; all 128 samples show 0x1b not in use → gate 'fhd' fires at record STOP; WSC header 'completed' stale (dirty cache line vs SD DMA) | — |
| S29-diag | `EG1630SY.BIN` (`bb2d1082…`) — 560 x 33 ms, per-slot named files, cache clean before write | `[QEMU]` + `[CAM]` | 0x1b slot memory = fill pattern until record stop; 0x20 in use but its slot memory never written → preview/record frames do NOT pass through 0x1b/0x20 pool memory; earlier ping-pong conclusions described post-record state | live buffers still unknown |
| S30-diag | `EG1630SZ.BIN` (`b9ee2b1c…`) — 24 x 0.8 s snapshots of all 50 pool entries + fingerprints; 80 tests | `[QEMU]` + `[CAM]` | no pool id showed changing memory; words 9/10 are NOT descriptor pointers for most ids; always in use: 0x23/0x27/0x28/0x2c (bases 0x8xxxxxxx); 4K record allocates 0x20 (~10 s), 1080p never | emulator `mmu_probe` correction: gdbstub DOES translate; `Z50_CAPTURE_TRACE`/`Z50_CAPTURE_POLL`; `photo_safety_probe` introduced (required before giving any diag EG to the owner) |
| S31-diag | `EG1630T0.BIN` (`13ac684b…`) — per-slot fingerprints of all pools incl. 0x8xxxxxxx; 87 tests | `[QEMU]` + `[CAM]` | 0x8xxxxxxx reads are SAFE on camera; 1080p: pools change for ~9 snapshots then ALL stop together (~4 s into open-gate recording) and restart after stop → whole capture pipeline stalls; 4K stays live; 0x1b pool base differs by mode | — |
| S32-diag | `EG1630T1.BIN` (`2267273c…`) — 33 ms x 240 write-rate sampler for 16 live pools; 92 tests | `[QEMU]` + `[CAM]` | 4K: all pools ~30 writes/s; 1080p: sensor/stats/0x1b/0x1c/0x22–0x24 also 30/s for ~47 samples, then ALL stop at once → the loss is at the 1080p encoder side (5 new frames/s, smeared odd frames, backpressure) | — |

---

## 2026-10-31 — sensor chain and the sensor window (S33…S48-diag)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S33 | `EG1630T2.BIN` (`b527ffac…`) — mode table 0x119a9f2e columns 12/13 → 20/21 (mode 21 = mode 13 with 3728 rows) | `[CAM]` | 4K 24/30p and 1080p all live, no error; whether mode 21 applied was unknown → S33-diag | correction-group mismatch lab rule added (S23 conflict stays) |
| S33-diag | `EG1630T3.BIN` (`59d1a67d…`) — S22 logger + TG 0x20061230..3c + RAW + S33 table | `[CAM]` | mode 21 APPLIED in 4K: TG 0x2006123c = 3728 rows; RAW 0x2006850c stays 5600x3174; capture full size from 0x1017fc28 (movw 0xc66 serves readout types 4 and 8) | led to S34 |
| S34 | `EG1630T4.BIN` (`acb5e858…`) — that movw #0xc66 → #0xe90 (full-height capture) | `[CAM]` | 1080p/4K30/4K24 live; 4K field of view == 1080p → the 0x1017fc28 edit has no visible effect; QEMU never writes 0x2006123c/0x2006850c (LV not configured) → no picture test possible | S34-diag dumps the TG/RAW words |
| S34-diag | `EG1630T5.BIN` (`1b863a7d…`) — stop logger, 36 words TG/RAW | `[CAM]` | TG in mode 21 but the RAW block still carries mode-13 geometry; sensor setting block chosen by request type at 0x1011b69a (tbb table mapped) | led to S35 |
| S35 | `EG1630T6.BIN` (`f0938ac8…`) — tbb[5] 0x13 → 0x11 (4K uses the req-9/mode-21 block) | `[CAM]` | all live; 4K == 1080p field of view → still no open gate | RAW source traced further in S35-diag |
| S35-diag | `EG1630T7.BIN` (`3d3cd86e…`) — S35 + S34-diag logger | `[CAM]` | RAW block unchanged; RAW writer 0x101159d8 has no static caller in EG (runtime-built call) → hook the entry | EG image region proven READ-ONLY for the CPU (Data abort on guest store) |
| S36-diag | `EG1630T8.BIN` (`d8126be2…`) — hook at 0x101159d8 (trampoline to scratch RAM, armed by movie preview, dumps `WHK<z>0.BIN`) | `[QEMU]` + `[CAM]` | 4 calls of 0x101159d8, all from one dispatcher; r1 = sensor context; RAW struct = mode-13 fields (x56, y186, 5600, 3174) | led to S37 (rewrite the struct) |
| S37 | `EG1630T9.BIN` (`037afd4d…`) — hook rewriting r1 (56,186,5600,3174) → y190/rows3728 on a stack copy | `[QEMU]` + `[CAM]` | camera: all clips live, 4K vs 1080p corr 0.96, scale 1.00 → no visible open gate; unknown whether the hook matched | S37-diag decides |
| S37-diag | `EG1630TA.BIN` (`76f4a5f9…`) — stop logger + S37 hook | `[CAM]` | HOOK FIRES on camera (RAW dump 5600x3728) → RAW captures full height but the video FOV is unchanged → the crop is downstream (ISP window 3976x2236, statistics 5600x3174, or later) | upstream z6-qemu SDES model (local since 2026-10-24) ported as opt-in `Z50_SDES_MODEL=1`; "OPEN-GATE-RU steps 35–37" conclusions voided (byte-order fixture bug) |
| S38 | `EG1630TB.BIN` (`bb590de7…`) — sensor-output/statistics table 0x11d9c210 records 6/7: H 3174 → 3728 | `[CAM]` | NO change (corr 0.997) → the table is 3A/statistics only | next: wider ISP register scan |
| S39-diag | `EG1630TC.BIN` (`2f96d654…`) — 4632-register stop logger (TG, 0x2006xxxx, 0x2038/0x203c blocks) | `[CAM]` | resizer input still 3174 rows at 0x20069d00/0x20069e78; writers via runtime stubs mapped to T1/T2 records (0x10100efa → 0x10115636; 0x10100f24 → 0x10115704); `read_diag_s20` fix (logs without a sensor block ignored `--registers`) | T1/T2 = ISP stage tables |
| S40 | `EG1630TD.BIN` (`cc7833b2…`) — T1/T2 types 4/8 input H 3174 → 3728 (8 bytes) | `[CAM]` | all live; FOV unchanged → across S33–S40 the picture never even SHIFTED: if RAW really held 3728 rows, a resizer taking ~3175 rows would move the picture ~9% → sensor itself still outputs the 3174-row band `[HYP]` | decisive test needed on the sensor side |
| S41-diag | `EG1630TE.BIN` (`4eb4e882…`) — S39-diag + S40 tables | `[CAM]` | S40 table edit REACHES the resizer (0x20069d00/e78 = 3728) yet FOV unchanged; full RAW is not stored (ISP channel holds post-resize Bayer); VERTICAL RESIZE STEP found: 0x10115704 writes 0x20069ed4/ee8/eec from T2 +0x64..+0x6c — photo 4/1, 4K preview 4/1, 1080p 1/1, 4K record 7/5 → this is why S40 changed nothing (resizer used 2268*7/5 = 3175 rows) | vertical step experiments S42/S43 |
| S42 | `EG1630TF.BIN` (`d4a5ae99…`) — T2 type 8 numerator 7 → 8 (8/5 step, consumes 3629/3728 rows) | `[CAM]` | only 1080p written; 4K record pink screen, no file → the step edit takes effect and breaks the pipeline | stall analysed in S43-diag |
| S43-diag | `EG1630TG.BIN` (`93a1f787…`) — S41-diag + step 8/5 | `[CAM]` | with 8/5 the resizer STALLS after ~10 output lines (line counter 10, engine stuck); filter fields are precomputed per mode — Z50/Z30/Z7 tables contain NO 8/5 record; NikonFirmwarePatch Z8 open gate reviewed: N-RAW only, heights-only changes, not portable to Z50 (ARMv7 Thumb) | next: Z6 records |
| Z6 C3.80 | downloaded 2026-10-31 with the owner's EULA consent; decrypted (`eg1620_038000` = z6-qemu MAIN) | `[STATIC]` | Z6 resizer records: 4K FX step 3/2 (3412→2274, a=15, b=280); also 2/1, 4/1, 4/3, 1/1 — no 8/5; hypothesis: a follows the step, b the output width | records reused in S44/S45 |
| S44 | `EG1630TH.BIN` (`f30261b8…`) — T2 type 8 step 3/2, a=15 (Z6), b=492 kept | `[CAM]` | only 1080p; 4K pink, no file (step+a only, without the coefficient blocks) | T2 record structure decoded (phase setup + two coefficient blocks per Bayer row parity, coefficients /128) |
| S45 | `EG1630TI.BIN` (`76feed2f…`) — the four T2 ranges copied from the Z6 C3.80 4K FX record (3/2) | `[CAM]` | FIRST WORKING FULL-HEIGHT ISP CHAIN: 4K30/4K24/1080p live; 4K vertically squeezed ~14/15; PINK band from row ~2028 → PROVEN: TG/RAW/ISP/encoder carry 3728 rows but the SENSOR still reads the 16:9 band (empty rows 3174..3727) | next: sensor vertical window = serial setting blocks |
| S46-diag | `EG1630TJ.BIN` (`926b8974…`) — dumps the sensor setting blocks (blob2 +0xae3c0..+0xd6be0) | `[CAM]` | blob2 blocks are NOT register lists: per-column black-level/offset calibration; no 3174/3728 anywhere; sensor commands go over serial ch8 (0x2c0a0800); FIFO filler 0x1006990c is hookable | ch8 journaling in S47-diag |
| S47-diag | `EG1630TK.BIN` (`e6a41076…`) — hook 0x1006990c journaling ch8 transactions (pre ring + post slots) | `[QEMU]` + `[CAM]` | QEMU: 171/171 ch8 MMIO writes identical, journal = the 14 sent frames; camera: 1261 transactions, 4K sensor setup burst (1088–1122) with the full register list; no 3174/3728 visible (exposure group per frame) | linear journal in S48-diag |
| S48-diag | `EG1630TL.BIN` (`5c77e703…`) — 64 KiB linear journal at an unused pool, exposure regs skipped | `[CAM]` 2026-11-01 | 227 setup frames captured; SENSOR WINDOW FOUND: register 0x0000 (24-halfword frame), LE16 at data +10 = first row, +12 = rows: photo LV 106/1132, 4K 308/3174 | window rewrite in S49 |

---

## 2026-11-01 — full height achieved: window, filters, muxer (S49…S61)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S49 | `EG1630TM.BIN` (`7cbecc82…`) — ch8 hook: window transaction (308,3174) copied to RAM as (31,3728); QEMU probe pass (FIFO drain unmodeled, honest stall) | `[QEMU]` + `[CAM]` | PINK BAND GONE (the sensor window register works); 4K vertical scale ~0.94, more scene at the top; NEW: magenta cast + vertical purple streaks (hypothesis: odd start 31 swaps Bayer rows) | even start in S50 |
| S50 | `EG1630TN.BIN` (`812a440a…`) — S49 hook with start 32 (even) | `[CAM]` | FIRST CLEAN OPEN-GATE 4K: no pink band, no cast, no streaks; vertical scale 0.94 (14/15), ~6.4% more scene height than stock; coverage ~91% of sensor height (resizer 3/2 uses 3402 of 3728 rows); desqueeze tool [`desqueeze_open_gate.py`](../workspace-2026-12-16/tools/desqueeze_open_gate.py) | resizer filter model built; full height needs a larger step |
| S51 | `EG1630TO.BIN` (`c9da9a74…`) — computed 8/5 filter (P 5, a 17, b 492): 3629/3728 rows (97%), desqueeze x7/8 | `[CAM]` | computed 8/5 filter WORKS: clean, vertical scale 0.86 (~7/8), 97% sensor height → the resizer filter model is validated on camera for a non-Nikon step | 100% attempts S52/S53 |
| S52 | `EG1630TP.BIN` (`65d8cc71…`) — computed 5/3 + T2 out 2236 + ISP crop y 0 → 3727/3728 rows | `[CAM]` | only 1080p; 4K record = garbage/crash → other consumers expect 2268 (lesson: all heights must agree); resizer writer copies 24 coefficient bytes per block, not 16 | height attempts bounded |
| S53 | `EG1630TQ.BIN` (`89025282…`) — computed 23/14 filter (7 phases), out 2268 | `[CAM]` | blue artifacts, partial hang, battery pull → the resizer accepts ≤5 phases (Nikon uses 1/3/5); with out 2268 and P ≤ 5 the max step fitting 3728 rows is 13/8 (98.9%) | 13/8 in S54 |
| S54 | `EG1630TR.BIN` (`94465eae…`) — computed 13/8 filter (4 phases, a 17, b 492) | `[CAM]` | WORKS: 13/8 accepted; 4K24/4K30/1080p live, clean; FOV scale_y 0.88 → best proven height (~98%); becomes the base build for later series | phase-limit rule: 1/3/4/5 ok, 7 fails |
| S55 | `EG1630TS.BIN` (`cabf5b72…`) — 5/3 + ISP row-5 crop offY/2 8→0 (out 2268 / crop 2236 kept) | `[CAM]` | only 1080p works; 4K hangs → the resizer must not read input rows beyond 3728 even for cropped output rows; with out 2268 and P ≤ 5 max step is 13/8 → S54 stays final best height | proportions next: MOV header (pasp) |
| S56-diag | `EG1630TT.BIN` (`d796e6d3…`) — dumps a GUESSED 0x24070000 encoder block | `[STATIC]` | REJECTED by the log itself: no evidence it is the encoder — DO NOT give to the owner; also fixed: EG base for scans is 0x10020000, not 0x10000000 | MOV muxer analysed statically instead |
| MOV muxer | static analysis: avc1 entry writers 0x102c23c4/0x102c2506 (byte-exact reproduction in QEMU), 'colr'/'gama' boxes, setter 0x102c237c, MP4 nclx | `[STATIC]` + `[QEMU]` | avc1 entry reproduced byte for byte natively | pasp substitution in S57 |
| S57 | `EG1630TU.BIN` (`98505d84…`) — tag 'gama' → 'pasp' 56:65, gated on the open-gate RAW size word (0x0e9015e0), else stock; discarded first build S57-r0 (unconditional pasp) not used | `[QEMU]` + `[CAM]` | WORKS: pasp 56:65 only in 4K files; 1080p stock | owner wants a REAL 3:2 coded size + 100% instead of pasp (drives S88…S94, S105+) |
| S58-r1 | `EG1630TV.BIN` (`ecfe5fc0…`) — video-only 0x1b task logger (`W58<P|R><size>.BIN`) | `[CAM]` | only R files (fires at record stop), all complete; resource 0x3b = 1474560 B at 0xc9700000, same in all modes; AVC param pointer freed at snapshot → no encoder params | movies of S58–S60 later shown to be effects-mode artifacts |
| S59 | `EG1630TW.BIN` (`95506922…`) — ISP width fields 3328 (probe) | `[CAM]` | shot in the "Photo illustration" EFFECTS MODE (posterized, slideshow fps) → liveness is NOT a firmware result; S59 4K stays 3840x2160 | repeat in normal modes |
| S60 | `EG1630TX.BIN` (`bd435a04…`) — all movie-chain widths 3328 incl. strides/encoder/table; Unicorn tests per patched block | `[CAM]` | in normal mode: records 3328x2160 and plays, but manual-feature scale x2.01 == 3840/1920 → S60 4K is a CROP of the same 3840 picture, not a 3:2 rescale; thin line glitches | encoder width patch works; final ISP scale set elsewhere (size table found → S61) |
| S61 | `EG1630TY.BIN` (`ab38843b…`) — central size table 0x1136b1b4/0x1136b1c0 width 3328 | `[UNI]` | lookup returns 3328x2160; never camera-verified alone (S62 failed; bisection incomplete) | superseded by later series |
| EG ATLAS | SQLite index of the EG image (functions/calls/literals/strings; 167 Nikon source-file strings label 641 functions) | `[STATIC]` | query tooling ([`eg_atlas.py`](../workspace-2026-12-16/tools/eg_atlas.py)/[`eg_query.py`](../workspace-2026-12-16/tools/eg_query.py)) | used before every manual xref scan |
| GHIDRA | rented analysis server: QUICK export 31713 functions (1.7 min); FULL run 47052 functions (47007 decompiled, 393382 refs) after the 2G-heap fix | `[STATIC]` | server-research: 40409 constant-address register stores (mmio_flow); diffexec C final: only 0x101271c4 and 0x10127b68 depend on the 4K width; B: Z30/Z6/Z7 matched (size-table counterparts; no 3:2 movie size anywhere) | prefer ghidra-full over ghidra-quick; server destroyed afterwards |
| T1 found | horizontal polyphase resizer record (table 0x1136e4dc; Z50 4K record type 8: 5600→4000 = 7/5, 5 phases); writer 0x10115578 | `[STATIC]` | layout matches in Z30/Z6/Z7; stock horizontal 7/5 coefficients == vertical 7/5 family | horizontal 13/8 attempts in S62+ |

---

## 2026-11-01…02 — horizontal width attempts (S62…S68)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S62 | `EG1630TZ.BIN` (`e4273600…`) — S61 + T1 type 8 = 13/8 filter, out W 3446, ISP row 5, encoder 3328 | `[CAM]` | FAILS: 1080p records; 4K24 freezes on a static frame; 4K30 black screen, battery pull | bisect S63 |
| S63 | `EG1630U0.BIN` (`7d925627…`) — S54 + only the S62 T1/T2/row-5 edits | `[CAM]` | FAILS like S62 → the resizer width 3446 / horizontal 13/8 itself breaks 4K (not S61) | S64-diag with logs |
| S64-diag | ctl `EG1630U1.BIN` (`ef445f5e…`) = + S54 T2 13/8 (width 4000); test `EG1630U2.BIN` (`4dcd2e6f…`) = + width/row-5 edits | `[CAM]` | ctl: pink bottom, slideshow, reboot; test: white-pink screen, battery pull; the whole resizer block reads 0 (reset) → the resizer rejects horizontal 13/8 and/or width 3446 | split into S65a/S65b |
| S65a | (`722cb9fb…`) — S54 + T1 13/8 filter only (width 4000) | `[CAM]` 2026-11-02 | FAILS (pink 4K) | T1 RULE discovered |
| S65b | (`98a6922b…`) — S54 + width 3446 only (7/5 filter) | `[CAM]` 2026-11-02 | FAILS (pink 4K) | T1 RULE discovered |
| T1 RULE | all Z50/Z30/Z6/Z7 records: phases of a block occupy contiguous coefficient slots, total S = 2*step*P; tail byte +0x176 == S; a = +0x174 9..12, +0x175 = 8; P: 13/12→6, 4/3→6, 7/5→5, 3/2→4, 2/1→3, 3/1→3, 4/1→2 | `[STATIC]` | S63/S65a/S65b kept tail 14 with a 13-slot filter → mismatch in each | S66 fixes the tail |
| S66 | `EG1630U5.BIN` (`0c987a9d…`) — S63 + tail 14 → 13 | `[CAM]` | pink 4K, hang, no file | S66-diag shows progress |
| S66-diag | `EG1630U6.BIN` (`f4c007c5…`) — diag variant with tail 13 | `[CAM]` | PROGRESS: resizer no longer reset (line counter 8, DMA runs) but the next stage stays 4000 wide → descriptor branch hard-codes movw 6000/4000/2268 at 0x101245da..e2; third table T3 0x1136e828 noted | S67 patches the buffer branch |
| S67 | `EG1630U7.BIN` (`33f7be83…`) — S66 + stride 5184, width 3446, size 0xb36700 | `[CAM]` | pink/green screen, display off, battery pull, no file | S67-diag |
| S67-diag | `EG1630U8.BIN` (`769d4e71…`) — diag variant | `[CAM]` | all stages 3446 wide; ISP bit 0x100 GONE, but IMP1 0x203c0000 entirely unconfigured; resizer stops at 8 lines | upscale hypothesis tested by S68 |
| S68 | `EG1630U9.BIN` (`42576938…`) — S62 + tail 13 + S67 buffer (encoder/table 3328) | `[UNI]` | 10 tests; camera pending → S68-diag | — |
| S68-diag | `EG1630UA.BIN` (`e4f3acc3…`) | `[CAM]` | hangs on a static frame; same IMP1-unconfigured state → encoder-upscale hypothesis REFUTED; remaining suspect: IMP tile split or another IMP1 precondition | owner: ~70 blind flash cycles unacceptable → USB debugger first |

---

## 2026-11-02 — USB debugger and the IMP fault (S69…S77)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| USB research | PTP stack mapped: runtime op table 0xc29250f4; service channel (NikonUnlock, MIT) confirmed in stock Z50: ops 0x94FD/0x94FE/0x94FF, sub-command table 0x1138a154 (161 records; F001 enter service, F02D/F02E read/write item, F030 commit); debug opcodes FEE0–FEFF free; PC side = WPD/MTP vendor commands (no driver) | `[STATIC]` + `[CAM]` | host STEP 1 tools built and WPD-verified without a camera; on camera: liveview 640x360 JPEG and GetEvent work; D1F0 app-mode flag behaviour mapped | service-channel dispatch fully mapped the same day |
| S69-dbg | `EG1630UB.BIN` (`a72b1f4a…`) — S57 + op table relocated to 0x11e13a30 + READ-ONLY sub-commands FEE1/FEE2/FEE0; gate setting 0x2100 (unverified discriminator) | `[QEMU]` + `[CAM]` | boots, 73 ops; USB 4K24 record identical to S57; MOVIE GATE VERIFIED via PTP D1A6/D0A4; D1A6 readable in photo too → the 0x2100 gate stays unverified → S70R must gate on setting 0x158e == 1 | superseded by S70R |
| S70R | `EG1630UC.BIN` (`1c3f76fb…`) — third-party kit reproduced byte-exact; gate 0x158e; read-only | `[CAM]` | FEE1 gate 1; live FEE2/FEE0 reads in preview AND during recording (quick 0.2 s, full 4–5 s, no hang); USB records 4K24/4K30/1080p30; D0A0 movie size settable over USB; IMP1 configured only in 4K record | becomes the debug base; IMP tile rule refined |
| Kit v9 | third-party emulator kit ported (fragmented sensor packets, 0x82 reads, T1 filter + span check, out-channel addresses, frame DMA device, pipeline_v9) | `[QEMU]` | acceptance on rebuilt QEMU `d70c603f…`: 179 tests pass 0 skip; S13 default trace 1003 writes; native pipeline S54 frames 5600x3728→4000x2268; S62 stalls at 10 lines (== camera) | — |
| S71 | `EG1630UD.BIN` (`8b299ff2…`) — S70R + the 30-byte S54→S67 width runs (Unicorn test `S71OnUsbDebugger`: native chain == S67, S70R/S57 words kept) | `[CAM]` | camera not enumerated at first (cause unknown), then verified; 1080p30 records; 4K30: PTP STAYS ALIVE through the failure — live debugging works; resizer line counter stuck at 8; output-channel/IMP setup diff recorded | dual-IMP analysis |
| IMP job service | static: 4K record always uses DUAL IMP (cfg+0xcc condition), service 0x100e215c setup/run/release; live S71 4K30: the dual job ended after the first frame start (idle callbacks) | `[STATIC]` + `[CAM]` | S71 1080p30 baseline: single IMP, job loop alive | same capture needed on working S70R |
| S72 | `EG1630UE.BIN` (`3b349a0c…`) — S71 + dual tile count forced to 6 (Unicorn test `S72DualImpTiles`) | `[CAM]` | 4K30 fails exactly like S71 with 6 tiles written → tile hypothesis REFUTED; EVERY 4K width != 4000 tried (S63, S65b, S66, S67, S71, S72) stalls the resizer at ~8 lines | stall analysis |
| Stall analysis | USB full dumps: 0x2006953c = out W*H*1.5 is STATUS (read by 0x10115332), not a skipped write; all config words in the failing S71 equal the expected 3446 values → "setup aborts after stride/width" was WRONG; all failing builds kept vertical b = 492 from the 4000-wide record; in Nikon tables b depends on output width (Z6 4/1: b ≈ 6499 − 4*W) | `[STATIC]` + `[CAM]` | leading hypothesis: b is a line-buffer parameter that must change with width | live b override in S73 |
| S73 | `EG1630UF.BIN` (`8b9d273f…`) — S72 + FEE3 (movie-gated) write-one-word + hook at the vertical resizer writer 0x10115704 (OVR record copy + {offset,value} patches) | `[CAM]` | armed b = 738 → RESIZER NO LONGER STALLS (line counter reaches 2268); EndMovieRecord 0x2001 but no ObjectAdded event; dual IMP job still ends → b WAS the cause of the 8-line stall (S63…S72) | IMP dual job is the next fault |
| S74 | `EG1630UG.BIN` (`4d0244bb…`) — S73 with the native tile split restored (4 tiles) | `[CAM]` | same failure → tile count is NOT the cause; remaining suspect: horizontal upscale 3446 → 3840 after IMP | width runs of S54→S61 |
| S75 | `EG1630UH.BIN` (`84ec8ea0…`) — S74 + the 15 S54→S61 one-byte runs (width 3328) | `[CAM]` | LV during 4K record shows a REAL scene; but IMP service callbacks idle at 0.3 s, IMP1 size 0; USB stack hung after stop | release snapshot needed |
| S76 | `EG1630UI.BIN` (`2004daaf…`) — S75 + hook at IMP release 0x10110c30 (once, armed: stack snapshot to 0xd0396100) | `[CAM]` | first run: FEE0 bulk reads hang PTP (workaround: FEE2 16-byte reads); run 2: RELEASE CAUSE FOUND — snapshot lr = error block 0x100e17e4: event bit 0x100 set by IMP callbacks for a group-1 interrupt WITHOUT done bits; both IMPs were configured and each did one tile column | status logging in S77 |
| S77 | `EG1630UJ.BIN` (`03c1867f…`) — S76 + wrappers logging {group, status, IMP0/1 status} to a journal while armed | `[UNI]` + `[QEMU]` | tests pass; camera test continued in the S78 series | — |
| TZ v10 | official containers fetched and SHA-verified; 89+ EG images restored from stock via builders, SHA-matched (not rebuildable, recorded: diag-s20/20-r1/21/22/23/24, diag-s26-start-test, S16, S57-r0; S0 = stock copy); QEMU 10.2.4 built locally | `[QEMU]` | models added (all opt-in): T4b resizer (out_w,b) acceptance table — unknown pair → isp_failure=5 with the 8-line stall shape; T8 IMP0/IMP1 register file; T5b encoder bridge; z50.svd + register-writers; INCIDENT: re-extracting a backup over the tree wiped v10 edits → git guards the tree now | third-party "v10 package" (2 .md, no code) REJECTED |
| Session package | parallel-session archive WITH code, verified independently in this tree | `[CAM]` + `[QEMU]` | adopted: S76-EXACT failure replay + IMP tile identity validation (first + mid*(n−2) + last − 2*overlap*(n−1) == W); patch-bypass script REJECTED | — |

---

## 2026-11-03 — isolating the 0x2000 fault (S78…S86)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| V11 port | emulator v10+v11 camera work ported into this tree; 261 tests there; QEMU rebuilt (`fff22050…`) | `[QEMU]` | backup of replaced files kept; docs hub created | identity correction below |
| Identity correction | debugger magic 'S70R' is the PROTOCOL (inherited by S71–S79), not a build id; 40-ROM-window identity check made mandatory before state-changing commands | `[CAM]` | the 2026-11-03 morning "S70R" reads were actually on S77; capture tool refuses to record unless ROM matches the expected build | 1080p60 control on S77 records and decodes clean |
| S78 | `EG1630UK.BIN` (`83c15f23…`) — S77 + IRQ logger that skips preview, keeps group-1 dual events | `[CAM]` + `[QEMU]` | both IMPs group=1 status=0x2000 after the first tile column; hang, battery pull; native lab: IMP0 callback turns 0x2000 into error 0x100, dual IMP1 callback alone does not | IMP register snapshot in S79 |
| S79 | `EG1630UL.BIN` (`ef0446e1…`) — S78 + 8-byte hook at IMP activation 0x10110d90 (LR + 7 words of both IMPs, once) | `[CAM]` | run 1: USB vanished ~2 s after start, snapshot LOST (new behaviour); run 2 (early-diag client): all snapshots read; PRESTART: +0x218..+0x224 all zero (initial config, not a fault effect); IRQ: 2 entries status 0x2000 after a full first column | control build S80 |
| S80 | `EG1630UM.BIN` (`c40ae267…`) — CONTROL: all 45 width runs restored to S54 (S70R bytes + the S79 hooks), armed no-op | `[CAM]` | 4K24 records normally (180/180 distinct frames, clean decode) → hooks S73–S79 do not break 4K; "zeros before start" REFUTED; group-1 events never occur in working dual 4K → status 0x2000 is the 3446-specific fault | full IMP blocks |
| S80 IMP full | full IMP0/IMP1 register blocks read live (working 4K vs S79 failure) | `[CAM]` | working: +0x218..+0x224 = the 4 resizer output slots, written AFTER activation; failure: 0; hypothesis: the 3446 branch skips the input-slot writer | writer chain mapped next |
| IMP writer | 0x101113b8 reached only via FUN_100e23aa(kind,bank,vals), called by FUN_100bdaf0; banks alternate per frame | `[STATIC]` + `[CAM]` | S79 failure: bank 1 had the resizer slots, bank 0 empty → the first frame HAD correct input addresses; "not programmed" REFUTED — zeros are a consequence (job died on frame 1) | single-IMP experiment S81 |
| S81 | `EG1630UN.BIN` (`edea37af…`) — S79 + hook forcing single IMP while 'SING' armed | `[CAM]` | single IMP0 processed the WHOLE 3446 frame, then 0x2000 → DUAL SPLIT IS NOT THE CAUSE; the fault is at frame end | config diff |
| IMP config diff | error-path copy vs working: differences only +0x48 size, +0xbc..+0xcc tiles, +0x30c stride; status differences +0x18 7→1, +0x28 0x2000, +0xa4 2 | `[CAM]` | narrows candidates to width/tiles/stride | wide journal S82 |
| S82 / S82c | `EG1630UO.BIN` (`570566ea…`) / `EG1630UP.BIN` (`43a443a0…`) — wide IMP IRQ journal (every callback, 64 B entries) + 4000-wide control | `[CAM]` | control: per-frame per-IMP events all group 0 (frame start / column end 0x8 / frame+column 0xa); NO 0x2000 and no done-bits in working record; +0x18 = active-channel mask | S82 (3446) journal |
| S82 run | 3446 dual | `[CAM]` | ALL tile columns end normally with 0x8; 0x2000 REPLACES frame-done 0x2 at the frame sync; candidates: output volume/alignment or downstream consumer width | width 3440 test S83 |
| S83 | `EG1630UQ.BIN` (`51e3f3b4…`) — S82 with width 3440 (multiple of 16), native tiles 4x928/928/896; emulator span-fallback fix | `[CAM]` | no-override run hung (expected: b=492 at new width); USB experiment b=741: USB vanished during the journal read, no conclusion on 3440 | owner requests universal live-parameter build |
| S84 | `EG1630UR.BIN` (`1e0517af…`) — UNIVERSAL live-parameter build: RAM block P ('PRM1'), hooks on T1/T2 lookups, size accessors, 4K buffer branch; FEE5 writes P or the ISP row RAM copy; client [`z50_params.py`](../workspace-2026-12-16/tools/z50_usb/z50_params.py) + `--experiment-s84` | `[CAM]` | control: stock params pushed by 151 FEE5 writes, 4K24 records normally → LIVE-PARAMETER MECHANISM WORKS ON CAMERA; 3440 b=741: resizer full 2268, columns 0x8 normal, then 0x2000 at frame end → "width not multiple of 16" REFUTED; stride 6000: REFUTED | tile split live in S85 |
| S85 | `EG1630US.BIN` (`d36de78b…`) — S84 + tile split 0x100bc20a re-implemented in appended code (live n) | `[CAM]` | 3440 with 6 tiles: 3 columns per IMP, then 0x2000 at the sync → "column count"/"early finish" REFUTED; IMP now matches working 4K in everything except width | output queues / consumer |
| S86 | `EG1630UT.BIN` (`e4644e7d…`) — S85 + FEE2 word-range table re-pointed (+26 pipeline blocks); MMIO scan client | `[CAM]` 2026-11-04 | two reads drop USB (blocks excluded); KEY: unit 0x20202048 WIDTH STAYS 4000 at 3440 — width comes from table 0x11304ec8 (record 0x11304f00, W 4000), never edited in S63–S86 | unit width selector S87 |

---

## 2026-11-04 — root causes and the first real 3:2 file (S87…S97)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S87 | `EG1630UU.BIN` (`bfc9cb09…`) — S86 + hook on the unit width selector (record 0x11304f00 replaced live) | `[CAM]` | control 4K24 ok; 3440: unit width applies, still 0x2000; scale fields derived (+8/+0xc/+0x10 = 0x3000*W/5600); width 3968 b=506: STILL 0x2000 → not the step, not the filter: ANY width != 4000 fails, even −32 px; after this failure D0A4 0x400 persists until power cycle | bisect A/B |
| S87 bisect A | resizer T1/T2/row 5 = 3968, buffer/IMP/unit = 4000, stride 6000, b 506 | `[CAM]` | NO 0x2000; dual job alive through record; frame end reaches +0x18 = 0 → 0x2000 follows the BUFFER DESC/IMP width, not the resizer; but LV shows pink/white bands, no file | bisect B |
| S87 bisect B | resizer 4000, buffer/IMP 3968, stride 6000 | `[CAM]` | 0x2000 at frame sync, job dead; yet stop 0x2001 and `DSC_0005.MOV` fetched: clean decode, content = static pink/green bands → TWO INDEPENDENT FAULTS: (1) IMP/buffer width != 4000 → 0x2000; (2) resizer width != 4000 → no file, D0A4 stuck | IMP output rectangle hunt |
| IMP rectangle | found via the nightglasses/z7ii-qemu repo, verified in Z50 code: IMP output rectangle registers +0x400..+0x4c8 (never read before; all dumps ended at +0x3ff); camera: working 4K x10 w3980; mode B: rect 3980 > input 3968 = confirmed mismatch | `[CAM]` + `[STATIC]` | hypothesis: output rectangle wider than the input → frame not complete at sync → 0x2000 | rect override in S88 |
| S88 | `EG1630UV.BIN` (`ac528ea4…`) — S87 + hook replacing only the stock rectangle word (armed: `(W_in−20)<<16 \| 10`) | `[CAM]` | ROOT CAUSE OF IMP 0x2000 FOUND: rect must fit the input (W_rect = W_in − 20); mode B + rect 3948: no 0x2000, job alive, file closes (354/354 frames, live but smeared); full 3968: no 0x2000, LV CLEAN REAL SCENE — first ever at width != 4000; but no 4002, D0A4 0x400 after stop → fault 2 (no file) remains, follows T1/T2 width (row 5 and b refuted separately) | fault 2 hunt |
| S88 scans | full MMIO scans; frame-size literal feeds allocation only; unit 0x2020 stopped at width != 4000 in every failing run; unit driven by a RAM command list (multi-level, pyramid-like: level 0 = 1000x567, level 1 = 500x284 from tables 0x113690e8/0x11369160) | `[CAM]` + `[STATIC]` | only 0x20202008/0c split good from stopped runs; the 1000/500 tables become suspect fault 2a | S89 fixes the pyramid |
| S89 | `EG1630UW.BIN` (`e46d90ff…`) — S88 + hooks replacing the 1000/500 pyramid table widths live | `[CAM]` | pyramid follows W (992x567 … 31x18), hooks work; unit 0x2020 RUNS at 3968 → fault 2a FIXED; still no 4002/file → remaining fault is movie/encoder/muxer side | recorder state |
| S89 finish chain | recorder state 0xc18e70b0 stays 2 ("finishing") after stop; CORRECTION: the mux holds 252 MB and 312 frames — "no bitstream" was wrong; finalise NOT started; block at or before FUN_1026e2a2 | `[CAM]` + `[STATIC]` | MRAP received frames for the whole take → failure at finish, not at start | breadcrumb marks S90 |
| S90 / S90-r1 | `EG1630UX.BIN` (`d7d895e9…` / `a40f546c…`, same file name) — RAM marks in the finish chain (FUN_10256f12 / drain 0x10256f88) | `[CAM]` | control: all marks through 12, file closes; 3968: marks 25–32 ONLY → FUN_10256f12 NOT ENTERED; metadata/mutex/MOVS suspects void | finalize trigger |
| Finalize trigger | static: MOV close REQUIRES embedded JPEG thumbnails made at stop (CaptureService msg 3 → event bit 0x40); thumbnail worker chain mapped (scale ops + JPEG encode; empty list → result 0) | `[STATIC]` | explains why the task waits forever when capture frames never complete | capture state S90-r1 |
| S90-r1 capture | capture state + queues live reads | `[CAM]` | 3968: capture state 0xe, thumbnail job NEVER STARTED; frames in flight 422 (control 5) and growing → the file hang is a CONSEQUENCE: frames do not complete at resizer W != 4000; backend stage queues normal | frontend journal S91 |
| S91 | `EG1630UY.BIN` (`c9faa152…`) — frame journal (1280 x 16 B) using ldrex-held counter | `[CAM]` | USB lost on the first armed command → LIKELY exclusive access to pool RAM 0xd038xxxx faults on camera (not proven; Unicorn/QEMU do not model it); NEVER use ldrex/strex in that RAM | plain counter S91-r1 |
| S91-r1 | `EG1630UZ.BIN` (`e56286d5…`) — plain counter | `[CAM]` | journal works; frame cycle mapped (msg 0x4190008 clears mask bit 1 ~per frame; 0x41a0040 clears bit 2); 3968: 0x4190008 stops EXACTLY at record start → FRONTEND, not backend; FE task waits on ISP status 0x20068210 bit 6 | FE reads |
| S91-r1 FE reads | live FE lists/counters + ISP status | `[CAM]` | ISP status bit 6 NOT raised from record start at 3968; 3446 (--stock-size): line-consumption hypothesis REFUTED; screen looks open gate with a right noise band (final stage still reads 3840) | status journal S92 |
| S92 | `EG1630V0.BIN` (`1db43517…`) — enabled-status journal + force-EOF hook (sets bit 6 in the local status copy) | `[CAM]` | enabled-status cycle per frame: 0x21/0x8/0x10/0x40 (control) vs 0x21/0x8/0x10 only (3446) → bit 6 stops exactly at record start; --force-eof 0x10 substitutes the frame end: FIRST RUN WITHOUT FRAME LEAK, but the FE stop handshake still needs events with empty lists (FSM stuck at row 4) | ISR re-dispatch S93 |
| S93 | `EG1630V1.BIN` (`5922db68…`) — S92 + capture hook literal → stub re-dispatching the ISR status | `[CAM]` | repeating the status is NOT enough; rearm-mode idea borrowed from NikonFirmwarePatch (d8_hooks.S): LV re-entry does not help either; b sweep: 2708 stalls, 738/1392 lines ok but no 0x40 → b does NOT control bit 6; valid window at 3446: 738…1392 | T1/T2 split test |
| T1/T2 split | BREAKTHROUGH (S93, live params): T1 out 3968 + T2 +0x1a 4000 → everything normal (bit 6 present, stop normal); T1 4000 + T2 3968 → hang | `[CAM]` | bit 6 loss follows T2 +0x1a (0x20069e7c), NOT T1 output width; every earlier failing run changed both | real 3:2 plan |
| t1-3446 run | S93 + T1 3446 13/8, T2 4000, buffer/quarter 4000-stock, b 492, encoder 3840 | `[CAM]` | FIRST CLOSED FILE with horizontal 13/8: `DSC_0012.MOV` 500 MB, 783 frames, clean decode; picture ends at column ~3295 of 3840 (noise band right) | bake it into a build: S94 |
| S94 | `EG1630V2.BIN` (`23d2a7c5…`) — S70R + T1 type 8 from S82 (13/8, out 3446, tail 13), T2 stock 4000, pyramid tables 861/430, S60 full widths 3280, pasp off | `[CAM]` | WORKS — FIRST REAL OPEN-GATE 3:2 FILE: 3280x2160, square pixels (computed), aspect 1.519, ~98% height; all clips close, settings restored; DEFECT: thin horizontal yellow/purple lines on bright areas | line hunt S95…S97 |
| S94 lines | line-row metrics over many clips; correction: lines scale with brightness (early "USB-only" claim VOID); fixed rows, groups; S57/S60 clips already had them | `[CAM]` | lines existed since S57 and grow with narrower output | playback check; filter tests |
| S95 | `EG1630V3.BIN` (`2ce272b2…`) — S94 with 8/5 on both axes (tests lines + playback) | `[CAM]` | records 3328x2160 but WORSE: dotted comb texture from T1 8/5 → rejected; also REFUTES the 128-alignment playback hypothesis: S60 width edits hit playback of ALL 4K files (old clips too) | playback postponed by owner |
| Filter test | same bright scene through T2 7/5 / Z6 3/2 / computed 13/8 (S93) | `[CAM]` | line rows ~510/~370/~350 → lines exist with Nikon filters: T2 is NOT the cause; origin precedes the resizer | sensor-row mapping; baseline |
| Baseline | S13 stock sensor chain, same scene, button record | `[CAM]` | 0 line rows vs ~350 → the lines are introduced by the full-height chain S33–S50, not by the camera and not by T2 | sensor-window sweep S96 |
| S96 | `EG1630V4.BIN` (`77f613c7…`) — S93 + live patch table for ch8 sensor frames; sensor sweep client | `[CAM]` | SWEEP: lines depend on the window start; stock window keeps lines; LINE PERIOD: 12 sensor rows, phase fixed to the sensor row; clean starts are exactly 2 mod 12 (predicted before the test); LINES SOLVED: start 26 → 1–2 line rows (vs ~600); horizontal sharpness unchanged | baked start 26 in S97 |
| S97 | `EG1630V5.BIN` (`df1d7233…`) — S94 + one byte: movs r3,#32 → #26 (sensor window start 26) | `[CAM]` | LINES GONE (row signal rms 2.73 → 0.35); FOV by registration: ~13% more height, width crop ~0.7%; S97 = best build, open gate clean; residual neutral ripple ~0.25/255 at periods 8.2 and 7.1 output rows remains | squares investigation |
| S97 squares | user-visible "squares" analysed: fixed-column ripple at periods 4/8 == S13 level; fixed-row ripple 7.1 = 12 sensor rows residue; bitrate NORMAL confirmed (127 Mbit/s ≈ S11 NORMAL) | `[CAM]` | horizontal 13/8 grid hypothesis REFUTED; wall test: squares = fixed neutral weave, visible on a flat wall when downscaled; bitrate NOT the cause; period 28 matches the final 2236→2160 scale beat | filter sweep S96/S98 |

---

## 2026-11-04…05 — residue, screen, live sizes (S98…S108)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S98 | `EG1630V6.BIN` (`6a03bc26…`) — S70R + window 26 (stock 4K coded size, pasp) | `[CAM]` | period 28 GONE; remaining 7.14/8.27; start 26 proven NATIVE: 26+190+285 = 308+186+7 exactly | residue source hunt |
| S99 | `EG1630V7.BIN` (`22a17576…`) — REFERENCE: S96 with all chain edits reverted to S13 bytes (stock 4K) + MMIO scan | `[CAM]` | stock ripple much lower (0.105/0.247 vs 0.58/0.44); the residue belongs to the full-height chain; stable register diffs listed; gains ±0.4% match the residue size (causation unproven) | live RAW-block pokes S100 |
| S100 | `EG1630V8.BIN` (`3a53b174…`) — S96 + FEE6 live word write into the RAW block 0x20068500..ff | `[CAM]` | FEE6 works, no hang; CORRECTION: "RAW block enabled in chain" was FALSE (stop dump vs live); pokes changed nothing; firmware rewrites +0xac | struct overrides S101 |
| S101 | `EG1630V9.BIN` (`c6446924…`) — S100 + hook overriding writer-0x1011643a struct fields + mode-record bitrate fields; sweep client | `[CAM]` | override hits grow but ripple unchanged → 0x2006b370 group REFUTED; USER LIMIT recorded: camera is UHS-I only, stock HIGH ~160 Mbit/s is the hard ceiling; sweep stopped; RESIDUE ANALYSIS: a row GAIN error (~0.4%), 8.27 = 12 sensor rows / (1.4*1.0352) — probably one cause | minimal chain S102 |
| S102 | `EG1630VA.BIN` — S98 with S34/S35/S38 edits reverted to S13 bytes | `[CAM]` | S34, S35, S38 are NOT needed for full-height recording; better than S98 (chroma line rows 0; ripple 0.20); 7.14/8.27 remain → S102 = new best working build (chain: mode table 20/21, RAW hook, T1/T2 input heights, window 26, T2 13/8) | screen work |
| Screen work | Z30 display-fit research applied: classifier 0x101bb0f0 == Z30; caller chain mapped; preview T2 type 4 reads ~3176 rows (preview misses part of the height) | `[STATIC]` | rect journal hooks in S103 | — |
| S103 | `EG1630VB.BIN` (`b1ef82ba…`) — S101 + S102 reverts + rect journal hook + replacement match | `[UNI]` | 5 tests; zeroing P overrides before arming (0x55 fill would act as bitrate) | S104/S105 |
| S104 | `EG1630VC.BIN` (`b1a008d2…`) — S103 + S94 edits (real 3:2 recipe on the S103 base) | `[UNI]` | 4 tests; camera pending (superseded by S105/S108 line) | — |
| S105 | `EG1630VD.BIN` (`1d855cfc…`) — 14 size sites (7 width, 7 height) live via stubs reading P; clients [`z50_variant_test.py`](../workspace-2026-12-16/tools/z50_usb/z50_variant_test.py) etc. | `[CAM]` | variant a (3840+pasp) and b (3280) record cleanly → real 3:2 reachable from ONE build; variant c (encoder 3840x2560) CRASHES (USB lost right after start, no file); coverage stays ~97.9% since S54 | LCD rect journal |
| S106 | `EG1630VE.BIN` (`fbddf660…`) — S105 + static stub: display rect (0,38,720,442) → (0,0,720,480) when gated; T2 preview stub (live filter params); journal overrun bug fixed (capped 32) | `[CAM]` 2026-11-05 | baked gate works on camera (4K gives full-screen rect); preview 9/2 armed answers | preview filter search |
| Preview sessions | USB preview filter search: c0 0.5 = bright thin row lines; from c 0.75 frames freeze (results void); a 9/2 record CAN stall the resizer (survives size changes until power cycle); strict retries: a/b/Q do not remove the lines; FOUND: flat 9 taps [14,14,14,15,14,15,14,14,14], step 9/2 → live, 3 distinct frames, clean by eye | `[CAM]` | rule: never accept a preview variant without two distinct consecutive frames + a read of 0x20069ed0 | S107/S108 |
| S107 | `EG1630VF.BIN` (`a5d15d22…`) — S106 + that preview filter baked (records 3840x2160 + pasp) | `[UNI]` | 5 tests; camera pending | S108 |
| S108 | `EG1630VG.BIN` (`0fc91f46…`) — S107 + T1 13/8 3446 + pyramid 861/430 + 3280 defaults + pasp runs removed: real 3:2 WITHOUT USB | `[CAM]` 2026-11-05 | WORKS: 3280x2160 records (4K24/4K30/1080p all close, settings restored); 5 USB 1080p↔4K cycles live (the S106 manual-switch glitch is FIXED); preview vs record scale 0.99 dy 6; period 28 unchanged by the S102 reverts; NOT checked: button record, long take, photo, HDMI, in-camera playback (expected broken) | becomes the "stable" build; grid sweep |
| Grid sweep | T1 width sweep at S108 + ROW-5 crop test | `[CAM]` | grid is multiplicative ~1.3% at period 27.9; T1 4000 + encoder 3280 still shows 0.31 → encoder width contributes; RAM row-5 edit did NOT change the record picture (hypothesis untested, not refuted); final 2236→2160 scaler still not controllable | pyramid theory S126 |

---

## 2026-11-05…07 — emulator sessions S109…S112 (no camera work on those days)

| Session | What was done | Verified | Result | Follow-up |
|---|---|---|---|---|
| S109 (2026-11-05) | tree restored from the archive + git; official containers; builders re-ran S78–S101; QEMU rebuilt (`8f805d47…`); TZ items: E1 window rule lab (501 equation; 26/308 pass); E2/E5 T9 model (ISP status bit 6 only at T2 out width 4000; finish chain needs all-frames bit 6 → 0x2240 + 4 thumbnails + event 0x40, else jpeg-mask hang); E3 IMP rect ±20 rule; E4 b windows (4000: 280–506; 3446: 738–1392); E7 coded-period formula reproduces 7.14/7.71/8.27 within 0.02 rows; E9 FEE wire bench; E10 build registry; 52 new tests | `[QEMU]` + `[UNI]` | E8 frontier moved: slot seeding re-run with correct byte order; firmware SENDS sensor ch8 exposure commands in QEMU; new blocker: endless poll of codec byte 0x2016c010 — NOT stubbed per rules | S110 |
| S110 (2026-11-05/06) | T10 model of the 0x2016 multi-channel input block (opt-in `Z50_2016_MODEL=1`): bit-1 poll confirmed by disassembly; power-pair GPIO; manager slots; with the model lv-step39 advances through the old frontier (config bank, ack registers, sibling commands); NEW frontier: command 0x11 waits for a block IRQ event; ЭМ-5a virtual PTP session (FEE1 wire-verified against live S70R through the real wrapper); ЭМ-3 camera console (dials/taps); ЭМ-6 pixel fidelity tests (tap counts are 8 BYTES in two words; 0x20069eec/ee8 layout; b-pair verdicts); ЭМ-7: SPS/SAR is generated by the ENCODER HARDWARE — CPU-side search exhausted | `[QEMU]` + `[UNI]` | QEMU rebuild trap confirmed twice (ninja misses header-only model edits; finish with build-windows.sh) | S111 |
| S111 (2026-11-06) | F1/F2: the 0x2016 block IRQ registration FOUND statically (tk_def_int INTID 0x84/0x85); delivery model proven (lv-step42: 152/152 hits); f850=0x11 is DEAD CODE in this image (the S110 frontier was a static-only inference); DisSvD00 identified as the HDMI hotplug/EDID service (peripheral to recording); usb30regs strings REFUTED as a USB driver (they are Broadcom BCM43455 Wi-Fi OTP variables) → live USB peripheral path closed; F5 virtual camera bridge (ptp_socket_server + EmuCamera); F6c fps timing: 36.000 MHz candidate marked overfit-hazard `[HYP]`; F6e period mechanism PROVEN in the pixel engine (one 12-row +0.4% gain pattern through 7/5 and 13/8 yields the camera periods 8.27/7.14 `[CAM]`); B-sweep reproduces all four camera b points (492 stall / 738 ok / 1392 ok / 2708 stall); P7 RUN 2+3 (owner camera journals): all five 4K bursts have identical timing → movie fps is NOT set by the sensor serial setup; VERDICT: P7 closed for 4K `[CAM]`; reconstruction blueprint written | `[QEMU]` + `[UNI]` + `[CAM]` | suite 584/1/1 | S112 |
| S112 (2026-11-07) | A1 StartLV wait map decoded (101f flag chain, router, EXPLAINS the S109 slot seeding); A2 runtime: routers alive; THE OLD 0x1e/0x3 MYSTERY SOLVED — hidden handler 0x1006bc86 turns a serial-driver error 5 into StartLV 0x1b; firmware DOES write the SDES mode request; A3 partial: def_int(86/87/88) init NEVER RUNS before op-0 → the z6-port IRQ87 delivery is a DEAD END at the frontend-open stage; error-5 producer not yet identified; new flake class (early-boot stall ~50% of runs) | `[QEMU]` | pre-flash gate: S108 re-issued with fresh photo_safety pass and honest limits retold | camera captures below |
| S112 captures | camera on S108 (ROM identity verified): LV references 4K/1080p; P1 diff: in ALL readable blocks there is NO field with the final-scale values → the final 4000→3280 / 2268→2160 configuration is NOT in the FEE-readable MMIO (next candidate: encoder block 0x2407xxxx, outside the whitelist); P5 pool data: pool 0x2e in use during 4K record = the live encoder-input YUV pool; LV calibration facts | `[CAM]` | P1 negative result recorded | encoder-block whitelist extension `[PLANNED]` |
| S112 P0 | P0 checklist on S108 (23-min monitored session, 0 PTP errors): 4K preview ok; ten 1080p↔4K switches incl. 4K25/1080p60 clean (the S106 glitch is FIXED on S108); button record 13.3 min 4K24 closed cleanly (two 4 GB chunks); photo mode fine; in-camera playback BROKEN as expected (P4, S60-width suspicion unchanged); HDMI skipped | `[CAM]` | S108 verdict: stable for all working items | P4 playback fix `[PLANNED]` |

---

## 2026-11-09…10 — pyramid law and full-sensor attempts (S126…S131)

| Build | What was changed | Verified | Result | Follow-up |
|---|---|---|---|---|
| S126 | `EG1630VZ.BIN` (`ac5ba1bb…`) — S122 + pyramid tables 0x113690e8/0x11369160 back to stock 1000/500; grid theory: beat = level*Sr/(Sr−Sr')*2160/2236 = 27.94 rows when the declared quarter (861/430) differs from the ch2 producer (1000/500) | `[CAM]` 2026-11-09 | WORKS: 4K records first try, no visible 27.94-row grid → pyramid theory and arithmetic CONFIRMED on camera; CAMERA MEASURED 2026-11-10: grid at noise floor 0.016% (S122: 0.9–2.0%); PDAF 7.14 0.24% remains; LIMIT ANALYSIS: height is capped at 2160 coded rows (T2 4000x2268 law) → square 3:2 max 3240x2160 | width 3296 in S127 |
| S127 | `EG1630W0.BIN` (`b17f9bed…`) — S126 + coded width 3296 (recipe with the S119 playback and S120 UV-key mechanisms; 13 bytes differ from the 3248 variant) | `[STATIC]` | sensor coverage 20..5565 (99.0%) x 97.5%; camera pending (superseded by S128/S131 line) | full-sensor experiment |
| S128 | `EG1630W1.BIN` (`04ea0611…`) — EXPERIMENTAL full sensor: 3216 + ch8 window 2/3780 + TG hook (3728→3780 for request 5) + RAW 3780 + T1/T2 input H 3780 + T2 5/3 + T1 5/3 out 3360 | `[CAM]` 2026-11-10 | records 4K 3216x2160 with the 3780-row window; T2 5/3 clean; VERTICAL STRIPES: period 23.19 columns = TWO cycles of the 10-slot T1 table → T1 cycle law suspect | T1 semantics |
| T1 semantics | static, all Z50/Z30 records: block 1 = even outputs, block 2 = odd; each block's phases partition the inputs; every record has S ≥ 12 and S ≥ a+2, repeating the minimal cycle | `[STATIC]` | S95's "T1 8/5 comb" void as T1 evidence (its pyramid was wrong) | two-cycle storage in S131 |
| S130 | `EG1630W2.BIN` (`97ef9616…`, other session) — full-sensor attempt | `[STATIC]` + `[UNI]` | REJECTED, DO NOT FLASH: (1) bl to 0x101e6118 from appended stubs is out of BL range; (2) H1 overwrites a ldrh so descriptor height = width in every movie mode; (3) H3 corrupts strd and r4; photo_safe false; two TZ claims refuted | hook hygiene rules recorded |
| S131 | `EG1630W3.BIN` (`38995007…`) — S128 + T1 type 8 5/3 stored as TWO cycles (P 6, S 20, tail 10/8/20) | `[CAM]` 2026-11-10 | WORKS, STRIPES GONE (column peaks 0.03–0.05% vs 3.4–3.6%) → T1 LAW CONFIRMED ON CAMERA: a T1 cycle S=10 breaks the engine, the same filter stored as S=20 is clean, and S=20 > Nikon max 18 is accepted; square pixel MEASURED (4K px per FHD px x 1.67914 / y 1.67946, ratio 0.99981); EDGE DEFECTS measured (right edge −13% over last ~25 columns → margin ≥ ~45 buffer columns needed); owner wishes (100% width, more resolution, no right band on LCD) all trace to T1 out < 4000; path B (anisotropic final scaler) still needs a record-route trace `[PLANNED]` | emulator screen work continues |

---

## 2026-11-16 — emulator screen and input (S154…S154d)

| Session | What was done | Verified | Result | Follow-up |
|---|---|---|---|---|
| S154 | DISPLAY GATE: stock boot never programs the LCD (0x20144000 all zero with and without `Z50_EXMCU_SYSTEM`); 26 display-chain functions never hit; APPCTL object lead; SCANOUT: `z50_lcd_present_camera` (overlay 720x480, live 720x404 NV12 at LCD +0x0600); INPUT: key/press/dial/tap paths by the camera-proven mechanism; dial words 4/5 confirmed `[CAM]` | `[QEMU]` + `[UNI]` + `[CAM]` | LCD layout test 4/4; input tests 6/6, console 4/4; QEMU rebuilt (`48bffd65…`) | power state next |
| S154b | camera status read in movie mode (FEE0): APPCTL ctx+0x13c chain (MCU status → codec → APPCTL msg → st_14 → power SM); codec run per byte in Unicorn; QEMU gets the exact camera status but the power state stays 0 and the LCD stays off | `[CAM]` + `[UNI]` | unanswered MCU requests listed (ch10 cmd 1, ch17 cmd 3) | power SM S154c |
| S154c | power_sm transition table decoded (states 0–8, events 1/7/8/9); `force_power_on` DIAGNOSTIC BYPASS drives QEMU into the camera's states (1, 2, 4) | `[UNI]` + `[CAM]` | display chain still never hit in state 4 → the UI never opens its layers | S154d |
| S154d | camera vs QEMU in power state 4: pending device-group requests differ (QEMU carries power-save bits); display service layer states camera 3 / QEMU 0 (untouched init); layer SM tables mapped; UI module messages identified | `[CAM]` + `[QEMU]` | the UI never opens its layers in QEMU within 40 s → LCD scanout still gated | next: device behind group0 bit2, the natural 1→2 path |

---

## 2026-11-18…23 — autonomous boot: from MCU frames to power state 4 (S157…S167)

Restored from the session status documents
([S158](archive/project/S158-STATUS.md), [S159](archive/project/S159-STATUS.md),
[S167](archive/project/S167-STATUS.md)), the MCU co-simulation summary
([exmcu-cosim.md](exmcu-cosim.md), the original is doc 33) and the run reports
([../reports/](../reports)).

| Session | What was done | Verified | Result | Follow-up |
|---|---|---|---|---|
| S157 | breakpoint probes in QEMU on the boot chains: the startup window (`power_sm`, `open_window 0x10410ccc`, `handler 0x101fe95c`, `poll_done`), the boot frames (`ch10_receiver`, `key_decoder`, `init_0x1A0C`, `screen_slot5_input`, `set_pending_mask`), service 13 (`svc_process13 0x101f8f12`); reports `probe-s157-{startwin,bootframes,svc13}.json` | `[QEMU]` 2026-11-18 | hits recorded; the next session's conclusion: a separate channel-4 type-3 frame was missing, not "the first/periodic 0x13 messages" | the frame profile of S158 |
| S158 | a channel-4 type-3 frame (40 B) added to `z50_input.py` (reconstructed from the decoder `0x102428e2` output over the camera RAM snapshot `s158-battery-info.json`); the `boot_health.py` stand (no `force_power_on`, no guest-RAM writes); `Z50_ORIENTATION_VARIANT=1` per the GPIO descriptor from `s158-orientation.json`; QEMU rebuilt (`nikon-z50-display.c`) | `[QEMU]` 2026-11-18 | startup window closed (setup 2), battery/settings 1; power 0, mask 0xA, LCD not configured — `boot_incomplete`; targeted regressions: 23 tests in 35.7 s | the orientation sensor, S159 |
| S159 | an experimental orientation sensor model (I2C 0x1d, MMA8452Q-style registers, fixed pose X=+1g); MCU channel 13: `--lens-ack` answers only the command 1/2 shapes observed on the camera (snapshot `s159-lens-replies.json`); `nor-s159` — a reconstruction of partitions from camera RAM, not a physical dump | `[QEMU]` 2026-11-19 | mask 0, readiness 1, setup 2; the power fell back to 1, no OSD — `boot_incomplete`; without the channel-13 reply the init stops at mask 2 | NOR calibration, S160 |
| S160 | NOR calibration (`--calibration-nor`, the `0x13E80000` partition from nor-s159) and an SD card image | `[QEMU]` | "Err" at the bottom of the screen, power 1; without the paired TG the power never rises above 1 | screen/OSD S161, paired TG S167 |
| S161b | the first firmware-configured OSD in QEMU (720×480), a screen frame saved ([images/boot-health-s161b-screen.png](../images/boot-health-s161b-screen.png)); no live image | `[QEMU]` 2026-11-20 | OSD present, power not yet 4 | the upstream sync, S162 |
| S162 | the workspace tree synced with upstream z30-qemu (`g_memdup2` in isp-pixels and an int/unsigned comparison in the LCD output came in with the sync) | `[QEMU]` 2026-11-20 | a control run after the sync: the startup window no longer completes (mask 1 at the end, LCD off) — the regression recorded in `boot-health-s162-z30sync.json` | smoke check S163 |
| S163 | a short stand smoke check after the sync fixes | `[QEMU]` 2026-11-20 | 4 samples: power 1, LCD off, `boot_incomplete` with no execution error | virtual time, S164 |
| S164 | MCU co-simulation (day): 4 variants of OFF→ON frames per the qemu-expeed recipe (`run_variant.py`, first run in virtual time); an MCU RTOS core on Unicorn (`ex_mcu.py`: SysTick, nested interrupts, USART2, TIM1–TIM14); the `Z50_EXMCU_BRIDGE` bridge (port 47150, build `-s164`); coupling check: the first EG frame (a version request "02.60.00 Z 50") reached the MCU USART2 at 1210 ms | `[QEMU]` + `[UNI]` 2026-11-20 | the 2→4 transition is NOT triggered by the switch front or a status change (all variants end at power 1, OSD 720×480); the MCU POWER-ON waits on a timer with `Instance=0`; the bridge holds lock-step (~45 s wall-clock per 1 virtual second) | evening, S165 |
| S165 | three MCU model bugs fixed (TIM10 = the "PMIC check" `0x0802E3E8`; the timer CNT; the Unicorn 2.1.4 IT-block bug; NVIC livelock; ISER/ICER/ICPR semantics); the MCU↔SoC line identified: SPI1/SPI4 slaves + DMA2 (not USART2); the bridge moved to SPI; the wake-up traces `s165-wake-*.log` (9 files) | `[UNI]` + `[QEMU]` 2026-11-20 | the MCU POWER-ON passes on its own (the PMIC is no longer substituted); the MCU answered the version request with "02.10.00" and sends initiative frames — the first reply of the real STM32 firmware in the emulator; with the live bridge EG waits for the replies (power 0, mask 7) | the PDAF generator, S166 |
| S166 | a probe of the PDAF correction-map generator: the targets `generator 0x1025bec0`, `init_A/init_B`, `reinit_locked`, `group_rect`, `item_get/store`, `ptp_F038`; the `group_table`, `item_desc_0c`, `media_bank_0c` dumps | `[QEMU]` 2026-11-20 | `item_get` hits recorded; the bytes of the group table and of the 0x0C item descriptor captured in QEMU | NOR+TG, S167 |
| S167 | `--paired-tg` (paired TG events, IRQ 87 — they clear notification 8, the sensor timeout) + NOR (index 14, the calibration version) + SD; the QEMU launch from Python probes fixed (the MinGW DLL folders found by the presence of `libglib-2.0-0.dll`); the REC button probe `rec_ui_probe.py` (the mask read through the debugger, no guest writes) | `[QEMU]` 2026-11-23 | ALL 8 milestones, `passed: true`, power 4 (same as the camera); REC is rejected by the mask 0x4000 ("not the application mode" — matches the live D0A4 read in movie mode on the camera, S69/S70R `[CAM]`); the card mounts natively (NIKON001.DSC, /DCIM, /NIKON/Z_50); recording/LV/menus still unconfirmed | the source of the crossed-out REC and the "--m--s" counter at mask 0x4000 |

---

## Kits, infrastructure and documentation events

| When | Event | Outcome |
|---|---|---|
| 2026-10-30 | hardware verification of S11/S13 | first camera-proven builds (quality menu) |
| 2026-10-31 | third-party kit v2 | REJECTED (fallback libs skip tests; models replay camera logs) |
| 2026-10-31 | third-party kit v4 | NOT adopted (default behaviour changed; later traced to a bad fixture of ours, not v4) |
| 2026-10-31 | kit v5 (Codex) ported | byte-order fixture fix, provenance witness, passive observer, TG read-back, run_tests; acceptance 114 tests 0 skips |
| 2026-10-31 evening | deliverables: project backup archive (69.4 MB, EG images only S13/S24/S45/S48-diag), emulator kit v6 (1.45 MB), TZ v6 doc | no Nikon firmware inside; working open gate still not achieved |
| 2026-10-31 | upstream z6-qemu SDES model ported (opt-in) | default behaviour unchanged |
| 2026-11-01 | EG atlas + Ghidra quick/full runs + server research | 47052-function export; mmio_flow; diffexec; Z30/Z6/Z7 matches |
| 2026-11-01 | kit v8 audit | 133 tests pass; what v8 claimed vs real documented |
| 2026-11-01 | kit v7 | REJECTED (does not compile; invented values) |
| 2026-11-01 | emulator kit v9 archive (2.49 MB) | distributed; ported 2026-11-02 |
| 2026-11-02 | TZ v10 execution | official containers; 89+ builds restored; QEMU 10.2.4; opt-in models T4b/T8/T5b; incident: backup re-extract wiped edits → git |
| 2026-11-02 | parallel-session package with code | adopted S76-exact replay + tile identity validation; bypass rejected |
| 2026-11-02/04 | disk cleanups | 422 run folders (407 MB) and 25 sweep clips (14.25 GB) deleted with recorded lists |
| 2026-11-03 | V11 port | 261 tests there; QEMU rebuilt; docs hub created |

## Register of rejected / never-flash builds

| Build | Reason (date) |
|---|---|
| S16 | photo-LV regression (2026-10-31) |
| S23 | firmware-detected capture error in movie mode; "do not ship" (2026-10-31) |
| S21-diag | hangs after register logging; never reuse for normal tests (2026-10-31) |
| S56-diag | guessed encoder base without evidence (2026-11-01) |
| S57-r0 | unconditional pasp would break 1080p (2026-11-01) |
| S79 draft `c236e7b5` | hook at a 2-aligned address, wrong PC load (2026-11-03) |
| S95 | comb texture over the whole frame (2026-11-04) |
| S130 | out-of-BL-range stubs + overwritten instructions; "REJECTED, DO NOT FLASH" (2026-11-10) |

## What remains open (as of the last log entry, 2026-11-23)

- The final 4000→3280 / 2268→2160 scale configuration is not in the
  FEE-readable MMIO; the encoder block 0x2407xxxx is outside the whitelist
  (S112 P1 negative result).
- The residual row-gain ripple (periods 7.14 / 8.27 output rows) has a proven
  mechanism in the emulator pixel engine (S111 F6e) but the camera path of the
  7/5-step component is unidentified.
- In-camera playback of 4K files is broken by the S60-era width edits (P4);
  recording is unaffected.
- 100% width/height: height is capped by the T2 4000x2268 law and the 2160
  coded rows; width is capped by T1 out < 4000 (unwritten buffer columns);
  the proposed paths (anamorphic pasp — refused by the owner; anisotropic
  final scaler) are `[PLANNED]` and need a record-route trace before any flash.
- Encoder sizes above 2160 rows crash (S105 variant c); HDMI never checked;
  long-take and photo behaviour of the S126/S131 builds not fully measured.
- Emulator (S167): the source of the crossed-out REC and the "--m--s" counter
  at mask 0x4000 is not found (candidates: the remaining-time calculation, the
  missing lens data, the "Err" of the frame counter); only after that — the
  REC → video recording service → encoder → MOV path.
- MCU co-simulation (S165): the first reply of the real STM32 firmware is
  received, but driving the power 0→1→2→4 by the MCU replies over the bridge
  is not finished — power 4 was reached via NOR + paired TG (S167); an I2C PMIC
  model with plausible data is not written.
- Menus, live view and MOV recording do not work in QEMU; the screen shows
  scanout-model frames, not the video pipeline.

## Provenance

- workspace: [`emulator/AGENTS.md`](../workspace-2026-12-16/AGENTS.md) — main research workflow log
  (verbatim copy: [docs/archive/raw/AGENTS-workflow-log.md](archive/raw/AGENTS-workflow-log.md), Russian translation:
  [docs/archive/raw/AGENTS-workflow-log.ru.md](archive/raw/AGENTS-workflow-log.ru.md); the pre-2026-12-06 repository copy of the
  same text stood at the repository root as [AGENTS.md](../AGENTS.md)).
- workspace: [`emulator/docs/AGENTS.md`](../workspace-2026-12-16/docs/AGENTS.md) — continuation log of the
  documentation tree (verbatim copy: [docs/archive/raw/AGENTS-docs-log.md](archive/raw/AGENTS-docs-log.md), Russian
  translation: [docs/archive/raw/AGENTS-docs-log.ru.md](archive/raw/AGENTS-docs-log.ru.md)).
- workspace: [`emulator/docs/NOTICE.md`](../workspace-2026-12-16/docs/NOTICE.md) — attribution notice
  (verbatim copy: [docs/archive/raw/NOTICE-docs.md](archive/raw/NOTICE-docs.md), Russian translation:
  [docs/archive/raw/NOTICE-docs.ru.md](archive/raw/NOTICE-docs.ru.md)).
- workspace: [`emulator/S158-STATUS-RU.md`](../workspace-2026-12-16/S158-STATUS-RU.md), [S159-STATUS-RU.md](../workspace-2026-12-16/S159-STATUS-RU.md),
  [S167-STATUS-RU.md](../workspace-2026-12-16/S167-STATUS-RU.md) — the session status documents of S158/S159/S167
  (repository copies: docs/archive/project/); the S158, S159, S160 and S167
  rows come from them.
- workspace: [`mv10/docs/33-EXMCU-COSIM-I-SVODKA-29-30-32-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/33-EXMCU-COSIM-I-SVODKA-29-30-32-RU.md) —
  the MCU co-simulation summary (copy: [docs/exmcu-cosim.md](exmcu-cosim.md)); the S164/S165
  rows and the S162/S163 background come from it.
- workspace: [`emulator/reports`](../workspace-2026-12-16/reports/) — the run reports; their file time
  stamps give the dates of S157 (probes), S161b, S162, S163, S164, S165, S166
  and S167 (curated copies: [../reports/](../reports)).
