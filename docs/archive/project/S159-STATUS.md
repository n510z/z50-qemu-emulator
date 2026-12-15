# S159: orientation sensor and MCU exchange at boot

[Русская версия](S159-STATUS.ru.md)

> Archival document. Original: emulator project root (S159 status).

The emulator does not yet run the full menu. The previous standalone run
`reports/boot-health-s159-lens-stock.json` reached `pending_mask=0`,
`initialization_ready=1`, `setup_state=2`, but LCD/OSD stayed off.
That is completion of the initial initialization, not proof of a working camera.

## Orientation sensor

An experimental model was added in [`emulator/models/nikon-z50-orientation.h`](../../../workspace-2026-12-16/emulator/models/nikon-z50-orientation.h):
I2C address 0x1d, registers compatible with the MMA8452Q, virtual stationary pose
X=+1g. The model handles ACTIVE, the sampling rate, data readiness/overwrite,
the range and the axis read order. The controller delivers data through the RX FIFO.
The real chip type and the axis orientation have not yet been confirmed on the camera.
Motion, sensor external interrupts and the full set of its modes are not implemented.
Register basis: https://www.nxp.com/docs/en/data-sheet/MMA8452Q.pdf.

`camera_status_env()` enables the model. For comparison, `boot_health.py`
has `--no-orientation-model`. Without a reply on channel 13 the initial initialization
stops with mask 2: `reports/boot-health-s159-stock.json`.

## MCU channel 13

The firmware sends the 16-byte command 2 through the encoder at 0x10245192.
The 0x82 reply contains the request number in byte 4 and the result in byte 5.
The decoder at 0x102452da turns it into seven bytes of a service message.
The saved camera data is in
`hardware-evidence/camera/s159-lens-replies.json` (RAM read via FEE2).
It is a snapshot of the decoded result, not a recording of the full bus exchange.

The `Z50_EXMCU_LENS_ACK=1` / `boot_health.py --lens-ack` mode remains an explicit
experimental parameter. It confirms only the observed shapes of commands 1/2: length 16, byte 9 equal to 1, byte 12 equal to 0 (for command 2 also 1), the remaining
parameters zero, request number arbitrary. The 0x81 and 0x82 replies are compared
with the camera snapshot through the stock decoders. Other operations are logged
as `Z50_EXMCU_LENS_UNMODELED` and receive no invented successful reply.
Setting the variable to `0` disables the model. This is not a model of lens motion,
autofocus or LensInfo retrieval.

[`emulator/test_boot_lens.py`](../../../workspace-2026-12-16/emulator/test_boot_lens.py) checks the real generated C code:
the checksum, the route, the request number, queue filling, rejection of
unknown commands and wrong parameters. The second test executes the stock
ARM dispatcher in Unicorn and compares the result with an independent camera snapshot.

## Remaining work

* Trace the transition after readiness into the operating power state and the start of the OSD.
  In the earlier run the power state went 1 → 2 → 3 → 1 without a screen.
* Check NVRAM restoration and the connection-service events. The available
  `nor-s159` is a reconstruction of partitions from RAM, not a full physical NOR dump;
  having it does not yet prove that all settings load correctly.
* Separately check menu rendering, input, Live View frames, the recording path
  and saving usable video. Success of the initial initialization does not cover them.

A build in this environment compiles the modified board object and relinks the
existing QEMU build; it is not a clean rebuild of all sources.
The board changes live in the generator [`emulator/prepare_z50.py`](../../../workspace-2026-12-16/emulator/prepare_z50.py).

## Checks of the refined model

* `reports/tests-s159-boot-regression.log`: 13 selected tests passed.
* `reports/tests-s159-lens-final.log`: after adding the bounded command 1
  both transport/stock-decoder checks passed again.
* `reports/build-s159-bounded-lens.json`: SHA-256 of the executable,
  the board sources, the sensor and the selected firmware.
* `reports/boot-health-s159-bounded-lens-stock-r2.json`: the control variant
  with command 2 only stayed at mask 2; the log revealed a wait for command 1.
* `reports/boot-health-s159-bounded-lens-stock-final.json`: standalone run
  of the final variant with both bounded command shapes, 90 seconds.
  Wait mask 0, readiness 1, setup 2; the outcome is `boot_incomplete`:
  power returned to state 1, OSD not configured. There is no execution error.

The first run without the MinGW DLL directory in PATH ended in `emulation_error`
before any guest observations; a separate report `boot-health-s159-bounded-lens-stock.json`
was saved. Subsequent runs were made with PATH configured.
