# docs/archive/ — archival documentation of the Z50 emulator project

[Русская версия](README.ru.md)

The archive holds the historical primary sources of the Nikon Z50 firmware and
emulator research. The documents in [`project/`](project/), [`emulator/`](emulator/) and [`docs/`](docs/) are
bilingual: the Russian version is the text of the primary source, the English
version is its full translation. The raw work logs in [`raw/`](raw/) are the other way
round: verbatim English sources with full Russian translations. Paths inside the archival documents refer
to the workspace and may be incomplete outside it. The current conclusions,
consolidated in one place, are in the [project history](../history.md);
the safety rules are in [SAFETY.md](../../SAFETY.md). Up: [docs/](..) and the
[repository README](../../README.md).

## project/ — archive of the emulator kit root

- [README.md](project/README.md) — short kit README: folder map, S107/S108 firmware, rules (2026-11-05).
- [README-AI.md](project/README-AI.md) — kit README for AI and the developer: folder table, answer rules (no date stated).
- [TZ-EMULATOR.md](project/TZ-EMULATOR.md) — emulator tech spec v9: the goal, what exists, tasks T1–T9, "blind" camera cross-checks, acceptance rules (2026-11-01).
- [S158-STATUS.md](project/S158-STATUS.md) — standalone boot: the channel-4 MCU battery frame, the boot_health stand (2026-11-18).
- [S159-STATUS.md](project/S159-STATUS.md) — the orientation sensor model and the MCU channel 13 exchange (no date stated).
- [S167-STATUS.md](project/S167-STATUS.md) — power reaches state 4, the recording inhibit mask 0xD0A4/0x4000 matched the camera (2026-11-23).

## emulator/ — archive of the emulator working directory

- [README.md](emulator/README.md) — the large emulator working log: running, flags, contracts S87–S90-r1 (current as of 2026-11-04).
- [AUDIT-V8.md](emulator/AUDIT-V8.md) — audit of the v8 tool kit (2026-11-01).
- [OPEN-GATE-REAL-RESOLUTION.md](emulator/OPEN-GATE-REAL-RESOLUTION.md) — where the 3840×2160 size is set in the firmware (2026-11-01).
- [REPOSITORY-NOTES.md](emulator/REPOSITORY-NOTES.md) — notes on the 7 studied third-party repositories (2026-11-01).

## docs/ — documentation archive (the former project docs folder)

- [INDEX.md](docs/INDEX.md) — documentation index (updated 2026-11-03).
- [README.md](docs/README.md) — chronicle of the attempt to port Wonder Lantern to the first-generation Z50 (2026-10-30, updated 2026-11-04).
- [EXPERIMENTS-S1-S108.md](docs/EXPERIMENTS-S1-S108.md) — digest of experiments S1–S108 (2026-11-05).
- [FIRMWARE-AND-EMULATOR.md](docs/FIRMWARE-AND-EMULATOR.md) — scheme of the C2.60 firmware and video path (no date stated).
- [emulator-README.md](docs/emulator-README.md) — emulator log: contracts S87–S90-r1 (current as of 2026-11-04).
- [EMULATOR-V11-README.md](docs/EMULATOR-V11-README.md) — emulator v10 with the v11 measurements and the S78 diagnostics (no date stated).
- [V10-INTEGRATION-REVIEW.md](docs/V10-INTEGRATION-REVIEW.md) — review and merge of the v10 update (2026-11-03).
- [VERIFICATION-LOCAL-V10.md](docs/VERIFICATION-LOCAL-V10.md) — results of the local v10 verification (no date stated).
- [V11-CAMERA-AND-S78.md](docs/V11-CAMERA-AND-S78.md) — on-camera measurements and the diagnostic build S78 (2026-11-03).
- [IMP-2000-INVESTIGATION.md](docs/IMP-2000-INVESTIGATION.md) — analysis of the IMP status 0x2000 after S78 (2026-11-03/04).
- [S79-CAMERA.md](docs/S79-CAMERA.md) — report on experiment S79 on the camera (2026-11-03).
- [POWER-INPUT-SENSOR.md](docs/POWER-INPUT-SENSOR.md) — why the stock firmware chooses the power transition 2 → 3; paired TG (2026-11-18).
- [TZ-S109.md](docs/TZ-S109.md) — tech spec: what to finish in the firmware and the emulator after S108 (2026-11-05).
- [TZ-S121.md](docs/TZ-S121.md) — tech spec for S121: true 4K Open Gate 3:2 (2026-11-08).
- [TZ-EMULATOR-v2-history.md](docs/TZ-EMULATOR-v2-history.md) — emulator tech spec v2: done, not done, acceptance rules (2026-10-31).
- [TZ-EMULATOR-v6-history.md](docs/TZ-EMULATOR-v6-history.md) — emulator tech spec v6: what works, what is missing, what to do (2026-10-31).
- [OPEN-GATE-STATUS-20261104.md](docs/OPEN-GATE-STATUS-20261104.md) — what is established and what is unknown about the open gate as of 2026-11-04.
- [OPEN-GATE-ROADMAP.md](docs/OPEN-GATE-ROADMAP.md) — the open gate and the conditions for verifying the result (no date stated).
- [USB-LIVE-PARAMS-PLAN.md](docs/USB-LIVE-PARAMS-PLAN.md) — design of a universal video build with pipeline parameters set over USB (2026-11-03).

## raw/ — raw work logs (verbatim English + Russian translation)

- [AGENTS-workflow-log.md](raw/AGENTS-workflow-log.md) — the full project work log by dates and builds;
  Russian translation: [AGENTS-workflow-log.ru.md](raw/AGENTS-workflow-log.md).
- [AGENTS-docs-log.md](raw/AGENTS-docs-log.md) — the full documentation log;
  Russian translation: [AGENTS-docs-log.ru.md](raw/AGENTS-docs-log.md).
- [README.md](raw/README.md) — the raw folder index.
- [NOTICE-docs.md](raw/NOTICE-docs.md) — legal notes for the logs;
  Russian translation: [NOTICE-docs.ru.md](raw/NOTICE-docs.md).

## research/ — emulator research reports (archive layer)

Verbatim copies of the original research reports (Russian original and full English translation);
folder index — [research/README.md](research/README.md): 28 documents (open gate in the emulator,
sessions S110…S143, the audio stack, the Bluetooth gamepad, the slot map, reviews of GitHub projects and third-party tools).

- [21-emulator-boot-chain.md](21-emulator-boot-chain.md) — the boot chain of the emulator (modules 15/18/21, camera and EX MCU).
