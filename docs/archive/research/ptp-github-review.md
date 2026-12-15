# A GitHub review of "Ptp nikon" for the Z50 USB debugger (2026-11-02)

[Русская версия](ptp-github-review.ru.md)

> Archival document. Original: Z:\proshivka\emulator\docs\research\PTP-GITHUB-REVIEW-RU.md.

All 25 repositories of the `Ptp nikon` search were reviewed (3 pages). All the projects work from
the PC or phone side (they control the camera), none changes the firmware. So they do not reveal
the internal PTP dispatcher in EG, but they give three things: a way to send any command from
Windows, a map of the occupied Nikon codes, and details verified on the Z30.

## Useful ones

| Repository | What we take |
|---|---|
| Ekrynox/Nikon-Ekrynox-SDK (C++/C#, MIT) | Sending any PTP command via **WPD** in Windows without a custom driver, all three phases: no data (`WPD_COMMAND_MTP_EXT_EXECUTE_COMMAND_WITHOUT_DATA_PHASE`), reading from the camera (`..._WITH_DATA_TO_READ` → `READ_DATA` → `END_DATA_TRANSFER`), writing to the camera (`..._WITH_DATA_TO_WRITE` → `WRITE_DATA` → `END_DATA_TRANSFER`). The response: `WPD_PROPERTY_MTP_EXT_RESPONSE_CODE` and `..._RESPONSE_PARAMS`. A complete table of Nikon codes (`NEK/nikon_enum.hpp`) |
| laoziocean-code/z-cloud-ai (Kotlin, MIT) | Verified on the **Z30** (EXPEED 6, VID 0x04B0, PID 0x0452): LV over PTP `0x9201/0x9203/0x9202`, `GetEvent 0x90C7`, writing to the camera `0x90CD`. Camera: "Settings → USB" = **MTP/PTP**. Unknown codes (`0x90C5/0x90C6`) → `0x2005`. The internal structure in the firmware (84 bytes) is not equal to the wire format (614 bytes) |
| dognotdog/ptpwebcam (Swift) | Live view of a Nikon over PTP on macOS — a fallback sample of the `0x9203` frame format |
| laheller/ptplibrary (Java) | PTP/USB and PTP/IP for Canon and Nikon — another table of codes |

The rest (photo import over Wi-Fi, control of the D300/D70/D850, KeyMission 360 on Ambarella,
cloud SDKs) are not needed for debugging the Z50 firmware.

## The Nikon codes and what follows from them

Occupied: `0x90C0–0x90CF`, `0x9200–0x920F`, `0x9400–0x9473`, `0x9801–0x9805`; in the Z50 also
`0x9520–0x9533` (the Z50 list `0x11df7140`). **Free `0x9FF0–0x9FFF`** — the debugger codes.

The Z50 already supports (by its list `0x11df7140`): `ChangeCameraMode 0x90C2`,
`GetEvent 0x90C7`, `StartLiveView 0x9201`, `EndLiveView 0x9202`, `GetLiveViewImage 0x9203`,
`StartMovieRecord 0x920A`, `EndMovieRecord 0x920B`, `GetLiveViewImageEx 0x9428`. Events:
`MovieRecordInterrupted 0xC105`, `MovieRecordComplete 0xC108`, `MovieRecordStarted 0xC10A`,
`LiveViewStateChanged 0xC10C`. Response codes: `0x2001` OK, `0x2005` operation not supported,
`0x2019` busy, `0xA00B` not in LV.

So, even **before** the debug firmware, the PC can by itself: switch the camera to video, start
a 4K recording, fetch a live view frame (pink or not), receive the "recording interrupted"
event, stop the recording. This is the first step: to verify the PC ↔ Z50 channel on a working
S57, with no risk to the camera.

## What this does not give

Not a single project reads or writes the camera memory: Nikon has no such commands in stock.
For the debugger the following is still needed in EG: a PTP dispatcher (the hook point), an API
for sending the response and data, and a video-mode check (`state[0]==1`) before the recording
and the call.
