# SPDX-License-Identifier: GPL-3.0-or-later
"""S45: S40 + complete Z6 C3.80 vertical 3/2 resizer configuration for 4K record.

Hardware S44 (2026-10-31): step 3/2 + a=15 but the 7/5 filter tables kept ->
pink 4K, no file (like S42). The T2 record holds a full polyphase vertical
filter, not just the step: +0x04..+0x07 phase setup (Z50 7/5: 01 05 00 02),
two coefficient blocks +0x1c..+0x3b and +0x44..+0x6b (one per Bayer row
parity: per-phase tap counts, then coefficients in 1/128 that sum to 128,
e.g. 2f 44 0d), and +0x78..+0x7f = a, numerator, b, denominator. Types 3 and 5
(both 4/3) carry identical blocks, so both blocks are vertical.

S45 copies these four ranges from the Z6 4K FX record (0x1152e100, step 3/2,
3412 -> 2274, width 4042; Nikon-validated on the same EXPEED 6) into Z50 T2
type 8 (0x1136e0c8). Sizes stay Z50's: input 3728 (S40), output 4000 x 2268.
Resizer consumes 2268 * 3/2 = 3402 of 3728 rows; desqueeze x15/14.
b (=280) is Z6's value for width 4042, ours is 4000 — remaining risk.
Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s40/EG1630TD.BIN'
SOURCE_SHA = 'cc7833b205a81122aa8d9f5f1f006f03c43d4af6eb4682aa897918a6a97d660c'
Z6 = b.ROOT/'firmware/extracted/z6-eg-stock.bin'
Z6_SHA = '1e6348d58750e67372d0a8e363932c57ee9c04d0eb8f62803bcd19812df0d25c'
Z50_REC, Z6_REC = 0x1136e0c8, 0x1152e100
RANGES = ((0x04, 0x08), (0x1c, 0x6c), (0x78, 0x80))
EXPECT_Z50 = {0x04: '01050002', 0x78: '110007 00ec010500'.replace(' ', '')}


def build(source, z6):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S40 decoded EG')
    if b.sha(z6) != Z6_SHA:
        raise ValueError('Requires the verified Z6 C3.80 EG (tools/extract_z6.py)')
    rec = lambda img, at, lo, hi: img[at+lo-b.BASE:at+hi-b.BASE]  # noqa: E731
    if rec(source, Z50_REC, 0x04, 0x08).hex() != '01050002' or rec(source, Z50_REC, 0x78, 0x80).hex() != '11000700ec010500':
        raise ValueError('Z50 T2 type 8 record is not the stock 7/5 configuration')
    if rec(z6, Z6_REC, 0x78, 0x80).hex() != '0f00030018010200':
        raise ValueError('Z6 record is not the 4K FX 3/2 configuration')
    edits = [b.Edit(Z50_REC+lo-b.BASE, rec(source, Z50_REC, lo, hi), rec(z6, Z6_REC, lo, hi),
                    f'T2 type 8 +{lo:#x}..+{hi:#x} <- Z6 0x1152e100 (vertical 3/2)') for lo, hi in RANGES]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S45', artifact_type='standalone decoded EG module', source='S40', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), z6_eg_sha256=Z6_SHA,
                  changed_offsets=[hex(i+b.BASE) for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y],
                  change='Z6 4K FX vertical 3/2 polyphase configuration copied into Z50 4K record (T2 type 8)',
                  rows_consumed=3402, desqueeze_vertical=15/14, camera_verified=False, open_gate_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--z6', type=Path, default=Z6)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes(), a.z6.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
