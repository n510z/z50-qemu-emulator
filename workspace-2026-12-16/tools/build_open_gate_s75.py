# SPDX-License-Identifier: GPL-3.0-or-later
"""S75: S74 + the S61 movie-chain width 3328 (15 one-byte runs S54 -> S61), live b override kept.

S73/S74 with T2 b = 738: the resizer delivers full 3446x2268 frames, yet the dual IMP job ends at
record start (IMP1 never configured, LV pink/green, no file). The chain after IMP still expects
3840 (encoder, size table 0x1136b184, ISP final desc), i.e. a horizontal UPSCALE 3446 -> 3840 that
no stock mode uses (stock 4000 -> 3840). S61 changed exactly those widths to 3328 (S60 camera:
encoder 3328 works). Earlier S68 combined them only while the resizer was stalled by b = 492.
Every run is checked to still hold the S54 bytes in S74. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b

SOURCES = {'s74': (b.ROOT/'output/open-gate-s74/EG1630UG.BIN',
                   '4d0244bb3404f6b343d2f2bb09a6685b93f46ea373c12ed8aef5eeafd402e1f2'),
           's54': (b.ROOT/'output/open-gate-s54/EG1630TR.BIN',
                   '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'),
           's61': (b.ROOT/'output/open-gate-s61/EG1630TY.BIN',
                   'ab38843ba29393cd97759e606f2829718aeb54c5617bfafe8d307e6ac48bd71e')}


def load(name):
    path, expected = SOURCES[name]
    data = path.read_bytes()
    if binascii.crc_hqx(data, 0) or b.sha(data) != expected:
        raise ValueError(f'Requires exact saved {path.name}')
    return data


def runs(a, c):
    out = []
    for i in range(len(a) - 2):
        if a[i] != c[i]:
            if out and out[-1][1] == i:
                out[-1][1] = i + 1
            else:
                out.append([i, i + 1])
    return out


def build():
    s74, s54, s61 = load('s74'), load('s54'), load('s61')
    if len(s54) != len(s61):
        raise ValueError('S61 must not append to S54')
    edits = []
    for lo, hi in runs(s54, s61):
        if s74[lo:hi] != s54[lo:hi]:
            raise ValueError(f'S74 differs from S54 at {lo + b.BASE:#x}; transplant unsafe')
        edits.append(b.Edit(lo, s54[lo:hi], s61[lo:hi], f'S61 width 3328 run {lo + b.BASE:#x}'))
    image, report = b.apply_patch(s74, edits, b'', expected_sha256=b.sha(s74), base=b.BASE,
                                  capacity=len(s74) - 2)
    if len(image) != len(s74) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = [i for i, (x, y) in enumerate(zip(s74[:-2], image[:-2])) if x != y]
    if set(changed) != allowed:
        raise ValueError('Unexpected binary difference')
    base_manifest = json.loads(SOURCES['s74'][0].with_suffix('.json').read_text(encoding='utf-8'))
    report.update({k: base_manifest[k] for k in ('debug_layout', 'word_ranges', 'ram_ranges',
                                                 'gate_setting', 'magic', 'override', 'source_path')})
    report.update(step='S75', artifact_type='standalone decoded EG module',
                  source_sha256=base_manifest['source_sha256'], base='S74 EG1630UG', base_sha256=b.sha(s74),
                  transplant='S54 EG1630TR -> S61 EG1630TY', runs=len(edits), sha256=b.sha(image),
                  size=len(image),
                  changed_offsets=sorted(set(base_manifest['changed_offsets']) | {hex(i + b.BASE) for i in changed}),
                  expected='4K: IMP 3446x2268 -> encoder 3328x2160 (no horizontal upscale); arm b = 738 live',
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
