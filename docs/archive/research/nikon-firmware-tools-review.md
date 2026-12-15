# simeonpilgrim/nikon-firmware-tools — what is useful for the Z50 (02.11.2026)

[Русская версия](nikon-firmware-tools-review.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\NIKON-FIRMWARE-TOOLS-REVIEW-RU.md.

The repository https://github.com/simeonpilgrim/nikon-firmware-tools (NikonHacker, 2147 commits).
Read through the browser: the README, the full file list (GitHub API, 1311 paths),
`FirmwareNotes/FirmwareNotes.md`, `Nikon-Patch/LocalUI/D500.cs`, `D750.cs`, `D5300.cs`,
`PTP Tools/NikonDump/Program.cs` (the first 20 KB). There is no general license in the root (there is only
`GNU Patches/gnu-patches-license.txt` and `Java/Emulator/licenses`) — we do not copy the code, we take ideas.

## What is there

| Folder | What it is | For the Z50 |
|---|---|---|
| `Java/Emulator` | an FR80/TX19A emulator (D5100/D3100, EXPEED 2–3): peripherals (resolutionConverter, imageTransferCircuit, DMA, timers, SD, LCD), an ITRON inspector of tasks/semaphores/mailboxes | the CPU core is not ours (ARM appears only in the disassembler `disassembly/arm/Darm.java`); the ITRON inspector idea is applicable to our T-Kernel in QEMU |
| `firmware decode`, `Nikon-Patch/LocalUI` (`CRC.cs`, `Package.cs`, `xor`) | unpacking/packing of old DSLR containers (XOR, CRC, MD5) | the Z50 container is already solved on our side (`nikon-fw-key-tool`, `build_z50.apply_patch` with CRC) |
| `Nikon-Patch/LocalUI/D*.cs`, `Nikon-Patch-JS/src/nikon_patch/patches.c` | the online patcher: byte replacements at an offset with a check of the old value | for the ARM models (D500, D750, D5) there are no patches at all; the D5300 (ARM, EXPEED 4): only the 1080p bitrate (tables of bit/s and bit/s÷1000, 24/42 → 64 Mbit/s) and the LV timeout of 15 min (900000 ms → 97 000 000). The same "literal in a table" technique as ours for the bitrate; no open gate/geometry |
| `FirmwareNotes/FirmwareNotes.md` | load bases and scatter copy tables (D750/D5300/D5500/D3300: the B-firmware at 0x90020000, the kernel → 0x10000000; the D780 eg1510 base 0x12020000) | confirms the general scheme (the EG + scatter copies in RAM); for the Z50 we have our own map (base 0x10020000, scatter 0x11d0d614 → 0xc1800000) |
| `PTP Tools/NikonDump` | the service protocol of old cameras: 0xFC01/0xFC02 service enter/exit, **0xFE34 memory read (address, length)**, 0xFD31 write relative to the base `OC_Fx31_base`, 0xFE31 read of "set" blocks; TX19 sub-commands 0x4152/0x4154 RAM read/write, 0x4155/0x4157/0x4771 EEPROM read/write/save; editing the black-level tables, ISO, video tables directly in RAM | these codes do not exist in the Z50 C2.60 (a search in the tables 0x113xxxxx/0x11dfxxxx is empty); they were replaced by the 94FD/94FE/94FF channel (NikonUnlock), which the S70R uses. The methodology "read/edit a table in RAM over USB and immediately see the result" — exactly what the S70 recording will give |
| `FR IDA Plugin`, `Tx19a IDA Plugin`, `GNU Patches` (fr80 binutils/gcc), `dfr`, `softune` | tools for FR/TX19 | not applicable (the Z50 = ARMv7 Thumb, we have Ghidra/Capstone/gcc) |
| `wiki/cameras`, `IDA_files` | notes/tables on old models | not checked in detail |

## What we take

1. **A confirmation of the "live edits in RAM over USB" approach.** NikonHacker on the D7000 changed the black-level/ISO/video tables via 0xFD31 without reflashing. For open gate this is an argument for S70
   (writing words only into the video, only the capture/resizer/IMP registers and RAM): tune T1/T2,
   the resizer buffer and the IMP1 tiles on the live camera, not with a firmware for every attempt.
2. **The ITRON inspector -> T-Kernel in our QEMU:** a list of tasks/semaphores/flags from the kernel tables
   (we already have the svc wrapper addresses and tk_* — [`research/TKERNEL-S27-RU.md`](../../../workspace-2026-12-16/docs/research/TKERNEL-S27-RU.md)).
3. The patch template "offset + expected bytes + new bytes" we already have (`build_z50.Edit`).

## What is not there

Nothing about the EXPEED 5/6 video path, the resizer, the IMP, open gate, the Z series, the T-Kernel ARM ABI.
