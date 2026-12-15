# SPDX-License-Identifier: GPL-3.0-or-later
"""S71: S70R (read-only USB debugger) + the S67 4K width-3446 resizer chain, for LIVE debugging.

S67 (= S54 + S63 T1/T2/row-5 width 3446 + S66 T1 tail 13 + resizer buffer stride 5184 / width
3446 / frame 0xb36700) fails on hardware: 4K record pink/green, hang, battery pull; S67-diag
showed IMP1 0x203c0000 never configured. S70R reads IMP0/IMP1/resizer live over USB (FEE2), also
during recording. S71 transplants exactly the byte runs that differ S54 -> S67 onto S70R. They do
not overlap the S57 pasp hook (0x102c2708.., 0x102ce52e.., 0x102ce692..) nor the S70R operation-
table words (0x11387ff0, 0x11388028..2f); every run is checked to hold the S54 bytes in S70R.
Expected: photo and 1080p as S70R; 4K record fails like S67. Whether PTP stays alive during the
4K failure is unknown. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b

SOURCES = {'s70r': (b.ROOT/'output/usb-debug-s70r/EG1630UC.BIN',
                    '1c3f76fbbc65246ccae8aebc7fbdbeaa65b1385f985e51ede5394838c0fc70db'),
           's54': (b.ROOT/'output/open-gate-s54/EG1630TR.BIN',
                   '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'),
           's67': (b.ROOT/'output/open-gate-s67/EG1630U7.BIN',
                   '33f7be83534452b5f1db1dc6cccbaf09bc734562b2fe723c21aa2d4148975698')}


def load(name):
    path, expected = SOURCES[name]
    data = path.read_bytes()
    if b.sha(data) != expected or binascii.crc_hqx(data, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    return data


def runs(a, c):
    out = []
    for i in range(len(a) - 2):           # last two bytes = CRC
        if a[i] != c[i]:
            if out and out[-1][1] == i:
                out[-1][1] = i + 1
            else:
                out.append([i, i + 1])
    return out


def build():
    s70r, s54, s67 = load('s70r'), load('s54'), load('s67')
    if len(s54) != len(s67):
        raise ValueError('S67 must not append to S54')
    edits = []
    for lo, hi in runs(s54, s67):
        if s70r[lo:hi] != s54[lo:hi]:
            raise ValueError(f'S70R differs from S54 at {lo + b.BASE:#x}; transplant unsafe')
        edits.append(b.Edit(lo, s54[lo:hi], s67[lo:hi], f'S67 run {lo + b.BASE:#x}'))
    image, report = b.apply_patch(s70r, edits, b'', expected_sha256=b.sha(s70r), base=b.BASE,
                                  capacity=len(s70r) - 2)
    if len(image) != len(s70r) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = [i for i, (x, y) in enumerate(zip(s70r[:-2], image[:-2])) if x != y]
    if set(changed) != allowed:
        raise ValueError('Unexpected binary difference')
    base_manifest = json.loads(SOURCES['s70r'][0].with_suffix('.json').read_text(encoding='utf-8'))
    report.update(step='S71', artifact_type='standalone decoded EG module',
                  source_path=str(SOURCES['s70r'][0].resolve()),
                  debug_layout=base_manifest['debug_layout'], word_ranges=base_manifest['word_ranges'],
                  ram_ranges=base_manifest['ram_ranges'], gate_setting=base_manifest['gate_setting'],
                  magic=base_manifest['magic'],
                  base='S70R EG1630UC', base_sha256=b.sha(s70r), transplant='S54 EG1630TR -> S67 EG1630U7',
                  sha256=b.sha(image), size=len(image), runs=len(edits),
                  changed_offsets=[hex(i + b.BASE) for i in changed],
                  buffer=dict(width=3446, stride=5184, height=2268, frame_bytes=5184 * 2268),
                  usb_debugger='S70R FEE0/FEE1/FEE2 read-only, gate setting 0x158e',
                  expected='photo/1080p as S70R; 4K record fails like S67; read IMP0/IMP1 live',
                  camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'runs': report['runs']}))


if __name__ == '__main__':
    main()
