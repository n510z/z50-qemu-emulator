# SPDX-License-Identifier: GPL-3.0-or-later
"""Pack the Z50 emulator sources, tools and documentation into one small zip.

Read-only for the project: files are copied into a new zip, nothing is moved or
deleted. Excluded: QEMU build tree (emulator/.build), run folders and SD images
(emulator/.local), toolchains, caches, Nikon firmware/EG images, movies and
logs from the card (only decoded JSON evidence is packed), scratch tmp_*.py.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE = 2 * 1024 * 1024
SKIP_DIRS = {'.build', '.local', '__pycache__', '.git', '.toolchain', '.backup-pre-kit-v5-20261031', 'backups'}
SKIP_SUFFIX = {'.bin', '.mov', '.mp4', '.img', '.zip', '.exe', '.dll', '.pyc', '.jpg', '.png'}

# (source, archive path); directories are walked.
ITEMS = [
    ('research/EMULATOR-KIT-README-RU.md', 'README-AI.md'),
    ('research/EMULATOR-TZ-v9-RU.md', 'TZ-EMULATOR-RU.md'),
    ('research/EMULATOR-TZ-v6-RU.md', 'docs/TZ-EMULATOR-v6-history-RU.md'),
    ('research/EMULATOR-TZ-RU.md', 'docs/TZ-EMULATOR-v2-history-RU.md'),
    # EXPEED 6 reference models (SDES/RAW/ISP/LCD) used for Z50 tasks T1-T4.
    ('upstream/z6-qemu/qemu', 'upstream/z6-qemu/qemu'),
    ('upstream/z6-qemu/docs', 'upstream/z6-qemu/docs'),
    ('upstream/z6-qemu/README.md', 'upstream/z6-qemu/README.md'),
    ('AGENTS.md', 'docs/AGENTS.md'),
    ('README-RU.md', 'docs/README-RU.md'),
    ('NOTICE.md', 'docs/NOTICE.md'),
    ('emulator/README-RU.md', 'docs/emulator-README-RU.md'),
    ('research', 'docs/research'),
    ('reports/video-map.json', 'docs/reports/video-map.json'),
    ('reports/tkernel-svc-wrappers.json', 'docs/reports/tkernel-svc-wrappers.json'),
    ('reports/tkernel-abi-s27.json', 'docs/reports/tkernel-abi-s27.json'),
    ('reports/tkernel-library', 'docs/tkernel-library'),
    ('reports/firmware-atlas', 'docs/firmware-atlas'),
    ('reports/document-review-qemu/emulation-z50-qemu.txt', 'docs/external/emulation-z50-qemu-user-doc.txt'),
    ('emulator', 'emulator'),
    ('upstream/z30-qemu', 'upstream/z30-qemu'),
    # Imported by build_open_gate_s15/s16/s18 (path set up in build_z50.py).
    ('upstream/wonder-lantern-z30/src/z30_extensions', 'upstream/wonder-lantern-z30/src/z30_extensions'),
    ('tools', 'tools'),
    # Decoded hardware evidence (no movies, no raw card logs).
    ('reports/mmu-probe-control.json', 'hardware-evidence/emulator/mmu-probe-control.json'),
    ('reports/capture-mmio-s13.json', 'hardware-evidence/emulator/capture-mmio-s13.json'),
    ('reports/photo-safety-s31.json', 'hardware-evidence/emulator/photo-safety-s31.json'),
    ('reports/diag-s31-native-mutate.json', 'hardware-evidence/emulator/diag-s31-native-mutate.json'),
    ('reports/recording-lab-s31.json', 'hardware-evidence/emulator/recording-lab-s31.json'),
    ('reports/diag-s27-card/decoded/result.json', 'hardware-evidence/camera/s27-logs.json'),
    ('reports/diag-s27-card/frame-analysis.json', 'hardware-evidence/camera/s27-s24-frames.json'),
    ('reports/s28-camera-A/report.json', 'hardware-evidence/camera/s28-A-bright-logs.json'),
    ('reports/s28-camera-B/report.json', 'hardware-evidence/camera/s28-B-dark-logs.json'),
    ('reports/s28-camera-frames.json', 'hardware-evidence/camera/s28-frames.json'),
    ('reports/s29-camera/report.json', 'hardware-evidence/camera/s29-logs.json'),
    ('reports/s29-camera/frames.json', 'hardware-evidence/camera/s29-frames.json'),
    ('reports/s30-camera-4k/report.json', 'hardware-evidence/camera/s30-4k-logs.json'),
    ('reports/s30-camera-1080/report.json', 'hardware-evidence/camera/s30-1080-logs.json'),
    ('reports/s30-camera-frames.json', 'hardware-evidence/camera/s30-frames.json'),
    ('reports/diag-s22-card.json', 'hardware-evidence/camera/s22-sensor-modes.json'),
    ('reports/diag-s21-card.json', 'hardware-evidence/camera/s21-registers.json'),
    ('reports/diag-s20-r1-card.json', 'hardware-evidence/camera/s20-r1-state.json'),
    # Open-gate chain 2026-10-31 (S37..S47): ISP resizer, sensor commands.
    ('reports/s37-diag-camera/report.json', 'hardware-evidence/camera/s37-diag-raw-window.json'),
    ('reports/s39-diag-camera/report.json', 'hardware-evidence/camera/s39-isp-registers.json'),
    ('reports/s41-diag-camera/report.json', 'hardware-evidence/camera/s41-isp-registers.json'),
    ('reports/s43-diag-camera/report.json', 'hardware-evidence/camera/s43-isp-stall.json'),
    ('reports/s45-camera/frames.json', 'hardware-evidence/camera/s45-frames.json'),
    ('reports/s46-diag-camera/report.json', 'hardware-evidence/camera/s46-sensor-blocks.json'),
    ('reports/s47-diag-camera/report.json', 'hardware-evidence/camera/s47-sensor-commands.json'),
    ('reports/s48-diag-camera/report.json', 'hardware-evidence/camera/s48-sensor-setup-frames.json'),
    ('reports/open-gate-s49-native.json', 'hardware-evidence/emulator/s49-sensor-window-hook.json'),
    ('reports/diag-s39-register-ranges.json', 'hardware-evidence/camera/s39-register-ranges.json'),
    ('reports/sdes-on.json', 'hardware-evidence/emulator/sdes-model-step37.json'),
    ('reports/lv-sdes-on2.json', 'hardware-evidence/emulator/lv-honest-sdes.json'),
    ('reports/accept-tests.json', 'hardware-evidence/emulator/tests.json'),
    # Open-gate S50..S62 (2026-11-01): decoded frame/geometry JSON only (movies/jpg skipped).
    ('reports/s50-camera', 'hardware-evidence/camera/s50'),
    ('reports/s51-camera', 'hardware-evidence/camera/s51'),
    ('reports/s54-camera', 'hardware-evidence/camera/s54'),
    ('reports/s57-camera', 'hardware-evidence/camera/s57'),
    ('reports/s58-camera', 'hardware-evidence/camera/s58'),
    ('reports/s59-camera', 'hardware-evidence/camera/s59'),
    ('reports/s60-camera', 'hardware-evidence/camera/s60'),
    ('reports/s62-camera', 'hardware-evidence/camera/s62'),
    ('reports/resizer-records.json', 'docs/reports/resizer-records.json'),
    ('reports/resizer-filter-model-check.json', 'docs/reports/resizer-filter-model-check.json'),
    # Server analysis (research/GHIDRA-SERVER-RU.md); full Ghidra exports are too large, regenerate.
    ('reports/server-research/mmio_flow.jsonl', 'docs/server-research/mmio_flow.jsonl'),
    ('reports/server-research/c/diffexec-all.jsonl', 'docs/server-research/diffexec-all.jsonl'),
    ('reports/server-research/b/work_match', 'docs/server-research/match'),
]
BIG_OK = {'reports/server-research/mmio_flow.jsonl'}   # compresses ~10x; needed for TZ T5
# The rented analysis server is the user's: its address/ports never leave the project.
# Exact strings only, and never in data files (bare port digits occur inside hex addresses).
REDACT = [(b"'<vast-host>'", b"'<vast-host>'"), (b'<vast-host>', b'<vast-host>'),
          (b'$Port = 22', b'$Port = 22'), (b':<status-port>/', b':<status-port>/')]
TEXT_SUFFIX = {'.md', '.ps1', '.sh', '.py'}


def walk(folder):
    # Prune build/run/cache trees before descending (emulator/.build holds the QEMU tree).
    out = []
    for base, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        out += [Path(base)/n for n in sorted(names)]
    return out


def wanted(path):
    if any(part in SKIP_DIRS for part in path.parts):
        return False
    if path.suffix.lower() in SKIP_SUFFIX or path.name.startswith('tmp_'):
        return False
    if path.relative_to(ROOT).as_posix() in BIG_OK:
        return True
    return path.stat().st_size <= MAX_FILE


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=ROOT/'dist/z50-emulator-kit-20261031.zip')
    a = p.parse_args()
    if a.output.exists():
        p.error(f'{a.output} exists; choose a new name (never overwritten)')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    entries, skipped, missing = [], [], []
    for src, dst in ITEMS:
        s = ROOT/src
        if not s.exists():
            missing.append(src)
            continue
        files = [s] if s.is_file() else walk(s)
        for f in files:
            rel = f.relative_to(s) if s.is_dir() else None
            target = f'{dst}/{rel.as_posix()}' if rel else dst
            (entries if wanted(f) else skipped).append((f, target))
    manifest = []
    with zipfile.ZipFile(a.output, 'x', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f, target in entries:
            data = f.read_bytes()
            if f.suffix.lower() in TEXT_SUFFIX:
                for old, new in REDACT:
                    data = data.replace(old, new)
            z.writestr(target, data)
            manifest.append(dict(path=target, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        z.writestr('MANIFEST.json', json.dumps(dict(files=manifest, missing_sources=missing,
                   excluded=sorted({t.split('/')[0] + '/' + Path(t).suffix for _, t in skipped})), indent=1))
    print(json.dumps(dict(zip=str(a.output), files=len(manifest), zip_mb=round(a.output.stat().st_size/2**20, 2),
                          raw_mb=round(sum(m['bytes'] for m in manifest)/2**20, 2), skipped=len(skipped),
                          missing=missing), indent=1))


if __name__ == '__main__':
    main()
