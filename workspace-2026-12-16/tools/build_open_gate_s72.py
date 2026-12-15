# SPDX-License-Identifier: GPL-3.0-or-later
"""S72: S71 + six IMP tiles in dual-IMP mode (tile split 0x100bc20a), for LIVE debugging.

0x100bc20a(input W, dual, out) splits the IMP width into tiles: W <= 0x400 -> 1, <= 0x7b0 -> 2,
else n = (W-0x401)/0x3b0 + 2, and in dual mode (cfg+0xcc, 0x100ac084: 4K record) n = (n+1) & ~1.
Stock 4K W 4000 -> 6 tiles (736/736/720); S71 W 3446 -> 4 tiles (928/928/902). USB on camera
(reports/usb-captures/s70r-4k30-impsvc vs s71-4k30-impsvc): stock dual job runs (IMP0 callback
0x100e167f, IMP1 0x100e159f, 0xc180afe0 = 1), S71 dual job ends at the first frame (idle callbacks
0x100e1443/0x100e13f1, IMP1 registers 0). Hypothesis tested here: dual mode needs 6 tiles.
Edit 0x100bc236: adds r3,#1; bic r3,r3,#1 -> movs r3,#6; nop.w (dual branch with W > 0x7b0 only).
Stock 4K (n already 6) unchanged; any other dual mode with W in 0x7b1..3856 or > 4800 changes too.
Expected 3446 split: 672 x5, last 486, overlap 40. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b

S71 = (b.ROOT/'output/open-gate-s71/EG1630UD.BIN',
       '8b299ff2caf5729fc374ef9e4c94afe242a8322adc7fe2470722ea51a901ad62')
TILE_EDIT = 0x100bc236
OLD = bytes.fromhex('5b1c23f00103')    # adds r3,r3,#1 ; bic r3,r3,#1
NEW = bytes.fromhex('0623aff30080')    # movs r3,#6    ; nop.w


def load():
    path, expected = S71
    data = path.read_bytes()
    if b.sha(data) != expected or binascii.crc_hqx(data, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    return data


def build():
    s71 = load()
    edits = [b.Edit(TILE_EDIT - b.BASE, OLD, NEW, 'dual-IMP tile count 6 (0x100bc20a)')]
    image, report = b.apply_patch(s71, edits, b'', expected_sha256=b.sha(s71), base=b.BASE,
                                  capacity=len(s71) - 2)
    if len(image) != len(s71) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    changed = [i for i, (x, y) in enumerate(zip(s71[:-2], image[:-2])) if x != y]
    if not set(changed) <= {TILE_EDIT - b.BASE + i for i in range(len(OLD))}:
        raise ValueError('Unexpected binary difference')
    base_manifest = json.loads(S71[0].with_suffix('.json').read_text(encoding='utf-8'))
    report.update(step='S72', artifact_type='standalone decoded EG module',
                  source_path=str(S71[0].resolve()), base='S71 EG1630UD', base_sha256=b.sha(s71),
                  debug_layout=base_manifest['debug_layout'], word_ranges=base_manifest['word_ranges'],
                  ram_ranges=base_manifest['ram_ranges'], gate_setting=base_manifest['gate_setting'],
                  magic=base_manifest['magic'], sha256=b.sha(image), size=len(image),
                  changed_offsets=[hex(i + b.BASE) for i in changed],
                  expected_tiles_3446=dict(count=6, first=672, middle=672, last=486, overlap=40),
                  expected='photo/1080p as S71; 4K record: dual IMP job keeps running if 6 tiles '
                           'was the missing condition; read IMP0/IMP1 + 0xc180afc0 live',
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
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image)}))


if __name__ == '__main__':
    main()
