# Review of the "Аппаратная Архитектура Nikon Z50.docx" document (01.11.2026)

[Русская версия](hw-arch-doc-review.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\HW-ARCH-DOC-REVIEW-RU.md.

Source: `%USERPROFILE%\Downloads\Аппаратная Архитектура Nikon Z50.docx`, 57 thousand characters of text and 130 pictures.
The document is a compilation. It combines FCC/Murata data, Linux drivers for the Socionext Milbeaut M10V
and a retelling of three earlier user docx files ("Development and modification of firmware",
"Emulation of the Nikon Z50 in QEMU", "Technical documentation"). The formulas and the numbers in
the formulas were lost at export. Below is a verification against the real EG Z50 C2.60 (sha 57e834fa…, base 0x10020000).

## Confirmed against the EG bytes

| Claim | Check |
|---|---|
| The string `SMP T-Kernel Version 1.00.01` at 0x10052F49 | present, exactly at this address |
| The ITRON calls `acre_*` are used by the Wi-Fi stack | at 0x11C1A9C0 there are **strings** `wlanapi_sys_initwmmtsk acre_flg …`, not a wrapper table |
| svc #6 + code 0x80NNAA00, T_CTSK +0x08 entry, +0x30 oname | already established by the project ([`research/TKERNEL-S27-RU.md`](../../../workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md), [`tools/audit_tkernel_abi.py`](../../../workspace-2026-12-16/tools/audit_tkernel_abi.py)). The name offset +0x28 from the document belongs to another T-Kernel version; on the Z50, with TA_ONAME, +0x30 is used |

## Not confirmed or wrong for the Z50 C2.60

* The table of "firmware functions" (0x1017081E delay, 0x102697F4/0x1026984A,
  0x103F9C0A, 0x10413FF4, 0x10414756, libpng 0x104311F4…0x10431738, 0x104FFB19):
  in the EG Z50 C2.60 and in the Z30 these addresses land in the middle of functions.
  They are not entry points. Do not use without a new check.
* "ROM base 0x90020000 for Ghidra": the EG executes and is patched at 0x10020000
  (dozens of builds verified on the camera). 0x9002xxxx is at best a physical mirror.
* Image-DMA "+0x00 CTRL … +0x10 XA_XB …" and the row-tail invariant are taken from the same
  generalized comparison with M10V/EDMAC as in "Эмуляция Nikon Z50 в QEMU.docx".
  There are no Z50 registers there (see [`research/DIAG-S28-RU.md`](../../../workspace-2026-12-16/docs/research/DIAG-S28-RU.md)). The real Z50 blocks:
  ISP `0x2006xxxx`, `0x2038/0x203c`, H.264 `0x2407xxxx`, the ch8 of the sensor `0x2c0a0800`.
* The M10V addresses from the Linux DTS (GIC 0x01400000, HDMAC 0x1E110000, USIO 0x1E700010,
  F_SDH30 AHB_CONFIG +0x100, CLKSEL write_en) are not verified against the Z50 map in our QEMU.
  They are candidates, not facts.
* The sensor "Tower / IMX321 remasking", the TG FPS_TA/FPS_TB 0x02BB/0x05F5, 8 SLVS-EC lanes,
  the PDAF formulas: there are no confirmations in the EG or the camera logs. Our verified data:
  the sensor window — register 0x0000 via ch8 (S48/S50), TG 0x2006123c, RAW 0x2006850c.
* Loading Fenestra .wlm modules from SD "for the Z50": Fenestra works only on the AArch64 Z9/ZR
  ([`research/NIKON-DEV-NOTES-RU.md`](../../../workspace-2026-12-16/docs/research/NIKON-DEV-NOTES-RU.md)). The two-stage loader from SD remains
  an idea from `z50-dev-ideas-backlog`; it does not exist on the Z50.
* "478 KB free in the EG" is not verified. It is only verified that bytes appended to the end
  are loaded (S20–S58).

## What can be taken as ideas (check each one first)

1. Emulator: check on a QEMU trace whether the Z50 firmware writes into the windows
   of the M10V drivers (CLKSEL with the write_en bit, F_SDH30 +0x100 = SIN|INCR16). If yes,
   add models that fail on a wrong write, without silent success.
2. Emulator: intercept CP15 DCCMVAC/DCIMVAC/DCCIMVAC together with the interval cache model
   v8 (T7 in [`emulator/AUDIT-V8-RU.md`](../../../workspace-2026-12-16/emulator/AUDIT-V8-RU.md)). The document formulates the same task.
3. Firmware: draw the overlays (grids, zebra) into the active OSD bank instead of calling
   the PNG decoder on every frame. This is a common technique; take the addresses only
   from the Z50.

The document does not affect S59/S60 or the path to the real open gate resolution:
it contains no data on the ISP geometry, on the scaler or on the Z50 coder registers.
