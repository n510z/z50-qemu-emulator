# S145 — a Bluetooth gamepad for NES.NKA (an HID host in the ARM926, no reflashing)

[Русская версия](bt-gamepad.ru.md)

> Archival document. Original: [`Z:\proshivka\emulator\docs\research\BT-GAMEPAD-RU.md`](../../../workspace-2026-12-16/docs/research/BT-GAMEPAD-RU.md), 2026-11-13.

Date: 2026-11-13. Image: `output/apps/s145/NES.NKA`, SHA-256
`d4018d39ea20a32c69879452c9b3373d217cdf488c005ce0b40283d6e27e50e5`
(a copy of `Desktop\test\s145\SNAKE.NKA`). ARM926 code: 6188 bytes, SHA-256 `2f092262…d5ff2b`.
**Not verified on the camera.**
Tags: [STATIC] from the image bytes, [UNI] Unicorn, [CAM] camera.

## 1. Initial facts
- [CAM BTSCAN v5, `E:\BTSCAN.TXT`] a request to BluetoothService "mode 0", then starting the
  classic {1,0} → `CAM_Inquiry` finds the `8BitDo Pro 2`, address `00:00:00:00:00:00`,
  COD `0x002508`.
- [STATIC] Among the 115 CAM commands (IPCU channel 2) there is no HID and no direct L2CAP.
  The HID host must be added to the ARM926.

## 2. How the code gets into the ARM926 without reflashing [STATIC]
- The EG task `0x102f9874`: a DMA copy of the block `0x119ec030` (`[0x11c32ef0]` = 0x246ec0
  bytes) into `0xc1000000` → waiting for a flag → releasing the reset `0x101d961c` → running →
  asserting the reset `0x101d9616` → a copy again. Reset = bit 0 of the register
  `0x0428105c` (`0x101d95d2`): 1 — the ARM926 is halted.
- While the bit = 1, the application writes: the HIDH926 image into `0xc1235d00` (the zero tail
  of the block up to the page table of the ARM926
  `0xc1238000`, no references to it), a word of the stack handler table `0xc110a420` (class 1,
  code 0x0b =
  CAM_SetDebugMode, stock `0xc108dfa7`), 566 BL calls of the disabled log `0xc11047ec` →
  `hidh_log`.
  Before writing it is checked that all of this is stock; after — that the reset bit is still 1.
- The A7 page table is static, `TTBR = 0x10030000` (`0x1002bcf0`): the sections `0xc10…0xc12` —
  AP 1, TEX 4, C 0, B 0
  (privileged code can write, without cache). The ARM926 table `0xc1238000`:
  `0xc1000000…0xc13fffff` C 1 B 1
  (its own memory is cached), the rest of the DRAM without cache. Therefore HIDH926 itself
  cleans/invalidates cache lines (cp15 c7).

## 3. HIDH926 (`tools/nka/bt/hidh926.c`) — the stack functions [STATIC]
| Address | What | How it is known |
|---|---|---|
| `0xc1076a08` | L2CAP_RegisterPsm (public, sets `+0x10 = 0xc1076ba9`) | the SDPC/RFCOMM calls, the log "PSM Registered" |
| `0xc1076a4a` | L2CAP_ConnectReq(psm, PSM, remDev, settings, &cid), 2 = in progress | SDPC `0xc108890e` (PSM 1) |
| `0xc1076ac6` / `0xc1076af6` | ConnectRsp(cid, result, settings) / DisconnectReq(cid) | RFCOMM `0xc108840c` |
| `0xc1054090` / `0xc105444c` / `0xc1053c3e` | CMGR Register / CreateDataLink(h, addr) / GetRemoteDevice | SPP_Open `0xc1057e48` |
| `0xc1096c06` / `0xc1096c1e` | the reply to a CAM command / an event to EG (code, p1, p2) | the stack handlers `0xc108e0ca` |
Parameters of the L2CAP handler: `+0` event (1 request, 2 connected, 4 disconnected, 5 data),
`+2` status, `+4` remDev,
`+0x10` length, `+0x1c` data. The CMGR callback(h, event, status): 1 = the communication link
is up.
The sequence: OPEN → RegisterPsm(0x11) → CMGR link (the address in stack order, the low byte
first) → L2CAP 0x11 →
on "connected" L2CAP 0x13 → READY. The report `A1 …` from the interrupt channel → a 16×32-byte
ring → the event `0x4009`
(p2 = 'R' | seq | length). The pairing confirmation request `0x4002` (p1 = the device) is
confirmed by the application through
`CAM_SSPCONFIRM 0x102fa4a4(p1, 1, cb)` (→ ARM926 `0xc1049556`).
The shared block `hidh926.h`: the command (written by EG), the state, the report ring, the
stack log of 128 entries.

## 4. The EG part (`tools/nka/bt/btpad.h`, `padmap.h`, `nes/nes_main.c`)
- `btpad_begin`: the installation (or "already installed" by the magic), its own handlers of the
  events `0x4002/0x4005/0x4006/0x4007/0x4009`
  (the old cells `0xc1d89270` are saved and restored), mode 0, starting the classic, the STATUS
  command.
- The layout without an HID descriptor: a rest snapshot from the first report; hat = a byte with
  rest 8/15, stick = bytes with rest
  0x60–0xA0; A/B/SELECT/START are trained by pressing. Stored in `NES.CFG` (NCF2, 76 bytes; NCF1
  is read).
- Menu: GAMEPAD (BLUETOOTH ON/OFF, SEARCH, SET BUTTONS, FORGET PAD, the list of found pads).
  Log `A:\BTPAD.TXT`.

## 5. Checks
| Check | Result |
|---|---|
| [`emulator/test_hidh926.py`](../../../workspace-2026-12-16/emulator/test_hidh926.py) (stock ARM926 + HIDH926 in Unicorn, the real L2CAP_RegisterPsm) | 6/6: commands and reply, the order of the stack calls, the address, the channels up to READY, the reports, the log through the substituted BL |
| [`emulator/test_apps_s145.py`](../../../workspace-2026-12-16/emulator/test_apps_s145.py) (NES on the Cortex-A7 + the ARM926 from the memory written by the application) | 5/5: a saved gamepad → connection → training → play (the sprite moved) → pause SELECT+START; search/selection/pairing question; refusal with a running ARM926 (nothing written); an old NCF1 |
| `test_apps_s142.py` (now on the saved S142), `test_apps_s140.py` | 9/9, 4/4 |
Not verified: the radio, pairing, the real CMGR/L2CAP, the format of the Pro 2 reports, whether
the free PSM slot is enough
(5 classic; on refusal — the code `0x100c` in the log), whether the ARM926 stays in reset with
Bluetooth off.

## 6. What to look for in `A:\BTPAD.TXT` after the experiment
`install 1` (or `-1`: the ARM926 was running), `mode0`/`start` = 11 (success), `hidh status=0`,
the stack lines (`L2CAP: …`,
`MeCon: …`, `MeSec: …`), `cmd 1 … answer=1009:00000002`, `connected`, `reports=…`.
