# Map of the one-shot slots and the op wrappers of CaptureService (step 28, blueprint)

[Русская версия](slot-map-step28.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\slot-map-step28.md.

Each wrapper: `frontend_request_store(N, req[4])` (the completion sink of
"request N") + a tail call of the op handler `0x10143628(op M)`. Slot N is
taken one-shot (`frontend_request2_api(N)` = `0x100758ec(N)`) when
request N completes; the result is delivered by a trampoline through
`frontend_request_send(N, value)` (`0x1007590c/912`: `r0 |= 0x04150000; bx r2`).

The wrapper layer (sites = calls of `0x100758e4`), S13 `b3cb6829…`:

| slot | store site | tail op | comment |
|---|---|---|---|
| 3 | 0x10143a38 | 4 | light path: request 3 → completion → 0x04150003 → mode 2 |
| 4 | 0x10143a4a | 4 (bl) | op-4 (LV start): sink 0x101fcd41 |
| 5 | 0x10143a8c | — | op-5 |
| 6 | 0x10143b84 | 0 | |
| 7 | 0x10143bfa | 6 | |
| 8 | 0x10143c3c | 9 | start op-8 → op-9 |
| 9 | 0x10143c4e | — | |
| 10 | 0x10143c8a / 0x10143c9c | 11 | start op-10 → op-11; driver case 2 takes this slot |
| 11 | 0x10143c9c | 12 | |
| 12 | 0x10143cb0 | — | |
| 13 | 0x10143dce | — | |
| 14 | 0x10143df4 | 4 | |
| 15 | 0x10143efc | — | |
| 16 | 0x10144350 | — | |
| 17 | 0x10144394 | 0 | |
| 18 | 0x101443f4 | — | |
| 19 | 0x1014483c | 1 | |
| 20 | 0x10148038 | 0 | |
| 21 | 0x101480e2 | — | |
| 22 | 0x10144858 | 0 | |
| 23 | 0x1014487c | 0 | |
| 24 | 0x101448a8 | 1 | |
| 25 | 0x101448e0 | — | |
| 26 | 0x1014490c | — | |
| 27 | 0x101484aa | — | |
| 28 | 0x101449fe | 1 | |
| 29 | 0x10144a2e | 1 | |
| 30 | 0x10144a8a | 1 | |
| 31 (0x1f) | 0x10144aac | — | the driver's second slot (case 4 / branch merge) |
| 32 | 0x10144af6 | 0 | |
| 33 | 0x10144b24 | 0 | |
| 34 | 0x10148a50 | — | |
| 35 (0x23) | 0x10143d50 | — | see the enqueuer 0x10142302: byte+7 := 3, slot 0x23 |
| 36 | 0x10143db4 | 6 | |
| 37 | 0x10143b80 | — | |
| 38 | 0x10148be0 | — | |
| 39 | 0x10148d7a | — | |
| 40 | 0x10146b88 | — | |
| 41 | 0x10148da6 | — | |
| 42 | 0x10148a90 | — | |
| 43 | 0x1014765c | 0 | |

Slots 10/11: two write points — 0x10143c8a (take→send, dispatching the result) and
0x10143c9c (store→op 12?; the boundaries are refined by dynamic runs — static decoding of the
tbb family is unreliable, trust the traces).

The real startup path (with the byte `0xc23879b1 = 1`): op-0 (class config, PREPRO buffer) →
op-0x13 → driver case 2 (class 2/3) → slot 10. Empty → stop.
On the camera, slot 10 is filled by the start of op-10; for that, the chain of op starts must
be running — it begins with the CaptureService API (`0x10147b00…`), which enqueue the wrappers
through `0x1013b5fe`. Next step: enumerate the API calls the camera makes between op-0x13 and
op-10 (in the real shooting UI flow) and reproduce their order in the emulator; the
RAW/MIPU/ISP/TG engines are synthetic responses following the zr-qemu scheme
(`upstream/zr-qemu`).

## Table of the CaptureService API and the chaining mechanism (step 28)

The API functions (`0x10147b00…0x10147d50`) keep pointers to their wrappers in literal pools
(`0x10147d54–84`) and enqueue them through `0x1013b5fe`:

| API | wrapper | role |
|---|---|---|
| 0x10147b18 | 0x1013b56d | "request 2": apply the class config (gate `0x1013b52a` → `0x1013b05c`) |
| 0x10147b3a | 0x10143a33 | registration of the mode 1 sink |
| 0x10147b4c | 0x10143a45 | LV start: request 2 (if 0xc18c065c==0) + op-4 |
| 0x10147b80/8c | 0x10143a85 | op-5 |
| 0x10147b98 | 0x10143bf5 | mode 3 |
| 0x10147baa | 0x10143c37 | mode 5 |
| 0x10147bbc | 0x10143c49 | mode 6 |
| 0x10147bd6 | 0x10143c85 | mode 10 |
| **0x10147bf8** | **0x10143c97** | **start of op-10 (slot 10)** — there are no BL callers |
| 0x10147c08 | 0x10143cab | — |
| 0x10147c5c/80/caе | 0x10143d03/d3f/dc7 | — |

**The stage chaining mechanism is data-driven through the sinks in the slots:**
the completion of op-N takes the sink from slot N (`frontend_request2_api(N)`) and
calls it (`blx`); `0x101fcd40` is exactly this dispatcher — the notifications
`0x0415000N` are its calls with result codes. The pointers to the next
stages are passed in the fields of the request blocks (`req[4]` and neighboring ones), so
in ROM there are no API literals — they arrive through data. The APIs without BL callers
(0x10147bf8 and higher) are stages that the camera calls through such
request fields from the shooting UI flow.

Consequence for step 28: for slot 10 to be filled, the native order of the stage calls
from the shooting UI (between op-0x13 and op-10) must be reproduced,
not single fixtures.
