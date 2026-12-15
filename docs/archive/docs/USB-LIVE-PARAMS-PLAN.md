# Universal video build: pipeline parameters over USB without reflashing (design)

[Русская версия](USB-LIVE-PARAMS-PLAN.ru.md)

> Archival document. Original: the emulator project documentation, 2026-11-03.

Goal (2026-11-03): one firmware in which every parameter of the 4K pipeline is set over
USB on the fly, instead of a new build for every experiment.

## Why it cannot simply be "written into the firmware"

The EG area is read-only for the CPU (QEMU: a write → Data abort DFSR 0x81d,
[`emulator/guest_store_probe.py`](../../../workspace-2026-12-16/emulator/guest_store_probe.py)). The filter and size tables live in EG. Nikon has no
ready-made debug mode for the video pipeline: the service channel 0x94FD/FE/FF
(F001…F2Bx) works with NVRAM / service items, and F02E/F030 modify NVRAM — they must
not be used. Therefore: hooks at the consumer functions that, when a RAM substitution is
armed, substitute values from a RAM area written over USB.

## Substitution points (found statically, S70R/S83)

| Parameter | Where it is taken from | Method |
|---|---|---|
| T1 horizontal filter and output width (+0x170) | `0x10100efa(type)` → pointer to the 0x178 B record (table `0x1136e4dc`) | return hook: type 8 → pointer to the RAM copy |
| T2 vertical filter, b, output width (+0x1a) | `0x10100f24(type)` → 0x94 B record | return hook (generalisation of S73) |
| 4K 3840×2160 size table | `0x101e6118`/`0x101e6122` → pointer | return hook: code 2 → RAM copy |
| Step/width/height of the resizer buffer | `0x101244aa` (movw 6000/4000/2268 in the 4K record branch) | exit hook: rewrite desc+2/+4/+6 |
| Frame size | `0x1012464a` (literal 0xcfa440) | exit hook: substitute r0 |
| ISP line 5 (`0x11e07e64`) | no direct references in EG — probably a copy in RAM at load | find the RAM address (search over USB), write directly |
| Sensor window (register 0x0000) | FIFO ch8 `0x1006990c` (S49/S50 fixed hook) | parametrise from RAM |
| Encoder/descriptor widths (S61: 0x100abdcd, 0x100b018b, 0x100b16a3, 0x101230e7, 0x10293605, 0x10297665, 0x102977b3, 0x106459cc…) | movw in code | exit hooks at 5–7 functions (second stage) |

## USB commands

- FEE5 (new, 94FE with a data phase or a series of 94FD writes one word at a time): write
  into the parameter RAM area `0xd0389000…` (video only, D1A6=1; the area lies outside EG
  and outside the pools).
- An "armed" magic + a checksum of the block; without them all hooks keep the stock behaviour.
- The existing FEE0/FEE1/FEE2/FEE3 and the S82 log are kept.

## Limitations

- The changes take effect for the next start of recording (the values are read when the
  pipeline is set up); they cannot be changed during recording.
- If the parameters hang the camera, a battery restart clears RAM — the firmware returns
  to the stock 4K.
- Every hook is verified in Unicorn/QEMU in the same way as S73–S83 before installation.

## State

S83 (3440, b=741) on the camera, 2026-11-03: the substitution of b worked (hits=1), USB
disappeared ~1 s after the start, the log was not read to the end (2 preview records were
recovered from the FEE2 answers). A manual recording without the USB substitution hung as
expected (b=492 at the new width → resizer of 8 lines, as in S63–S72). The universal build
has been assembled: S84, see output/open-gate-s84/INSTALL-RU.md (document not included).
ISP line 5 is confirmed in RAM at `0xc18fa850` (QEMU).
