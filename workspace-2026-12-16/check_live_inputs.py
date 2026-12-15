# SPDX-License-Identifier: GPL-2.0-or-later
"""Check local inputs for the live Z50 launcher without starting QEMU."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
EMU = ROOT / "emulator"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, help="Path to an extracted EG image")
    args = parser.parse_args()
    missing = []

    def check(label, ok):
        print(("OK" if ok else "MISSING / НЕТ") + "  " + str(label))
        if not ok:
            missing.append(label)

    for name in ("numpy", "PIL"):
        check(name, importlib.util.find_spec(name) is not None)
    for script in ("rsp.py", "display_session.py"):
        path = Path("upstream/z30-qemu/tools") / script
        check(path, (ROOT / path).is_file())
    exe = Path(os.getenv("Z50_QEMU_BINARY", EMU / ".build/build/qemu-system-arm.exe"))
    check(exe, exe.is_file())
    check("Tk wish", shutil.which("wish") or Path("C:/msys64/mingw64/bin/wish.exe").is_file())
    check("EG (--firmware)", args.firmware and args.firmware.is_file() and args.firmware.stat().st_size > 0)
    nor = EMU / "hardware-inputs/nor-s159"
    try:
        entries = json.loads((nor / "nor-partitions.json").read_text(encoding="utf-8"))["partitions"]
        entry = next(p for p in entries if p.get("item") == "0x3b")
        blob = nor / entry["file"]
        ok = (blob.is_file() and blob.stat().st_size == int(entry["size"], 0)
              and hashlib.sha256(blob.read_bytes()).hexdigest() == entry["sha256"])
        check(f"{blob.name} (NOR 0x3b, size + SHA-256)", ok)
    except (OSError, KeyError, StopIteration, ValueError, TypeError) as error:
        print(error)
        check("NOR manifest / описание NOR", False)
    print("Missing or invalid / Нет или не совпадает:", len(missing))
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
