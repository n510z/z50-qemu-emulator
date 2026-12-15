# SPDX-License-Identifier: GPL-3.0-or-later
"""Pack a complete, junk-free backup of the Z50 project into one zip.

Read-only for the project: files are copied into a new zip, nothing moved or
deleted. Included: all documentation, research, tools, emulator sources
(generator, generated overlay, probes, tests, hardware input tables), small
upstream sources, decoded reports and card logs (no movies), every build's
manifest/INSTALL and the EG images of the key builds (KEY_BUILDS).
Excluded: Nikon firmware containers and decrypted stock images (download and
decrypt again; hashes in BACKUP-README-RU.md), toolchains, QEMU source/build
trees, run folders and SD images, Python packages, caches, movies, old zips,
temporary scripts, files larger than the limits below.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {'.build', '.local', '__pycache__', '.git', '.toolchain', '.backup-pre-kit-v5-20261031',
             'python-libs', 'firmware', 'dist', 'samples', 'ghidra', 'blocks'}
TEXT = {'.md', '.py', '.json', '.txt', '.html', '.csv', '.log', '.c', '.h', '.sh', '.ps1', '.cfg', '.toml',
        '.yml', '.yaml', '.ini', '.ld', '.s', '.S', '.inc', '.mak', '.build', '.gitignore', ''}
IMAGES = {'.jpg', '.png', '.svg'}
MAX_TEXT, MAX_IMAGE, MAX_CARD_LOG = 2 << 20, 1 << 20, 1 << 20
KEY_BUILDS = {
    'output/install-safe/EG1630SD.BIN': 'S13: stable everyday firmware (3 quality levels, verified)',
    'output/open-gate-s24/EG1630SS.BIN': 'S24: base of the diagnostic loggers (1080p open-gate frames, 5 fps)',
    'output/open-gate-s45/EG1630TI.BIN': 'S45: newest open-gate step (full-height ISP chain, pink band)',
    'output/diag-s48/EG1630TL.BIN': 'S48-diag: full sensor command journal',
    'output/open-gate-s57/EG1630TU.BIN': 'S57: best verified open gate (98 % height, pasp 56:65)',
    'output/usb-debug-s70r/EG1630UC.BIN': 'S70R: stock 4K + read-only USB debugger (FEE0/1/2)',
    'output/open-gate-s77/EG1630UJ.BIN': 'S77: current test (3446 width, live b override, IMP snapshot + IRQ log)',
}
TOP = ['AGENTS.md', 'README-RU.md', 'NOTICE.md', '.gitignore', 'VIDEO-V2-RU.md', 'VIDEO-V3-RU.md',
       'VIDEO-V4-RU.md', 'VIDEO-V5-RU.md', 'watch_probe.py', 'research', 'tools', 'emulator', 'upstream',
       'reports', 'output']


def wanted(rel, size):
    parts = rel.parts
    if any(p in SKIP_DIRS for p in parts) or rel.name.startswith('tmp_'):
        return False
    if rel.as_posix() in KEY_BUILDS:
        return True
    suffix = rel.suffix if rel.suffix in ('.S', '.s') else rel.suffix.lower()
    if parts[0] == 'reports' and suffix == '.bin':
        return size <= MAX_CARD_LOG          # decoded-from-card raw logs (WD*.BIN, WSN*.BIN)
    if suffix in IMAGES:
        return size <= MAX_IMAGE
    return suffix in TEXT and size <= MAX_TEXT


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        p.error(f'{a.output} exists; choose a new name (never overwritten)')
    a.output.parent.mkdir(parents=True, exist_ok=True)
    files, skipped = [], 0
    for top in TOP:
        src = ROOT/top
        if src.is_file():
            files.append(src)
            continue
        for base, dirs, names in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for n in sorted(names):
                f = Path(base)/n
                if wanted(f.relative_to(ROOT), f.stat().st_size):
                    files.append(f)
                else:
                    skipped += 1
    manifest = []
    with zipfile.ZipFile(a.output, 'x', zipfile.ZIP_DEFLATED, compresslevel=9, allowZip64=True) as z:
        readme = ROOT/'research/BACKUP-README-RU.md'
        z.write(readme, 'README-BACKUP-RU.md')
        for f in files:
            rel = f.relative_to(ROOT).as_posix()
            data = f.read_bytes()
            z.writestr(rel, data)
            manifest.append(dict(path=rel, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
        z.writestr('MANIFEST.json', json.dumps(dict(files=manifest, key_builds=KEY_BUILDS,
                                                   excluded_dirs=sorted(SKIP_DIRS)), indent=1))
    print(json.dumps(dict(zip=str(a.output), files=len(manifest), skipped=skipped,
                          zip_mb=round(a.output.stat().st_size/2**20, 1),
                          raw_mb=round(sum(m['bytes'] for m in manifest)/2**20, 1)), indent=1))


if __name__ == '__main__':
    main()
