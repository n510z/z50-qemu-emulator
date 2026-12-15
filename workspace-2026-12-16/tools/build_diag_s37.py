# SPDX-License-Identifier: GPL-3.0-or-later
"""S37-diag: S35-diag (S34-diag stop logger, 36 register words) + S37's RAW-window hook.

Hardware S37 (2026-10-31, reports/s37-camera): DSC_0050 4K 29.97p (150/150),
DSC_0051 4K 23.98p (99/99), DSC_0052 1080p (111/111) live; 4K registers to
1080p with correlation 0.96, scale 1.00/1.00, shift 0 -> no visible change.
Two explanations remain: the hook's match *r1 == (56, 186, 5600, 3174) never
hits on camera (S36-diag could not copy *r1: r1 was only 2-aligned), or RAW
0x20068508/0x2006850c changes but a later stage (ISP crop) keeps the window.
The stop log answers that: 0x2006850c = 5600x3728 / 0x20068508 = 0x00be0038
means the hook applied; 5600x3174 means it never matched.
Base = S35-diag (4K = S35, 1080p = S24, diagnostic only, record 4K).
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s36 as s36
import build_open_gate_s37 as s37

SOURCE = b.ROOT/'output/diag-s35/EG1630T7.BIN'
SOURCE_SHA = '3d3cd86e12db1ff67537e09be5766503550780cf564188f73c783e84ef16f3b5'


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S35-diag decoded EG')
    if source[s36.HOOK-b.BASE:s36.HOOK-b.BASE+8] != s36.HOOK_PROLOGUE:
        raise ValueError('0x101159d8 prologue changed')
    at = b.BASE + len(source) - 2
    at = (at + 3) & ~3
    pad = at - (b.BASE + len(source) - 2)
    append = bytes(pad) + s37.trampoline(at)
    append = append.ljust((len(append)+3) & ~3, b'\0')
    hook = bytes.fromhex('dff800f0') + (at | 1).to_bytes(4, 'little')
    edits = [b.Edit(s36.HOOK-b.BASE, s36.HOOK_PROLOGUE, hook, 'RAW-window writer hook -> S37 trampoline')]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=SOURCE_SHA, base=b.BASE,
                                 capacity=len(source)-2+len(append))
    # Keep the S35-diag logger layout (logger address, register words) for the native probes.
    report = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf-8'))
    report.pop('source_path', None)
    report['hook_patch'] = patch
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = set(range(edits[0].offset, edits[0].offset+8))
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:len(source)-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S37-diag', artifact_type='standalone decoded EG module', source='S35-diag',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  changed_offsets=report.get('changed_offsets', []) + [hex(s36.HOOK+i) for i in range(8)],
                  trampoline=hex(at), appended_bytes=len(append),
                  rule=f'*r1 == {s37.MODE13} -> y0 {s37.MODE21_Y0}, rows {s37.MODE21_ROWS}; else passthrough',
                  log_file='A:\\WD21B.BIN (4K record stop), decode read_diag_s20.py',
                  question='does the S37 hook change RAW 0x20068508/0x2006850c on camera',
                  camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
