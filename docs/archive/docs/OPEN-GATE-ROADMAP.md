# Open gate and the conditions for verifying a result

[Русская версия](OPEN-GATE-ROADMAP.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator (no date stated in the text).

The working line S57/S70R and the experimental line of reduced width S71–S77 must be evaluated separately. In the transferred materials there are successful recordings with changed `pasp` aspect ratios for S70R; the local USB check of S70R is not a re-verification of those clips. S71–S77 are not declared a working new video mode: for 3446/b738 a failure after the first column of IMP tiles and a stop/finalization problem of the MOV were registered.

## What is established

At 3446/b492 the resizer stopped at eight lines. After the switch to b738 in S73–S76 the counter reached 2268, but the next IMP block did not finish the processing. This is a progress along the pipeline, not a confirmation of a working open gate. Forcing the done IRQ in the emulator would hide exactly the investigated fault; by default it is disabled.

For 3446 the native tile split produces four tiles 928/928/902 with an overlap of 40. The buffer has stride 5184. Consistent sizes and parameters of both IMPs, of the intermediate planes, of the job queues and of the coder are required. The cause of the error is not derived from a correct sum of the widths alone.

## Geometry and budget

3:2 at a square pixel and a height of 2160 corresponds to a width of 3240. The experimental 3328×2160 are not equal to 3:2 by themselves; the active window, crop and/or pixel aspect ratio must be justified. Swapping `pasp` without verifying the field of view does not prove additional sensor area.

At 23.976 frames/s the packed RAW12 of 5600×3174 gives about 639.24 MB/s of useful pixels; the model window of 5600×3728 — 750.81 MB/s. This is the calculation `W×H×12/8×24000/1001`, not a measurement of the camera performance. For 3446×2268 the dense packing requires 281.08 MB/s; the actual stride 5184 increases the volume. Each RAM read and write creates additional traffic. The interface frequency, blanking, repeated passes and arbitration are not included here.

3328×2160 occupies 28,080 macroblocks of 16×16, 3840×2160 — 32,400. The smaller number of macroblocks is useful for an estimate but does not guarantee support of the non-standard geometry by a particular coder. Its maximum height and width, the allowed strides and the profile must be verified separately.

## The next verifiable stages

1. Preserve the control data of the working S70R for each state: preview, recording, stop. Distinguish the real properties of the camera from a manually set catalogue signature. Do not transfer a stopped snapshot onto a working job queue.
2. Done by the v11 addendum: ROM established the original S77; the S70R protocol label did not distinguish the builds. S77 filled the log with the preview. The user installed S78: two IRQs of group 1 with the status `0x2000` were preserved, IMP0/IMP1 at 2268×928/902, and a release snapshot. Recording hung. The next step is to establish the meaning of hardware bit 13 and the source of its occurrence; a successful MOV has not been obtained yet. See [V11-CAMERA-AND-S78.md](V11-CAMERA-AND-S78.md).
3. Restore the error predicate from the status and the branch of the handler `0x100e17e4`. Until the data is obtained, the model reports the observed failure configuration but does not invent an IRQ status.
4. Execute the natural setup/run of the IMPMIPU queues and verify the pixel conversion. A test of the individual writers already exists; it does not replace the work of the service.
5. Verify the coder on a known standard mode and then on the target raster: SPS, sizes, crop, pixel aspect ratio, PTS, the number of decodable frames, the duration match, the absence of repeats/skips.
6. Finish the recording with the stock stop and verify the MOV with an independent decoder. Compare the field of view with a control photograph, the geometry of a test grid and the motion. Separately verify the stock photo mode, playback and a re-launch after power-off.

Until these stages are done, the correct summary is a partially implemented emulator and a research branch of open gate. A guaranteed rollback after an arbitrary firmware failure is not established.

## USB reading and log parsing

The commands from the project root:

```powershell
.\run-usb-debug.ps1 -Task identify
.\run-usb-debug.ps1 -Task capture -Profile full -Label 'manual-video-state'
.\run-usb-debug.ps1 -Task capture -Profile calibration -Timeout 180
```

For an already installed and confirmed S77 with a prepared log:

```powershell
.\run-usb-debug.ps1 -Task capture -Profile irq -Label 's77-after-event'
.\run-python.ps1 -PythonArguments @('tools/read_s77_irq.py','reports/usb-captures/NEEDED-DIRECTORY','--output','reports/s77-irq-decoded.json')
```

These commands do not start video recording and do not activate an override. The decoder verifies hashes, lengths and magic. S77 reserves a record by incrementing the counter before filling the fields: the last record may be partial even when the counters before/after are equal. Therefore the file preserves the raw values and explicitly marks the non-atomicity; it does not automatically declare the cause of the hardware error.
