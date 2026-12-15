# What is useful from seven repositories for the Z50 C2.60

[Русская версия](REPOSITORY-NOTES.ru.md)

> Archival document. Original: emulator working directory, 2026-11-01.

Checked on 2026-11-01. The repositories' original instructions were studied as material,
not as permission to install programs, connect to the camera or change firmware.
Versions and file lists: `reports/repository-inventory.json`; the 31 read files,
their URLs and SHA-256: `reports/repository-sources.json`. The copies are in
`upstream/review-20261101/` (not part of the build). Third-party programs were not run.

## WonderLantern Z30: direct application

Version `0634d591de6f482baa0f97574eed654729ea2645`.
The [encoder study](https://github.com/WonderLantern/wonder-lantern-z30/blob/0634d591de6f482baa0f97574eed654729ea2645/docs/hevc-feasibility.md)
and the [executable stand](https://github.com/WonderLantern/wonder-lantern-z30/blob/0634d591de6f482baa0f97574eed654729ea2645/tools/inspect_hevc_encoder.py)
separate the parameter constructor, the MMIO serialization and hardware encoding.
This made it possible to find the corresponding functions in the Z50 itself instead of porting Z30 addresses.

| Purpose | Z30 C1.20 | Z50 C2.60, verified by the instructions |
|---|---|---|
| Constructor of the 0x1a0-byte object | 0x102dfbfe | 0x102aa8b2 |
| Parameter serializer | 0x102dff5c | 0x102aac10 |
| MMIO write | 0x102e93c4 | 0x102bed04 |
| AVC level limit table | 0x102e9de8 | 0x102bf728 |

Applied: `encoder_geometry_lab.py`, `test_encoder_geometry_lab.py`; results in
`reports/encoder-geometry-s54.json`. S58-r1 added a snapshot of the object at the pointer
`*(0xc180a7e8)`: this is exactly where the calling function passes the constructor output.
A match of the registers does not prove hardware support for the new size or HEVC.

### Modules from SD

The [documented ABI](https://github.com/WonderLantern/wonder-lantern-z30/blob/0634d591de6f482baa0f97574eed654729ea2645/docs/modules.md),
the [API header](https://github.com/WonderLantern/wonder-lantern-z30/blob/0634d591de6f482baa0f97574eed654729ea2645/examples/modules/z30_module_api.h),
the [validator](https://github.com/WonderLantern/wonder-lantern-z30/blob/0634d591de6f482baa0f97574eed654729ea2645/src/z30_extensions/features/module_validator.py)
are useful for a future Z50 module-host: separate Load/Run, a stable API, checking
model/version/hash, input bounds and CRC, publishing callbacks only after a successful init.
Failure cleanup matters too: code must not be freed while references to it remain.
A successfully loaded module is held until shutdown; there is no safe hot removal
in this prototype. The author reports testing on a Z30; this is not a test on a Z50.

Design for the Z50: first establish the addresses of the file APIs, the allocator and
the inter-core cache-sync, then test the loader with a short read, a close error,
a corrupted header and a missing reply from the second core. Only after that
add a menu. Do not present a Z30 `.ZMOD` as a compatible Z50 module.
In the current work the module loader is not installed. The main part of the project is MIT;
four sound files have separate terms in THIRD_PARTY_NOTICES — check the licenses
per transferred file.

## ha1vk / wonder-lantern-z50-firmware

Version `ad9681cb6fc86842d2b0d2733fd65fd1bbe4a640`.
The [README](https://github.com/ha1vk/wonder-lantern-z50-firmware/blob/ad9681cb6fc86842d2b0d2733fd65fd1bbe4a640/README_EN.md)
names exactly the first Z50 C2.60 and a matching stock EG SHA-256. The tree has four
files: two READMEs, a binary firmware and a Python WAV preprocessor. There are no
ARM/C patch sources or an encoder implementation here. Useful: the confirmed platform,
the separation of photo/video conditions, settings preservation and the behaviour with a corrupted CFG.
Our project's already existing S20 file API is based on the study of that
binary; no new addresses were added from a single README. Replacing our S54 with this
audio patch does not solve the open gate and would lose our changes.

## camera-monitor-nikon-z50-ii

Version `34d03e1d7a3bb7c6afdc7fe7056fd32ceb717d52`.
[UsbCameraManager.kt](https://github.com/mrprince123/camera-monitor-nikon-z50-ii/blob/34d03e1d7a3bb7c6afdc7fe7056fd32ceb717d52/app/src/main/java/com/example/cameramonitor/UsbCameraManager.kt)
implements an Android UVC client. Useful technique: distinguish USB detection, preview
start, actual frame arrival and display; sessionId cuts off stale
callbacks; frame count/time/size are diagnosed. Our emulator's indication should be
built the same way: "configured" does not mean "frames are arriving".
The zebra/histogram/peaking overlays analyse the already received image. This is not
a sensor driver and not a description of the first Z50's EXPEED. Applying
Z50 II addresses, UVC modes or USB capabilities here without separate verification is not allowed. The code was not copied.

## EE513Project1

Version `3dd741b206748f85b6f260d85a4c8c7ac04cb705`.
The [algorithm checks](https://github.com/MarcoMartinezC/EE513Project1/blob/3dd741b206748f85b6f260d85a4c8c7ac04cb705/automated_verification_suite.py)
contain slanted-edge MTF, verification against a synthetic Gaussian edge, PTC and CCM.
This is a useful sample of independent verification of a pixel model: correct buffer
sizes by themselves do not confirm detail preservation. For the open gate one should
compare the slanted edge/chart and the field of view at the same lens and position.
The noise, gain and MTF numbers from someone else's camera cannot be made the "truth" of our emulator.
The source photo series are absent from the published tree; the README also names
the notebook/test by different names than the real `project1.ipynb` and
`automated_verification_suite.py`. The camera study gives no MMIO map.

## kungco / z30-studio

Version `4a5c38ecb3f024d089b7bfdccca63bf021626d3c`.
[server.py](https://github.com/kungco/z30-studio/blob/4a5c38ecb3f024d089b7bfdccca63bf021626d3c/server.py)
uses rawpy/LibRaw: crop/rotation are remembered until postprocess, the linear 16-bit
image is separated from the half-size preview, automatic brightening is disabled. Useful for a future measurement input NEF → test Bayer image,
so that a change of crop/orientation/tone curve is not mistaken for an ISP error. This is
desktop development, not a model of the Nikon ISP. The emulator's current RAW12 path was not
replaced with a LibRaw result and was not called hardware-accurate.

## sir0909 / ZCloudAI

Version `85393624539d03de6e8d1ada7e5a1c34c4af1031`.
The [architecture](https://github.com/sir0909/ZCloudAI/blob/85393624539d03de6e8d1ada7e5a1c34c4af1031/ARCHITECTURE.md),
the [PTP driver](https://github.com/sir0909/ZCloudAI/blob/85393624539d03de6e8d1ada7e5a1c34c4af1031/source/app/src/main/java/com/zcloud/ai/ptp/NikonPtpDriver.kt)
and the [PTP/IP transport](https://github.com/sir0909/ZCloudAI/blob/85393624539d03de6e8d1ada7e5a1c34c4af1031/source/app/src/main/java/com/zcloud/ai/ptpip/PtpIpTransport.kt)
are useful for future external control: one serial session, transaction
IDs, accumulation of partial reads/writes, a separate event channel, capability checks
and readback after changing a property. This is a Nikon control layer, not an emulation
of the sensor/codec. The private Z30 operations require confirmation on the Z50. Camera control,
Picture Control writing and USB/Wi-Fi connection were not performed in this work.
Before borrowing, take into account the MIT/GPL mix and THIRD_PARTY_NOTICES.

## CowBug / nikon-z30-guide

Version `cc6e1b71504525b534df281bec6b291b79b6259b`.
The [README](https://github.com/CowBug/nikon-z30-guide/blob/cc6e1b71504525b534df281bec6b291b79b6259b/README.md)
describes a tips website with automatic generation/publication of material.
There are no firmware, T-Kernel, encoder or peripheral sources. It can be used
as an example of organising user help, but not as a confirmation of
hardware capabilities. The automatic publications and generators were not run.
