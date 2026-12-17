# SPDX-License-Identifier: GPL-2.0-or-later
"""Recreate the Z50 overlay and exercise its C models without a Nikon image."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent / "workspace-2026-12-16"
REV = "e365ac4ed21359c6f9fa4203efd41549cc0c0925"
RAW = f"https://raw.githubusercontent.com/WonderLantern/z30-qemu/{REV}/"
LICENSE_HASH = "dd3ce02338c3a48abb6ba59b48809f7108a8bd242cb0cc8be90daafa30707c28"


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, help="Local WonderLantern/z30-qemu tree for offline use")
    args = parser.parse_args()
    emu = ROOT / "emulator"
    manifest = json.loads((emu / "port-manifest.json").read_text(encoding="utf8"))
    inputs = {"qemu/" + k: v for k, v in manifest["sources"].items() if "z30" in k}
    inputs["COPYING"] = LICENSE_HASH
    if len(inputs) != 6:
        raise SystemExit("Invalid source manifest")
    with tempfile.TemporaryDirectory(prefix="z50-model-") as tmp:
        work = Path(tmp)
        lab = work / "emulator"
        lab.mkdir()
        for f in emu.glob("*.py"):
            shutil.copyfile(f, lab / f.name)
        shutil.copytree(emu / "models", lab / "models")
        (lab / "hardware-inputs").mkdir()
        for name in ("sensor-modes-s22.json", "sensor-reg-window-s48.json"):
            shutil.copyfile(emu / "hardware-inputs" / name, lab / "hardware-inputs" / name)
        report = Path("reports/s125-research/scaler-native.json")
        (work / report).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / report, work / report)
        for name, expected in inputs.items():
            if args.upstream:
                data = normalized(args.upstream / name)
            else:
                print("Fetching", name, flush=True)
                with urllib.request.urlopen(RAW + name, timeout=60) as response:
                    data = response.read().replace(b"\r\n", b"\n")
            if hashlib.sha256(data).hexdigest() != expected:
                raise SystemExit(f"Upstream mismatch: {name}")
            dest = work / "upstream/z30-qemu" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        env = dict(os.environ, PYTHONUTF8="1", Z50_HOST_MODELS_ONLY="1")
        for key in ["PYTHONPATH", "PYTHONOPTIMIZE", "PYTHONHOME"]:
            env.pop(key, None)
        def run(*args):
            subprocess.run([sys.executable, "-B", *args], cwd=lab, env=env, check=True)
        run("prepare_z50.py")
        reference = {p.name: normalized(p) for p in (emu / "qemu").glob("*.[ch]")}
        generated = {p.name: normalized(p) for p in (lab / "qemu").glob("*.[ch]")}
        changed = [k for k in reference.keys() | generated.keys() if generated.get(k) != reference.get(k)]
        if not reference or changed:
            raise SystemExit(f"Unexpected generated files: {changed}")
        print(f"OVERLAY-PASS {len(reference)} files", flush=True)
        run("-m", "unittest", "-v", "test_final_scaler_model", "test_frame_device", "test_z50_c_models")
        print("Z50-MODELS-PASS (host tests only, no firmware boot)")


if __name__ == "__main__":
    main()
