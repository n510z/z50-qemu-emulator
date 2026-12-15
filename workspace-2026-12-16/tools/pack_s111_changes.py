# SPDX-License-Identifier: GPL-2.0-or-later
"""S111 delivery packer: only changed/new files relative to the extracted
archive, into dist/z50-s111-changed/ + MANIFEST-S111.json (SHA-256)."""
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / 'dist/z50-s111-changed'

FILES = [
    # changed
    'emulator/models/nikon-z50-v6-models.h',
    'emulator/prepare_z50.py',
    'emulator/qemu/nikon-z50-display.c',
    'emulator/qemu/nikon-z50-v6-models.h',
    'emulator/qemu/nikon-z50-frame-device.h',
    'emulator/port-manifest.json',
    'emulator/blind_check_lab.py',
    'emulator/test_2016_model.py',
    'tools/z50_usb/z50_debug.py',
    'docs/AGENTS.md',
    # new
    'emulator/lv_step42_runner.py',
    'emulator/lv_step43_runner.py',
    'emulator/ptp_socket_server.py',
    'emulator/test_ptp_socket_server.py',
    'emulator/test_period_mechanism_s111.py',
    'emulator/s111_filter_b_sweep.py',
    'tools/z50_usb/emu_camera.py',
    'tools/fps_timing_analysis.py',
    'docs/research/S111-SESSION-RU.md',
    'docs/reports/fps-timing-analysis-s111.json',
    # evidence reports
    'reports/lv-step42-2016.json',
    'reports/lv-step42-control.json',
    'reports/lv-step43-inject.json',
    'reports/ptp-socket-server.json',
    'reports/ptp-socket-server-e2e.json',
    'reports/s111-filter-b-sweep.json',
    'reports/s111-native-pipeline-s77-b492.json',
    'reports/s111-native-pipeline-s77-b738.json',
    'reports/s111-native-pipeline-s77-b1392.json',
    'reports/s111-native-pipeline-s77-b2708.json',
]
REPORTS = {p for p in FILES if p.startswith('reports/')}


def main():
    manifest = []
    for src in FILES:
        p = ROOT / src
        if not p.exists():
            print('MISSING:', src)
            continue
        if src in REPORTS:
            dst = D / 'reports' / p.name
        else:
            dst = D / src
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
        rel = str(dst.relative_to(D)).replace(chr(92), '/')
        manifest.append({'path': rel,
                         'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                         'bytes': p.stat().st_size})
    # suite evidence under a stable name
    p = ROOT / 'reports/tests.json'
    if p.exists():
        dst = D / 'reports' / 'tests-s111-final.json'
        shutil.copy2(p, dst)
        manifest.append({'path': 'reports/tests-s111-final.json',
                         'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                         'bytes': p.stat().st_size})
    (D / 'MANIFEST-S111.json').write_text(
        json.dumps(manifest, indent=1) + '\n', encoding='utf8')
    bad = 0
    for m in manifest:
        if hashlib.sha256((D / m['path']).read_bytes()).hexdigest() != m['sha256']:
            bad += 1
            print('MISMATCH:', m['path'])
    print('files:', len(manifest), 'mismatches:', bad)
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())
