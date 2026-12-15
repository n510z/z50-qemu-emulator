# SPDX-License-Identifier: GPL-3.0-or-later
"""S66 / S66-diag: S63 (horizontal 13/8, width 3446) + T1 tail cycle length 14 -> 13.

Hardware 2026-11-01/02: S63 (filter 13/8 + width 3446), S65a (filter only) and S65b (width
only) all give a pink 4K screen and need a battery pull; S64-diag showed ISP status bit
0x100 and a reset resizer block. Rule read off every Nikon T1 record (tools/dump_t1_records.py,
reports/t1-records.json; Z50/Z30/Z6/Z7, 7 distinct steps): the P phases of a block occupy
contiguous coefficient slots whose total S = 2 * step * P, and tail byte +0x176 == S in all
of them (13/12 13, 4/3 16, 7/5 14, 3/2 12, 2/1 12, 3/1 18, 4/1 16). The copied 13/8 filter has
S = 13 (taps 4+3+3+3, 3+3+4+3) but every build kept the 7/5 tail 14. S66 sets it to 13.
Tail byte +0x174 (a: 9..12 in Nikon records, 10 for 7/5 and 2/1 with 4 taps) stays 10.
Variants:
  plain  S63 (S54 base, encoder 3840x2160) + tail 13
  diag   S64-diag test (S41-diag stop logger, 4632 registers, WD21B.BIN at 4K stop) + tail 13
Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_open_gate_s62 as s62

TAIL_S = s62.T1 + 0x176
SOURCES = {'plain': (b.ROOT/'output/open-gate-s63/EG1630U0.BIN',
                     '7d925627717bbf7d5ff25142caadbcba4683c9cc2e2e0466bd9493ca22c5610c'),
           'diag': (b.ROOT/'output/diag-s64/EG1630U2.BIN',
                    '4dcd2e6fcf52df4b9ecb0e4ed3841d5ede0b2caf87509a5d17d311701b0ba649')}


def build(source, variant):
    path, sha = SOURCES[variant]
    if b.sha(source) != sha or binascii.crc_hqx(source, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    if source[TAIL_S-b.BASE] != 14 or source[s62.T1+0x170-b.BASE:s62.T1+0x172-b.BASE] != (3446).to_bytes(2, 'little'):
        raise ValueError('T1 type 8 is not the S63 13/8 record with tail 14')
    edits = [b.Edit(TAIL_S-b.BASE, bytes([14]), bytes([13]), 'T1 type 8 tail cycle length 14 -> 13')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=sha, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    if [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y] != [TAIL_S-b.BASE]:
        raise ValueError('Unexpected binary difference')
    manifest = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    changed = manifest.get('changed_offsets', []) + [hex(TAIL_S)]
    report.update(step='S66' if variant == 'plain' else 'S66-diag', variant=variant,
                  artifact_type='standalone decoded EG module', source=path.name, source_sha256=sha,
                  source_path=str(path.resolve()), sha256=b.sha(image), size=len(image),
                  changed_offsets=changed, rule='T1 tail +0x176 = coefficient cycle span 2*step*P = 13 for 13/8, P 4',
                  camera_verified=False)
    if variant == 'diag':
        report.update(log_file='A:\\WD21B.BIN (4K record stop)', register_ranges=manifest.get('register_ranges'),
                      layout=manifest.get('layout'))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant', choices=tuple(SOURCES), required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(SOURCES[a.variant][0].read_bytes(), a.variant)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image)}))


if __name__ == '__main__':
    main()
