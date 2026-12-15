# Z50 measurements and the diagnostic S78, 2026-11-03

[Русская версия](V11-CAMERA-AND-S78.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator, 2026-11-03.

## Identification and correction of the earlier conclusion

40 windows of ROM gave a unique match with S77 among S70R and S71–S77
(`reports/v11-camera-firmware-identity.json`). The full installed image
was not hashed. Earlier the name S70R was mistakenly taken as the build identity:
it is a common protocol label inherited by the descendants. The old reports are preserved;
their `build=S70R` must not be read as proof of an installed S70R.
The new client verifies ROM before any state-changing commands.

## Physical results

| Experiment | Result |
|---|---|
| 1080p60, `082203-v11-current-1080p60` | MOV DSC_0017, 366 frames 1920×1080, 60000/1001 fps, H.264; PCM 48 kHz. Full decoding without errors, increasing PTS. Settings restored. |
| S77, 4K24 without substitution, `082332-v11-4k24` | TG/RAW 5600×3728; resizer 8 lines; hang, Stop A004, return of properties 200F. The user recovered by power cycling. |
| S77, 4K24 b=738, `083558-v11-s77-b738` | The substitution worked once, the resizer reached 2268 lines, b=738 read back. The user confirmed a frozen frame and an active recording indicator; battery extraction was required. |

In the last experiment Stop returned 2001, but the properties were not restored, D0A4=1024.
`outcome=captured` in the raw report means the completion of the snapshot collection,
not a successful MOV; `recording_verified=false`, `settings_restored=false`.
The observation of the user is recorded separately in `v11-s77-b738-analysis.json`.

Snapshot of the task release: caller LR `0x100e17ef`, dual=1,
both IMPs configured 3446×2268; IMP0 progress `0x08dc03a0`
(2268 lines, 928), IMP1 `0x08dc0386` (2268 lines, 902).
This matches the previously observed stop after the first column of tiles.
The cause of the IRQ is not established: the S77 log contains only 40 events of group 0,
with a repeating preview progress of 794×712. It must not be presented as
the first IRQ of a recording error. The late MMIO snapshots already show a zeroed progress.

## Relation to the emulator

[`emulator/sensor_capture_contracts.py`](../../../workspace-2026-12-16/emulator/sensor_capture_contracts.py) verified 14 states of the three experiments:
request ID → native selector → mode candidate in the 24-record table →
TG/RAW → address and length of the selected calibration block. Report:
`reports/v11-sensor-contracts.json`. Request 6 corresponds to FHD, request 5 to
4K in these measurements. The calibration is selected by a real firmware function;
the call of the hardware consumer is intercepted and explicitly marked as a fixture.
A match of several rows of the table does not determine which row was selected.

A post-failure RAM is not loaded into the emulator wholesale. Only
the verified selector inputs and an explicit test readiness are transferred; the hardware application
of the calibration and an autonomous start are not declared working. Every USB block
has a read interval: sequential snapshots are not atomic.

The observations of the 8/2268 lines agree with the local v10 resizer checks.
This agreement by itself does not confirm the whole IMP model, colour, coder and MOV.
The QEMU EXE was not changed in this addendum; measurements were added, the native verification
of the inputs, the protection of the client against a wrong build and the new diagnostic firmware.

## S78

S78 limits the log to group 1 and the active dual IMP task, preserving
its capacity for recording. The native tests execute the real new wrappers,
check the preview skipping, the disabled/full log and the original arguments.
The inherited FEE3, the filter substitution and the release snapshot were also verified.
35 tests passed (`v11-tests-final.log`). The QEMU boot/static check passed
(`v11-s78-photo-safety.json`); real photography is not verified by this.
20 native helpers — `unknown_after_start_gate`, not video recording.

The build and installation are described in `output/open-gate-s78/INSTALL-RU.md` (document not included).
The user installed S78 on their own; the ROM read confirmed a unique
match (`v11-s78-installed-identity.json`). During the first attempt the camera
was in photo mode — the D1A6 protection stopped the memory read; after a manual switch
to video the verification continued.

## The hardware experiment of S78

Session `20261103-133952-v11-s78-b738`: one 4K24 recording with b=738.
Before Stop both IRQs and the release snapshot were preserved:

| Handler | Group | Status | IMP0 progress | IMP1 progress |
|---|---|---|---|---|
| IMP0 0x100e167e | 1 | 0x2000 | 2268×928 | 2268×902 |
| IMP1 dual 0x100e159e | 1 | 0x2000 | 2268×928 | 2268×902 |

The log counter 2 before/after the read, the capacity not exhausted. The last record
preserves the warning about a possible partial publication. The global order
of the IRQs between the cores and the very first hardware cause are not proven by this.
Release LR `0x100e17ef`, dual=1, the sizes of both IMPs 3446×2268.
The instantaneous line counter of the resizer at one of the reads is 759: this is not
a sign of a stop at 759, whereas the IRQ snapshot shows 2268 lines of both IMPs.

The substitution is disabled until Stop. Stop confirmed 2001, but the subsequent read of the events
did not finish, the collector was stopped by its own 90-second timeout. The user
confirmed the same hang: an active recording indicator and a motionless frame.
The return of the settings is not confirmed, no working MOV was obtained.

[`emulator/irq_callback_lab.py`](../../../workspace-2026-12-16/emulator/irq_callback_lab.py) executes the real handlers with these
group/status. IMP0 calls `0x10110144(0xc1d8811c, 0x100)`; IMP1 dual
at the same inputs does not raise the error event itself. This refines the earlier
generalized formulation about the two handlers. Fixture: the accumulators
and the masks of the additional forwarding service are zeroed, the service boundaries are intercepted;
a whole RAM dump is not loaded. The meaning of the hardware `0x2000` remains unknown.

Reports: `v11-s78-b738-irq.json`, `v11-s78-b738-analysis.json`,
`v11-s78-native-irq.json`. The four states of S78 additionally passed the
selector/calibration check (`v11-s78-sensor-contracts.json`). The next stage is
to trace the group 1 register and bit 13, to compare the working geometry with the failed one,
then to test a concrete hypothesis. There is no ground to force done or to ignore
0x2000. The S78 diagnostics are confirmed; the open gate remains non-working.

## Continuation: from the hardware status to the callback

After the restart of the camera by the user only the local analysis was continued.
The native ISRs `0x1011078c` (IMP0) and `0x10110750` (IMP1) read respectively
`0x20380024` / `0x203c0024` via the stock reader `0x10113856`, write
the read word back, then pass the status to the registered callback.
`group` is computed in software: at an intersection of the status with `0x27ef2080` it is 1,
otherwise 0; the byte `0xc1801ce0 + unit == 1` overrides group to 2.
Thus group=1 is a classification of the driver, not a hardware IRQ number.

Both real ISRs were executed in Unicorn with status=0x2000: the read/write address
and the passing of `(1, 0x2000)` were confirmed. status=8 → group=0
and the priority of the service flag → group=2 were also verified. Seven ISR/callback tests passed:
`reports/v11-native-isr-tests.log`; the result `reports/v11-s78-native-isr.json`.
The register in the test is an explicit MMIO fixture: the physical consequences of writing the same
word back (including the assumed write-to-clear) are not proven by this.
No new firmware was created after this measurement. The cause of the appearance
of bit 13 in +0x24 should be investigated, rather than changing the already confirmed error classification.
