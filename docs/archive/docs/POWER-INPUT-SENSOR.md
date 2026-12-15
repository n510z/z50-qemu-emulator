# Why the stock Z50 selects the power transition 2 → 3

[Русская версия](POWER-INPUT-SENSOR.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator (no date stated in the text).

The physical camera log [`mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/s155-bootlog.txt`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/SAPP-RESUME-R13-2026-11-18/s155-bootlog.txt), records 49–53: in the APPCTL message `0x04000001` the first word is zero. Event 1 arrives from `0x1006bce5`, and the state machine moves to state 4.

In QEMU the same handler `0x1006bcbc` checks the first word of the message at `0x1006bcd2`. A zero word selects event 1, a non-zero word selects event 2. In the run of the stock EG C2.60 without the reconstructed NOR the word equals 1. The initial initialization had completed by that point, and the wait mask is zero.

| Stage before the transition | Result of the stock EG in QEMU |
|---|---|
| Calibration version check `0x1012060c` | Returns `0x400`. The read version bytes are `00 00`. |
| Handler `0x101e0172` | Receives the message `0x041f0181` with index 14. The table entry gives `0x40000000, 0, 0x10`. |
| Sensor setup `0x1010d54e` | The calls `1011f914`, `1011fb9e`, `10120152` and `1010a2aa` return 0. `1010d21c` returns `0x20`. |
| Second call `0x101e0172` | The same message with index 8. The table entry gives `0x01000000, 0, 0x10`. |
| Status set and read | In both cases `0x101df7e8` writes the bit `0x10` into `0xc18bfbf8`. In `0x101e3f1c` this bit is set. |

The data in `reports/power-input-sensor-setup-stock.json` includes the registers and the message inputs. [`emulator/power_input_probe.py`](../../../workspace-2026-12-16/emulator/power_input_probe.py) observes the table writes and execution via GDB in QEMU. Stopping at `power_decision` happens before the event is sent and before the state changes. The transition to state 3 after the send is confirmed by the separate trace `reports/probe-s159-power.json`.

To reproduce, from the repository root:

```powershell
python emulator/power_input_probe.py --seconds 360 --output reports/power-input-local.json
```

Comparison with `--paired-tg` enables the experimental generator of the two paired IRQ 87 causes. `--nor-partitions` loads the partitions verified by hashes. A successful calibration version check by itself does not confirm the operation of the other subsystems.

In `reports/power-input-paired-tg-stock.json` the wait at address `0x1010d2fa` (flag 8 of object `0xc296e85c`) returned 1. Procedure `0x1010d21c` returned 0, and the notification with index 8 disappeared. In the same boot without NOR the version error `0x400`, the notification with index 14 and the decision word 1 remained. Image input now uses the paired timer events. The physical duration of the phases and the pixel transfer are not established by this check.
