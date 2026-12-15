# Attribution

[Русская версия](NOTICE-docs.ru.md)

> Archival document. Original: `<workspace>\emulator\docs\NOTICE.md` (verbatim copy taken 2026-12-06).

This directory is an independent local Z50 C2.60 firmware research attempt.
It is not an official WonderLantern or Nikon release.

`tools/build_z50.py` uses the MIT-licensed checked edit implementation and
input-derived Z30 decoder from WonderLantern/wonder-lantern-z30 and the
GPL-3.0 container validator from WonderLantern/nikon-fw-key-tool. Their original
license files and notices are retained in `upstream/`. Bitrate values follow
the original and balanced profiles documented by the Z30 project. No Z30 menu,
sound, crop or module-host implementation is included in the produced EG.

The new build and verification adapters are marked GPL-3.0-or-later. Original
Nikon images, extracted modules and derived firmware outputs are local inputs
and research artifacts, not part of an independently licensed source release.

The result has no physical-camera qualification. See README-RU.md for scope,
source identities, executed checks and remaining work.
