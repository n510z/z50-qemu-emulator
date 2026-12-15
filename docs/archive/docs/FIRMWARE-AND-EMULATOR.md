# Firmware and the video path of the Nikon Z50 C2.60

[Русская версия](FIRMWARE-AND-EMULATOR.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator (no date stated in the text).

The document describes the verified part of the project and the limits of the model. The confirmation of an individual function does not mean that the whole camera is emulated. The full source investigations and the historical verdicts are in `upstream/tz10-import`; the current results of local runs are in `reports/v10-*.json`.

## Passage of a frame

1. The ARM firmware and the T-Kernel services select the mode, prepare memory and send messages to the tasks. Our integration probes use the preserved context and call the internal functions explicitly. An autonomous StartLV is not yet confirmed.
2. SPI transfers addressed packets to the sensor. The model stores register data, assembles FIFO fragments and returns previously written data. The known read contract is established from `0x1018bb82`; CS control — GPIO `0x04282004`, bit 11 with mask 27.
3. TG sets the geometry, the RAW receiver and DMA place the frame into the ring of buffers. The model generates a changing synthetic Bayer, accounts for the window boundaries and checks memory availability.
4. The resizer reads RAW from memory, applies T1/T2 and writes packed RAW12. The horizontal writer `0x10115578`, the output stride `0x20069a08`, the slots `0x20069a50..6c`. The native helpers `0x101244aa` and `0x1012464a` determine the descriptor and the buffer size.
5. IMP0/IMP1 (`0x20380000`/`0x203c0000`) receive the sizes and the tiles. The native writers of size `0x10111050`, tiles `0x10111126`, dual `0x1011102e` and config apply `0x100e281a` were executed. Full pixel processing, the IMPMIPU queues and the job start `0x100e215c`/`0x100e1718` are not yet reproduced.
6. The coder receives the finished raster. Checking the size getter `0x101e6118` and the configuration fields does not create H.264. Then the stock firmware needs the container, the file system, the SD and a correct MOV finalization. End-to-end recording in the emulator is still absent.

## Registers and dependencies

| Node | Verifiable contract | What remains unknown |
|---|---|---|
| Sensor | Address, packet length, window, reading of the preserved bytes | Full reset state, read-only ID/status, all modes, physical timings |
| RAW-DMA | Slots, stride, real writes to RAM, IRQ/W1C | Full bus arbitration, physical line time |
| Resizer | Bayer parity, coefficients, boundaries, line counter | The semantics of all width/b pairs and all hardware failures |
| IMP | Size +0x48, tiles +0xbc..cc, overlap +0xc0, stride +0x30c | Image processing and the cause of the S76 failure |
| H.264 | Parsing of the sizes and an arithmetic check of the fields | Microcode, actual limits, bitstream, timings |
| USB | S70R is read on the physical camera via WPD | The USB endpoint and a full PTP session inside QEMU |

An unknown width/b pair receives a separate outcome `width_b_pair_unknown`. It is not attributed the invented eight lines or a hardware IRQ. The measured failure 3446/b492 and the S76 observation 3446/b738 are different stages of the pipeline.

The tiles are checked by the formula `W = first + mid×(n−2) + last − 2×overlap×(n−1)`. For 4000: 6 tiles 736/736/720; for 3446: 4 tiles 928/928/902; overlap 40. A correct sum does not prove that the IMP accepts the configuration.

The experimental `Z50_IMP_COMPLETION_BRIDGE=1` is enabled separately; even with `Z50_ALL_MODELS=1` it is not activated. Its counters are needed only for contract experiments; no conclusions about MOV may be drawn from them.

## Data and tools

`reports/z50.svd` contains the described registers without invented reset values or CPU type. `reports/z50-reg-writers.json` distinguishes the executed writers from the static candidates. The command `run-python.ps1 -PythonArguments @('tools/eg_query.py','reg','0x20380048')` prints the card; a peripheral match does not yet prove the writer of a particular register.

[`emulator/models`](../../../workspace-2026-12-16/emulator/models/) contains the canonical models. `prepare_z50.py` generates the QEMU overlay. First the generator tests finish, then `build-windows.sh` builds the EXE. `z50-build.json` links the hashes of the sources and the binary; a change of the sources during the build forbids issuing a successful attestation.

The USB snapshot contains addresses, lengths, SHA-256 and the transaction log. It is a sequential read, not an atomic slice of the camera. The mode table: 24 records of 0x50 at +0x8d0 from the first pointer `0xc18faf48`; three calibration blocks of 0x5860 are selected from the second pointer at +0xbece0/+0xc4540/+0xc9da0. Their presence does not prove the correctness of the application to all modes.

S70R leaves the stock table of 161 subcommands and replaces three operation handler pointers. User commands are limited to video mode (`setting 0x158e == 1`); the length and the ranges are verified. The main CLI performs reading. RAM is read via FEE2 by default; FEE0 is enabled explicitly, since a hang of the bulk path was noted on S76.

## Photo and recovery

The static comparison, the movie gate and the absence of a diagnostic logger start at boot reduce the area of impact. They do not prove physical photography, the intactness of all shared services, or a guaranteed rollback after any error. The original image, the exact hashes and the reproducible builders are preserved. In the current session the camera was not re-flashed; the experimental S71–S77 were not installed.
