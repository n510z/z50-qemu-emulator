# S112 session (07.11.2026): LV map breakthrough — the StartLV blocker found down to the instruction

[Русская версия](s112-session.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\S112-SESSION-RU.md.

Tags (the tags of the original are given in Latin form): The document defines no tag legend; tags used: [CAM] — data captured from the camera; [STATIC] — statics (disassembly/decompiled code); [QEMU] — executed in native QEMU; [STATIC+QEMU] — statics together with the QEMU runtime; [HYP] — hypothesis; qualifiers attached to tags: watchpoints, trace, decompiled code, conclusion from captured data, until the camera.
Session plan (approved): line A (emulation: 101f map → runtime → model → StartLV=0 → frames → MOV) + line B (camera: the S108 P0 checklist and Captures 1/2, 0 reflashes). Done: A1 in full, A2 in full (the frontier advanced to a SPECIFIC abort instruction), A3 outlined with the cause proven. Control runs unchanged (QEMU was not rebuilt — the model untouched).

## A1. Static wait map of module 101f [STATIC+QEMU]

Report: docs/reports/a1-101f-wait-map-s112.json. The StartLV chain decoded:

1. StartCameraLiveView **0x101f7052** → action-3 **FUN_101f7134**: requires FUN_101f821e()==0 (sub-state) and FUN_101f81c2()==2 (service mode); → FUN_101f8206(1) → **FUN_101f5e78(4)** (submit op-4 + waiting for bit 0x10 of flag **0xc23877a4**, TMO 10000; success requires the state byte **DAT_c18c0e1c==0**) → waiting for bit **0x40000** (TMO 10000) → if `DAT_c18c0e22 != 0x1e`: sub-state 2 + notify 0x38 → **return 0**; otherwise 0x1e.
2. FUN_101f5e78(op) — the universal submit: the completion bit = 1<<op. The bits are set by **thunk_FUN_101f7ffa = 0x1015ca86** (a copy in module 1015!): `(op, state)` → DAT_c18c0e1c = state; set_flg(0xc23877a4, 1<<op).
3. Bit 0x40000 is set by **FUN_101f6920(result)** at sub-state==1: it writes result into DAT_c18c0e22. It is called from **FUN_101fc01e** — the frontend event handler (file "CaptureStateControlService.c", confirmed by an assert line): the conditions DAT_c23879e8==2 (frontend state), event==0, FUN_10204ef6(3)!=0 (transition via the 7×7 RAM table **0xc18c10b4**).
4. FUN_101fc01e dispatches the router **FUN_101fcd40** on message **0x4150018** (via FUN_1005fdf8). The router itself is called from **FUN_101fd1ce** — the init of the capture service, which registers the receiver **0x101fcd41** (THIS explains the S109 seeding of slots 0xc23874fc+4n!). The mirror router FUN_10200b5c (module 1020) also accepts 0x4150018.
5. The full bit map of flag 0xc23877a4 (ops 0..0x13 + 0x40000 + the high event bits from FUN_101f6a5c/695a/69e8/6abc/6adc/6bc6/6ca4/6e7c/6e94/6f56 and FUN_10205b82) — in the report.
6. The tk_def_int wrapper = **FUN_101aeea6(intno, handler)**; the firmware has 89 registrations, module 101f — NOT A SINGLE ONE: 101f only waits for flags.

## A2. Runtime (lv_step44_runner.py) [QEMU]

The runner = the step-42 recipe (slot seeding + Z50_2016_MODEL/Z50_2016_IRQ=132) + a real StartLV call (the homolog 0x10535f2c:S,0,S+0x10 from lv_assist_probe). Probes: the entire 101f chain + routers + APPCTL + the SDES writer. Reports: reports/lv-step44-101f.json (canonical), lv-step44-sdes.json (see below).

Results:
- The routers are ALIVE: FUN_101fcd40 accepted 0x4230001/0x4230003/0x42e0001/0x415000a; FUN_10200b5c — 21–24 messages (0x4370001, 0x4100007x/0x43e0000...). Message **0x4150018 does not arrive** — but things never GET that far (see below).
- StartCameraLiveView was called (lr=0x10535f19) → FUN_101f5e78(**op 0**, not 4!) → the thunk completed op 0 with state **0x1b** → DAT_c18c0e1c=0x1b ≠ 0 → StartLV honestly = 0x1e; action-3/bit 0x40000 is never reached. THE OLD MYSTERY "StartLV 0x1e/0x3" IS SOLVED: it is op-0 (the frontend open) that gets killed, not the readiness wait.
- The 0x1b generator found down to the instruction: a hidden function **0x1006bc86(event)** (not a function in the atlas; a pointer in vtable **0x11d292ec**): `if (event[1]==5 && event[0]<5) thunk(event[0], 0x1b)` — called by the asynchronous completion dispatcher (lr=0x1005cab1, vtable slot +0x60). event = {op, the driver error code}: **error 5** is the generic code of the lower serial driver (module 1009; several handlers translate it into aborts of ops 0..3: 0x1006ae0c/ae1c etc.).
- The vtable owner = object **0xc181bc78** (ctx sink 0xc1f99c88, the event at +0x1c); the notification aggregator **FUN_1005c7f4(ctx, group, on, mask)** (ctx+0x2d8..0x2ec); ctx **0xc181b090 = APPCTL** (the string "APPCTL" at +0x18; the power state at +0x138 — the very 0x138=8 from S109).
- The APPCTL power dispatcher **0x10058c08(ctx, state_id, new)**: at state 1 and new==0 it shuts down the capture driver (FUN_1015cc0c/0x1015c916) and clears the group-0 sink → abort. Requests go through **FUN_10099ec8(obj, state, new)** (module 1009): over the boot, states 3, 1 (new 0 = OFF), 8, 4 were run through.
- **The decisive finding**: probe point 0x100d99e2 (the writer of the SDES mode request) fired: r0=0x20065504, r1=**0x8000 (mode 2)** — the firmware REALLY requests the sensor mode in this sequence. Without the SDES model the ack (IRQ87, status 0x40000) does not arrive → the serial driver reports error 5 → 0x1006bc86 → thunk(op0, 0x1b) → StartLV 0x1e.

## A3. What to do next (outlined, not done)

- The cause of the blocker is proven: **no ack of the SDES mode request** (IRQ87, status 0x40000, a timer ~1 ms after the write to 0x20065504). A model exists (prepare_z50.py, the z6 port), but Z50_SDES_MODEL=1 from boot WEDGES the boot (emulation_error TimeoutError, 0 hits of all probe points; the likely cause is IRQ87 before the kernel has registered the handler; boot mode requests also occur). Direction: a readiness gate as in T10 (a pulse only when the firmware has registered/enabled INTID 87 — read the ISER/kernel table DAT_c1800024), or a deferred first ack. After that op-0 must complete with state 0 → the chain will reach op-4 → bit 0x40000/message 0x4150018 (frontend readiness) → an honest StartLV=0.
- To check: who on the camera sends power-ON (FUN_10099ec8 with new!=0 for state 1) when entering LV — reproduce the preamble before StartLV if op-0 does require power after all.
- An honest negative finding: the SDES model from boot = a wedge (recorded, reports/lv-step44-sdes.json).

## B line (camera, handed to the user)

Instructions at the end of the session: the S108 P0 checklist by buttons (0 reflashes) + Captures 1/2 over USB (the FEE channel is already in S108). Data return — the next session.

## Session files

- emulator/lv_step44_runner.py (new; model/sdes/control modes)
- docs/reports/a1-101f-wait-map-s112.json (the A1 map)
- reports/lv-step44-101f.json (the canonical runtime report),
  reports/lv-step44-sdes.json (the SDES wedge — an honest negative),
  reports/lv-step44-control.json (control without flags — a plan; see git)

Honest boundaries: everything above is the [STATIC]/[QEMU] classes (statics + native QEMU); there is no camera data today; the semantics of "error 5" is a conclusion from behavior (the translator {byte1==5}→0x1b is proven down to instructions; the origin of the 5 itself is the SDES-ack hypothesis, strong: the 0x8000 write is observed exactly in the chain).

## S113 (2026-11-07, continuation of the same line A)

1. BOOT FLAKE SOLVED AND FIXED [CAM]. The "intermittent early-boot stop ~50%" is NOT a guest wedge: storage_probe.main took checkpoint 0x100531bc with a default deadline of 20 s, whereas camera_console/ptp_virtual_session/soak_boot give the boot 240 s. Under host load (an AV scan of a cold binary, parallel tasks) the early boot did not make it within 20 s → a TimeoutError before the first fixture; the "stop" traces (lines 610–637) are simply the place where the boot was at the deadline moment (CPU-bound stretches without MMIO writes: the 3 MB image copy, kernel init). The "two sites" (0x1005a2xx / 0x1018c6xx) are two such stretches. Fix: storage_probe.py `s.run_to(0x100531bc, seconds=240, ...)`. No device-model change was needed; the earlier "lost event due to timing" hypothesis is withdrawn.

2. THE ERROR-5 PRODUCER FOUND DOWN TO THE INSTRUCTION [STATIC+QEMU, watchpoints]. New emulator/lv_step45_probe.py (+ lv_step45_runner.py): Z2 watchpoints on the words of the APPCTL completion message (pool 0xc1f99a68, step 0x44; the killing message = the 9th slot 0xc1f99c88) + watches INSIDE the StartLV call window (the display_session.call/guest_call.call wrapper with Z2) + step-by-step inference from the frameless memcpy. reports/lv-step45-model.json:
   - the message: id(+0x10)=0x04000000, event(+0x1c)={01,05}; 0x1006bc86 (tbb: kind 0/1 → op-0, 2→op-1, 3→op-2, 4→op-3) → thunk(0,0x1b) — proven;
   - delivery: FUN_100e6296(ctx,…) a memcpy of the template from the stack (0xc509b714) into the pool slot; the watch stack frames: veneer→0x100e62c3 → FUN_1005d116 (ret 0x1005d127, puts the id into msg+0x10) → called from the common tail 0x1005e35c in the BIG switch FUN_1005e1ea (entry: (ctx, id≈0x04100060+idx, record r5={byte0 kind, byte1 error}); a memset of the 0x44 template on the stack);
   - CONCLUSION: op-0 is killed not by the driver itself but by the service notification forwarder (module 1005): the lower layer sent a notification {kind=1, err=5}, the forwarder repacked it into an APPCTL completion → abort.
   - The next probe (already in the runner): a breakpoint at the entry of 0x1005e1ea with a dump of the record — it will give the id of the failed lower-layer operation (0x0410006X) and the record body.

3. THE ROOT OF ERROR-5 FOUND: the SDES mode request is not "consumed" [CAM, trace]. The full MMIO trace of the same run (reports/lv-step45-model-trace.json, devices.log 41.7k lines) showed:
   - W 0x20065504=0x8000 (a mode request, pc 0x100d99e2) in the op-0 chain;
   - immediately after, the driver starts a TIMEOUT COUNTER: Z50_COUNTER_START channel=7 initial=0xfffff45b terminal=0xfffffffe (=2979 ticks @1 MHz ≈ 3 ms, IRQ 179, code 0x1005b8xx);
   - the status sampler 0x100d9ab4 reads the request register 0x20065504 ITSELF: 0x8000 = "request pending" → on timeout this becomes error 5 → notification → forwarder 0x1005e1ea (branch idx 0, id 0x04000000, event {1,5}) → 0x1006bc86 → thunk(0,0x1b).
   - IRQ87 has nothing to do with it here: the op-0 path polls the register, IRQ registration is not needed.
   - Along the way: 17,345 reads of 0x2c0a00xx/08xx = NORMAL ch8 operation (28 exposure packets, byte-for-byte as on the camera; the status 0x04 sticking at the end of a transaction = the normal residue of 3 header words in RX, cleared by deactivating 0x3c).
   MODEL FIX (prepare_z50.py): z50_sdes_mode_complete now CONSUMES the request (0x20065504 reads 0) unconditionally within ~100 µs; IRQ87 is raised only with a registered INTID (the S112 gate kept); the request path aligned with the arming predicate (frame_model works too). Rebuild QEMU → the lv_step45 sdes runner → expect thunk(0,0) and StartLV=0.

4. DEEPER: the op-0 submit goes through a "failure reporter" — the root question is still open. After the SDES fix (request consumption confirmed by the Z50_SDES_MODE_COMPLETE_CONSUMED log) the {1,5} abort REMAINED. Further decoding [STATIC, watchpoints+decompiled code]:
   - FUN_101f5e78 (op-submit-wait, the decompiled code confirms): every op does `if (DAT_c18c0e40 != 0) FUN_1005f35a(0x60+op)` → trampoline `op|0x04100000; bx [0xc18c0e40]`;
   - [0xc18c0e40] = 0x10058e6b (a veneer → conv 0x1005e1ea). It is registered at boot from module 1005 (site 0x1005d0be: `ldr r0,[r4,#0x18]; bl 0x1015cb1c` — the setter 0x101f7048); before that the field is written by bulk-init (0x1002be8c, template). I.e. the value is legitimately set by the firmware;
   - conv 0x1005e1ea = the "chatter" dispatcher: the id 0x04100060 branch POSTS an asynchronous completion of op-0 with a FIXED {kind=1, err=5} → appctl_mcu_handler → sink+0x60 = 0x1006bc86 → thunk(0,0x1b). Paradox: the same code on the camera would behave the same ⇒ either on the camera [0xc18c0e40]==0, or the event {1,5} is not fatal there (a different sink).
   - THE DECISIVE DIFFERENCE of our call: action=0 (the recipe 0x10535f2c:S,0) and the frontend mode 0xc23879e8 = 0 (not 2!); the startlv-action FUN_101f7134 was NOT executed (0 hits). On the camera StartLV goes with action=3 at mode==2. The camera dump 0xc18c0e00:0x40 breaks off 1 word BEFORE 0xc18c0e40 — comparison is impossible without a new capture (+0x40:0x10 in the next camera session; also 0xc181b1c4:0x8 — the pointer of the sink [ctx+0x134]).
   - Artifacts: reports/lv-step45-sdes.json (boot_watch: 0x1002be8c bulk-init, 0x101f704c←0x1005d0bf registration), the veneer table 0x11d286a0..0x11d287d8 (0x10058e6b @ 0x11d28788).

6. CAMERA SESSION S113 (the user hooked it up over USB, movie 4K24 preview D1A6=1/D0A0=2/D1A2=0; reports/usb-captures/s113-conv-check/):
   - [0xc18c0e40] = 0x10058e6b — the SAME conv-veneer as ours ⇒ the submit via conv is legitimate;
   - sink [ctx+0x134] = 0xc181b96c (AppcStateLv; the vtable captured in full, slot +0x60 = 0x1006b17b). Handler 0x1006b17a: a switch on kind, phase==5 in one of the branches → 0x1b (phase 5 = an honest rejection ON THE CAMERA TOO), but the {kind=1..} branches lead into the LV state machine (0x1006b10e(state));
   - the state block: the mode byte 0xc18c0e1e = 2, sub 0xc18c0e21 = 0 (preview = LV already running); the sub-object sink+0xe8 (0xc181ba54) = 0 on the camera too;
   - 0xc23879e8 = 0 ON THE CAMERA TOO (not a discrepancy).
   EXPERIMENTS AFTER TEARDOWN:
   a) seeding the movie-sink [0xc181b1c4]=0xc181b96c: the aborter 0x1006bc86 is no longer called, BUT {1,5} kills the camera handler too (the phase==5 branch → 0x1b, lr 0x1006b255) ⇒ {1,5} really is a rejection;
   b) THE MAIN POINT: the guards of 0x101f7052 are INVERTED with respect to the hypothesis: mode==2 → an early 0x1c; mode∉{0,2} → the REAL path 0x101f706a → FUN_101f5e78(op=3!) → conv(0x04100063) → message {4,5} = a NON-fatal notification (no thunk/aborts at all). Seeding mode=1 (0xc18c0e1e=01) enables this path. StartLV is now 0x3 = op-3 is simply NOT EXECUTED by the service (wai_flg TMO) — the next blocker: the service loop must take {4,5} and start the frontend-open.
   Tool: .tmp/s113-conv-check/*.py (read-only FEE1/FEE2).

## S114 B1 (evening of 07.11, the S108 camera over USB, the plan "camera first, 3240×2160, 1 build")

B1.2 CAPTURED [CAM] (reports/usb-captures/s114-p1-scan/ + linear2407.json):
- the idle movie 4K24 preview (D0A0=2): 271 mmio groups + a linear dump of 0x24070000:0x1000 / 0x24060000 / 0x24020000;
- a remote 4K24 recording (D1F0=1 → 920A, D0A4=0x400, stop 0x2001): the same blocks DURING recording;
- the mmio scan list (static addresses) is useless for P1 — the live config is written via runtime pointers; a linear scan over whole whitelisted blocks works (FEE2 by words).
MAIN RESULTS:
1. 0x24070e00 = 0x8CD0 (0x8000|3280), 0x24070e04 = 2160 — the ENCODER dimensions [CAM]; 0x24070480 = 0x40000F90 (…|stride 3984).
2. There is NO 4000/2268 in 0x2407 ⇒ the encoder receives FINISHED 3280×2160 ⇒ the final scaler is BEFORE the encoder.
3. Cross-check with imp-deep: the final scaler = the SECOND IMP CASCADE (IMP1, 0x203c0000): input 4000×2268 (+0x048), output stride 3296 = 3280+16 (+0x480), its buffers = pool 0x1b (f236ac00). IMP0 (f2be../f3cf.., stride 3984) = the first cascade. Dual-IMP = TWO scaling cascades, not duplication.
B1.3 STATICS (started, locally: the firewere tree + eg_query; E:\new disconnected):
- imp_applier 0x100e281a: cfg+0x2c/+0x30 → IMP+0x44/+0x48 (INPUT 4000×2268, byte-swapped), cfg+0x10 → tiles, cfg+0x26 → +0xf8..+0x10c (6 words), cfg+0x34 → +0x13c/+0x140/+0x138; there is NO OUTPUT geometry in the applier;
- the output (stride 3296) is written by another path — candidate: the descriptor builder 0x101244aa (+2 stride, +4 W, +6 H) and its 4K branch with baked-in constants (the S67 lesson), plus the seven S105 width stubs (S108 already patched 3840→3280 — most likely THEY define the 3280/3296 of the IMP1 output);
- WORKING HYPOTHESIS: the IMP1 output width follows the encoder table/stubs (S60's 3328 did record, but with a CROP — because the input chain was not retargeted; S108 is retargeted T1 13/8 → full 3:2 without a crop ⇒ the vertical 2268→2160 in S108 is a TRUE scale inside IMP1).
NEXT STEP (statics, with a fresh context): find the exact source of the IMP1 output width/height (the S105 stubs + the 0x101244aa descriptor + the cfg message 0x42180802) → the S114 patch design: 3240×2160 (the same stubs 3280→3240, tables, encoder; the vertical is already true) + P4 (the player preview path) + P3 if it closes. Then gate B3 → one reflash B4.

B1.3 CONTINUATION (evening): 14 width stubs = a function table 0x11e15b08+ (a 0x40 step, `movw r0,#W; bx lr`), no xref literal — a runtime dispatch. S108 patches the first 7 → and the IMP1 OUTPUT (stride 3296=3280+16) FOLLOWED them [CAM-conclusion from captured data] ⇒ the 3240 patch = the same 7 stubs + the table rows + the encoder (the S108 mechanics proven by the camera).
OPEN QUESTIONS OF THE P2 GRID (honestly): the measured period 27.9 best matches the ratios 2236→2160 (28.4) or 3446→3328 (28.2), but NOT the final vertical 2268→2160 (21.0) ⇒ the source of the beat is NOT the last cascade; candidates: the T1 output 3446 against the encoder width (the amplitude grew with a narrow T1 per the P2 terms of reference). Exact localization = pixel analysis of an S114 frame (tools/analyze_movie_frames.py) or the emulator observatory (A5).
NEXT PASS: (1) a quick check in the emulator, an imp_native probe on the 3240 patch (all 7 stubs) — what the output channel will get; (2) the P4 design: player→preview path, width 3240, b-pair class S73; (3) the S114 build, gate B3, hand-off for 1 reflash.

## S115 session (2026-11-07): A1 closed up to the structural limit; a structural conclusion about the emulator

A1 FINAL (in full, all links verified by disassembly + live runs):
- thunk(op,code) = 0x1015ca86→0x101f7ffa: [0xc18c0e1c]=code (the COMMON result byte, NOT +op) + tk_set_flg of bit 1<<op; wait 0x101731ca (the wrapper returns 1=OK); success of FUN_101f5e78(op) ⇔ wait OK && [0xc18c0e1c]==0.
- There is NOT A SINGLE static site of thunk(3,0): all the arms of the state machines (0x1006a13c/0x1006aa20/0x1006abae/0x1006b91e/0x1006bcb4) write 0x1b, 0x1006b23a — 0x1e; the success code arrives as a FIELD of the runtime message (via the callback 0x10058d4d → 0x1005db7a(ctx,a,b), the event dispatcher 0x05040021..2e, tbb @0x1005db90 → messages {0x5000004x} into the APPCTL queue → 0x1005c8a8 → sink/thunk).
- The live chain in QEMU (the lv-step45-flag runs): handler 0x1006b17a {4,5} → getter [[0xc181b090]+0xc4]=0x10058d59 → 0x10058d4d → 0x1015c902 → [0xc181e508+0x28]=callback; 0x102b02ee(1,0): [0xc2011c4c]=1, [0xc201226c]=0 (arrays: enable 0xc2011c48+4n, data 0xc2011e68= 0xc2012268+4n); kick evt-post(0xc1821804, 0x1000). Z2-watch 12 s: NOBODY writes 0xc23877a4/0xc18c0e1c; evt-wait 0x10419d00 not once; in boot there are only 12 wait cells, 0xc1821804 is NEVER waited on ⇒ the consumer of the kick (the LV-driver service) DOES NOT EXIST in our boot.
- movie-mode registration = 0x1005cfa4(ctx,2): it builds the LV session (0x101ac5e0 — init of the queues/mutexes ctx+0x160) and installs sinks with ITS OWN table (0x1005cfb2..0x1005cff0: 0xc181b96c→0x1006af0c etc.). With the real registrar StartLV goes DEEPER: wait 0xc2188860 bit 7 (the mode-transition completion event) > 20 s — the next blocking level [run lv-step45-mode2, 'Stock API did not return', r0=0xc2188860 r1=7].
STRUCTURAL CONCLUSION: honest video in the emulator requires a layer of movie mode-transition services (creation of the LV/recorder tasks, EXMCU/second-core handshakes). This is NOT a point fix but the next big front (=A2). The point consumer chains (A1) are exhausted honestly.
S114-r1 STATICS (for P2/P1): the 4K branch of the output-channel descriptor builder 0x101244aa in S114-r1 — a TRAMPOLINE 0x101245da (nop; ldr.w pc,[pc]) → 0x11e14790: a USB-override block 0xd038c000 magic 'MRP1' (USB-only, there is NO initializer in the firmware — an FEE write), otherwise STOCK 6000/4000/2268 ⇒ without USB the output-channel descriptor = 4000x2268/stride 6000 while the T1 recording is 3446 — they coexist (the camera records clean video ⇒ the reasoning "3446 versus 4000 = conflict" is NOT confirmed; the actual coupling of the stages requires frame data from the camera).
THE NEXT CAMERA SESSION (the script is ready, .tmp/s115-camera/capture.py):
(1) P2: capture an mdat chunk of the S114-r1 clip (≥2 GOP) → the pixel period;
(2) P4: the resizer/IMP registers while playing back a wide clip;
(3) A1: 0xc181e508:0x40, 0xc2011c48:0x20, 0xc2012268:0x20,
0xc1821804:0x10 in movie preview (the live values of the LV driver).

## S115 camera session (2026-11-07, evening): P2 MEASURED, P4 = blocked by firmware

- P2 [CAM]: a 12-s clip of a wall was captured (S114-r1, 4K; 234 MB ~156 Mbit/s; the mdat of clip no. 2 was found at 0x2a0000 — the moov changes the size!), the stream = length-prefixed NAL + SPS/PPS from the avcC header (they are absent from the stream). Frames 3248x2160. Vision+FFT: a VERTICAL comb dominates, period ~13-16 px (fundamental 12.9-15.6 + harmonic 31.3) = the beat of the T1 output 3446 against the encoder 3248 (prediction 3248/198 = 16.4 px) [CAM]; a weak vertical ~26-29 px (the 20.0 IMP prediction / the old 28.4 — not resolved, [HYP]). FIX DESIGN: the T1 output width must match the encoder (3446→3248-class) + a recomputed filter/b (the S73 class; the phase limits <=5 and the tail +0x176 are mandatory).
- A1 [CAM]: the live words of the LV driver in movie preview: [0xc181e508+0x28]=0 (the start completed), the stable pair 0x10058dab at +0x30/+0x34, state +0x10=9; the cells 0xc1821804 = 4 pointers to kernel objects; the channels 0xc2011c48/0x2012268 = the registry of EXMCU channels with names ("GuiSw...S1/FL1") and a pointer to 0xc181b090 ⇒ the consumer of the kick = an EXTERNAL MCU (like the STM32F412 in z62_qemu). FEE2 words() SHIFTS bytes at non-16-aligned addresses — exact reads only via c.ram().
- P4 [CAM]: plugging in USB kicks you out of playback and does not let you back in; the record button is locked by USB (long known); NOT A SINGLE successful capture in playback in the logs (all "PLAYBACK" labels = video-idle or errors) — the remark in z50_debug "FEE works in playback on S108" is downgraded to [HYP]. THE WAY: the player log to the card in the next build (S115), USB not needed.
- Side traps: the handle of a PTP object in a file = hex without 0x (int(x,16)!); the moov size floats -> look for the mdat by its tag; gcc in the PATH of the background shell (30 test "errors" = the environment).
- Sub-assistant reports on other people's emulators: .tmp/s115-repos/report-*.md (transfer: the Virtual Bus-Wait of z62 ~40 lines of TCG; the drain 0x014a0000 of z7/z30 == our v10 IMP done-bits [independent confirmation]; the codec bridge of z8/zr = a QOM device, input from firmware-registered surfaces, the MOV is written by the native muxer — our A3 course is right; om-emu: an idle event-delivery point + named errors).

## S116 offline session (2026-11-07 night → 08): S115 built, A2 opened up, the b-gate extended

The camera was not touched (by the user's decision — only the last stages). Everything below is offline: emulator/Unicorn/QEMU + statics.

### P2: the beat-free plan baked into S115 (output/open-gate-s115/EG1630VM.BIN,
### sha 8858a7f2…, +308 bytes)

Reconnaissance showed: the standing S114-r1 ALREADY carries a full live-override (FEE5/PRM1 0xd038c000: substitutions of T1/T2/size/buffer/tiles/unit/imp_rect/quarter, the client z50_params.py; the FEE3 patcher of b; FEE0/1/2 reading) → the P2 fix was trialed live WITHOUT a reflash, and a failed b is survived by a sweep.

- The rule b(W) = round(492 + (4000−W)·4/9) = (20432−4W)/9 falls EXACTLY on all 4 camera points of the line (4000/492, 3968/506, 3446/738, 3440/741); it is independently confirmed by the Z7 stock 4/3 (a slope of ~4/9). The acceptance window is wide (at 3446: 738..1392). => b(3248) = 826 [HYP until the camera].
- FACT: in the standing S114-r1, T2+0x1a = 4000 (the 3446 edit was only in the S62..S83 branch) → the chain ran with THREE uncoordinated widths: T1 3446 / T2-stage 4000 / encoder 3248. S115 aligns all three at 3248:
T1 +0x170/+0x172 = 3248/5278 (=3248·13/8, the Nikon convention in=out·num/den; the cost is ~5.7% of the horizontal), the filter 13/8/tail-13/a-10 unchanged,
T2 +0x1a = 3248, b = 826, the stub constants of the s84 descriptor 6000/4000 →
4880/3248, the frame literal → 0xA8E1C0, row5 −198, quarter 861/430 → 812/406
(the live-plan convention W/4,W/8). The encoder/mode rows are already 3248 (S114).
Fallback plan B (if 826/the 1:1 cascade is not accepted): 3200×2160, step 7/4
(P=2, the full field 5600, tail 7) — with the same live mechanism.
- v6 T4b: the opt-in Z50_RESIZER_B_PREDICTED=1 accepts pairs EXACTLY on the 4/9 line (log hypothesis=1); offline values remain honest-unknown. A Windows subtlety: getenv in a DLL (mingw CRT) does not see the Python os.environ (two CRTs) => the allocator wrapper z50_v6_alloc_resizer_b_predicted (like alloc_2016). Tests: test_open_gate_v10 21/21 (incl. the standing-S114 pairs: (3446,492)→rejection as on the camera in S63..S72, (3446,738)→frames).
- pipeline honest: isp_failure 6 width_b_pair_unknown (evidence=D — honest); with the opt-in: isp_failure 0, producer [3248,2268] hypothesis=1.
- recording_lab: S115 == S114-r1 (20 unknown / 0 rejected / 0 error).
- photo_safety: photo_safe=true (the step=='S115' branch was needed in the probe — otherwise it fell into the else→S90 builder and broke the exact-rebuild check).

### P4: the RAM-ring log in S115 (no card and no USB at the moment of playback)

The ring 0xd03a0000 (16 KiB, magic 'P4J1', 1023 slots, header {magic,count,
seq,resv}), armed from boot, without gates. Three hooks (8/8/10 bytes, PC-independent prologues, overlapped in the stubs): 0x101244aa (the output descriptor, all branches — preview/record/player), 0x10115578 (the T1 writer), 0x10111050 (IMP-size).
Slot = {r0, r1, seq, tag}: the geometry of each configuration. Reading: FEE0
after playback (0xd03a0000 is inside the whitelisted 0xc0000000-0xd1000000),
do not power off. Tests: test_open_gate_s115 7/7 — hook transparency
(identical MMIO writes for an identical record), the log/tags, saturation
(slots 0..1022 exactly within 16 KiB, beyond that only seq), the plan bytes.
Harness fixes: isp_selection_lab/blind_check_lab map 0xd038c000+0x24000
(otherwise the native builders crash on ring writes).

### A2: the mode-transition producer found (statics, ghidra-full)

- 0xc2188860 is COMPUTED at runtime (work 0xc2188bd4 − 0x374) — hence no static references. The creator: the module init 0x10241f3a →
0x10193872 (creates the flag + the waiter task 0x101935d0, mask 7, timeout
work+0x70=3; handler 0x10193712(pattern): bit0=dequeue+start, bit1=
advance, bit2=completion→next). The orchestrator 0x10193600 (3068 live
iterations in QEMU — the machine EXISTS and works, waiting for completions).
- The setter of bit 2: 0x10193908(msg{[0]=tag 0x42E0nnn}, ctx, r2=0/1→bits 2/8),
  called via the bridge 0x101b4038 (notify 0xc188f308+8 (0x42e0039) + tail);
  the trigger = the step messages from the state-table dispatcher 0x101f5954 /
  0x104ac408 ← ... ← 0x102dcf2c; in hardware the steps are completed by the ACK of the external MCU
  (consistent with the GuiSw registry on the camera).
- THE MAIN TRAP OF THE SESSION: in the base FIXTURES StartLV ran BEFORE the extra fixtures →
  0x1005cfa4(ctx,2) and the ACK in mode2/mode2ack were NEVER executed (an audit
  of session.json: the calls jumped 0x1005d136 → 0x10535f2c). Fixed
  (replace_startlv): the order is now registrar → completions → StartLV;
  + the mode2pre mode (pre-setting bits 0-2 via our own wrapper
  0x10172e60(0xc2188840,7)). The first retries ran into the known
  intermittent boot stop; for the final mode2ack2 run see the report.
- The next A2 step (an emulator model): modeled on the z62/S112 pattern —
  an EXMCU-ack model delivering the 0x10193908 equivalent on the kick
  0x102b02ee/evt-post(0xc1821804,0x1000); the criterion — mode2ack brings
  StartLV to an honest return.

### Sensor blob → the T2 model (unit 1)

Z50_SENSOR_BLOB=<path> (QEMU) / z50_v6_load_sensor_blob (ctypes): 24×0x50
camera records; a cross-check of the ch8 window against the mode height
(sensor_blob_match, MISMATCH/WIDTH logs), observability only — the window is not
changed. Test 4/4: (308,3174)→mode 13, (32,3728)→1, (308,1058)→15,
(0,1242)→19; the decimated photo (106,1132) honestly = no match
(the window ≠ the recording height). Unit 2 (a design for the future): deliver
the calibration blocks via our own NOR→RAM copy of the firmware.

### Miscellaneous

- z50_params.py: --in-width (T1+0x172), --b (T2+0x7c), --size-from-width,
  disarm --from (restoring row5 from the image of the current firmware).
- the quarter discrepancy with the lab (812 vs row5/4=944) — the same class as that of the
  WORKING S114-r1 (861 vs 994): the lab rule is not a hardware
  limit; the printout = the live convention (the identity of arm/bake).
- Commit: 1cbd449 (S115+tools+the A2 progress). Next: the sensor blob,
  docs, the mode2ack2 result, run_tests.

### A2 addendum (the final run mode2ack2,_attempt 3)

A slice of devices.log across the log_before/log_after fixtures (byte offsets!):
- 0x1005cfa4 (the registrar): executed, probe point hits 1; no EXMCU traffic.
- ack1 (0x10193908 tag 0x42e0039): executed (hits 2) → THE MACHINE MOVED:
  `Z50_SPI0_TX words=16 data=020a,0097,0000,...` — the next step of the transition
  SENT a real SPI0 request to the external MCU (the 0x0a02/0x0097 class) and waits
  for a reply. The EXMCU model does not answer this request → the transition stalls →
  StartLV waits on 0xc2188860/7.
- THE A2 CHAIN IS PROVEN in QEMU: the completion bit → handler advance →
  the next step → SPI0 to the EXMCU → no reply. The next A2 unit = a model
  of the EXMCU reply to the 0x0a02 class (experiments with the reply form marked
  [HYP], or sniffing ch0 on the camera at the next hookup).

## S116 addendum 2: porting the Virtual Bus-Wait from z62_qemu + the adoption matrix

The user asked to re-check what from the studied repositories (the docx
"Camera firmware emulators on GitHub", the reports .tmp/s115-repos/report-*.md)
is actually adopted. The full matrix:

| Source (license) | What | Our status |
|---|---|---|
| z62_qemu (GPL-2+) | **Virtual Bus-Wait** (TCG before_mmio + a CPU subtype) | **PORTED (S116)**: patches of cpu-ops.h/cputlb.c via prepare_z50, models/nikon-z50-bus-wait.h, Z50_BUS_WAIT=1, the default unchanged |
| z62_qemu (GPL-2+) | MCU Wire Bus (a file bus, real STM32 fw) | NOT portable (M, we have our own EXMCU path; the known/level-bits pattern is accounted for in bus-wait) |
| z62_qemu (GPL-2+) | RAMBlock windows, QOM snapshots, virtual_sd, LCD | postponed (no current need; virtual_sd ≈ our create_sd) |
| z30/z7 (GPL-2+) | gdb-assisted calls (guest_call/display_session) | ALREADY OURS (imported from upstream/z30-qemu/tools) |
| z30/z7 (GPL-2+) | drain 0x014a0000, 4 drain requests | confirmed independently by our T8 (the done-bits match); the drain-on-frames counter — in the A3 backlog |
| z8/zr (GPL-2.0) | a codec bridge at the device boundary, a native muxer, ≥1 audio packet | DOCUMENTED as the A3 course (not started: A2 comes first) |
| om-emu (NO license) | the idle delivery point, loud names, the producer stand-in, the fence proof | PATTERNS into the A2 design (see below); the code is NOT portable |
| zve10 (PolyForm NC) | fence-proof | the methodology accounted for (the S59 Effects trap), the code never |
| NikonFirmwarePatch (GPL-3) | "all heights must agree" | absorbed into S52+ |
| magiclantern 70D | — | not applicable (DryOS, x86-coin) |

The om-emu patterns → the A2 design (the next unit, EXMCU-reply):
1. The stand-in of the PRODUCER, not the receiver (S-SEND): first a map of "who must
   post 0x42E0nnn" (already available: 0x10193908/the bridge 0x101b4038), then a model
   of the EXMCU reply to SPI0 0x0a02 — exactly their "unblocking of queues by a whitelist".
2. Delivery at the idle point / one action per step / the rx-callback before
   the tx-callback — determinism without races for the reply model.
3. A loud name instead of a spin — now ours too: Z50_BUS_WAIT_TIMEOUT
   (a core freeze on polling 0x04282014/0x04282018 without a model behind the bits).

### Bus-wait port details (S116)

- Patches to the QEMU sources (via the shared section of prepare_z50, idempotently):
  cpu-ops.h — the field TCGCPUOps.before_mmio; cputlb.c — a helper + calls in
  int_ld_mmio_beN / int_st_mmio_leN. The stock classes leave it NULL.
- models/nikon-z50-bus-wait.h (an adaptation of nikon-z6ii-cpu-wait.h, attribution
  Fly-beep-256/z62_qemu): the subtype nikon-z50-bus-wait (cortex-a15) copies
  the parent sysemu/tcg-ops and sets before_mmio; freezing only 4-byte
  READS of 0x04282014 (needed 0xc0: bit6 idle + bit7 CAPCOM) / 0x04282018,
  when z50_exmcu_known_mask does not cover the needed bits (idle-test / capture-sync /
  SYSTEM-peer are considered known); the check of "a recoverable scalar
  LDR without writeback"; saving of regs/CPSR/the instruction bytes; EXCP_HLT;
  a poll of 100 µs of virtual time; resuming CF_MEMI_ONLY|CF_NOIRQ|1
  (only the original load is retried, the value is provided by the ordinary MMIO callback);
  the timeout Z50_BUS_WAIT_MS (5000) → Z50_BUS_WAIT_TIMEOUT (a named hang,
  the core stays halted, the second core lives). A level is never substituted.
- Enabling: Z50_BUS_WAIT=1 in machine init replaces the cpu_type; the default —
  a stock cortex-a15, the behavior byte-for-byte as before (control: S13 = 1003).

## S117 on the camera (2026-11-08): the hang is NOT from the ring; the diagnosis = unbaked IMP linkages

The user flashed S117 (the card formatted in the camera): the record button hangs the same way as S115/S116 (a static frame, endless writing to the card).
Hence the ring relocation (the pool hypothesis) was NOT the cause of the hang.

### Live data (z117_hang_probe.py, reports/usb-captures/20261108-072827-s117-4k30-hang)

The remote 920A recording lived the full 22 s, PTP alive the whole time; two full
slices BEFORE the stop + one after (EndMovieRecord 0x2001, D0A4 → 0x400):

- The ring 0xd0800000 works (P4J1): the pipeline is ALIVE — the output
  descriptor builder (tag 3) retries endlessly at ~1.6 Hz with new r1 buffers;
  T1 (×2) and IMP-size (×3) were configured once and that is all.
- The geometry applied: T1 0x20069e70 = 3248/5278, stage 3248×2268,
  IMP0 3248×2268, tiles 896/896/800 (the native split of 3248), the resizer
  with full frames (line_cnt 2268), afec=1 (dual solved), afd8=1.
- **IMP1 was never configured** (size/+0x18/+0x360 = 0) — the S75 class.
- Pool 0x1f during recording in-use=2 (the descriptors 0xc2ad19e0/0xc2c07d78) —
  the pool theory is closed by data: the ring/PRM1 are not involved (PRM1 is a clean 0x55).
- The frame size 0x2006953c = 0xa89ae0 = 4872×2268 (a row = W·3/2 without
  alignment) with the stride register 4880 — the stock 4000 gives no such
  discrepancy (6000 is aligned by itself); the question is open, the armed test will show.

### The root

The working FEE5 arming (z50_params.parameter_set) sets 9 families of overrides;
S115 baked 7. The unbaked ones are the width-side linkages of the IMP side, both live on stock:

1. The IMP rectangle +0x40c = 0x0f8c000a (x=10, w=3980 = 4000−20) on
   the 3248 chain: the window of the right IMP is out of frame → the configuration breaks down.
   Source: the rows {w:3980, h:2240} of table 0x11369494 (5 identical copies;
   x=10/y=14 at 0x113694a8); the writer 0x10111910 (the S88 hook at 0x1011192c
   substitutes the word only when armed). A check of the working reference
   (s108-impdeep-in-recording): the IMP cascade of armed-S108 held at the stock
   4000 (IMP0=IMP1=4000×2268, 6 tiles, rect 3980@10, stride 6000) — the 3248
   was taken only by the encoder; therefore the rect/unit there were correct and the recording
   finalized.
2. unit 0x2020 (table 0x11304ec8, entry 2 = 0x11304f00): the width +0x18
   remained 4000, the words +8/+0xc/+0x10 = 0x2249 (the S86 proof: the register
   0x20202048 = 4000 with the resizer at 3440). Arming: 3248 and
   round(0x3000·3248/5600) = 7127 = 0x1bd7 ×3.

### S118 (EG1630VP.BIN, 25bf3d17…)

S117 + exactly 18 bytes of data: five rows of rect w 3980→3228 (0x11369494..a4),
unit width 4000→3248 and 3×0x2249→0x1bd7. Gates: 13/13 (the diff = exactly these
bytes), photo_safe=true (an exact rebuild), recording_lab 20/0/0, pipeline
honest unknown with b=826 (the mapping of the ring 0xd0800000 was added to the blind lab —
S117 inheritance, without it UcError). Order: first a live FEE5 arming of
rect+unit on the standing S117 (a trial recording must finalize — these are
exactly the S118 values), then one reflash.
