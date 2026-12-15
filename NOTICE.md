# Experimental Z50 QEMU port

[Русская версия](NOTICE.ru.md)

The device implementation is derived from WonderLantern/z30-qemu under GPL-2.0-or-later. Its license is preserved in COPYING. The GPU and functional ISP models are inherited work, not newly validated Z50 hardware behavior.

The initial port updates model names, firmware fingerprint validation, and payload source bounds. It intentionally does not reuse Z30 host-call addresses to simulate a successful Z50 menu startup. Existing device hypotheses, RAM windows and address comments remain candidates until confirmed against Z50 firmware and traces.

QEMU 10.2.4 source archive SHA-256: 821b545b92f165e57dddccac5077d76d4d436a226595b8813ad59306bbfd0746.

The local MSYS2 toolchain is extracted only under ../.toolchain. It does not install WSL or alter Windows optional components.

libfdt uses the exact QEMU wrap revision b6910bec11614980a21e46fbccc35934b671bd81 from the qemu/dtc mirror. Source archive SHA-256: e115f987eec23a1ba25150a46ced1675de3716072d3b4905afb3a9cda0f007c7. Its original license files are retained in the extracted source tree.

The Windows dependency archives are checked by pacman against MSYS2 package signatures. A slow public package was downloaded in HTTP ranges, checked for complete ranges/length, then subjected to the same pacman signature verification.

`z50_addresses.py` identifies the Z50 menu event object and the quality page 0xD6. The separate bounded native-helper test validates the 44-byte page layout and registry lookup. It explicitly supplies a zero BSS registry and is not boot or rendering evidence.
