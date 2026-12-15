# SPDX-License-Identifier: GPL-3.0-or-later
"""S74: S73 with the native IMP tile split restored (S72 edit at 0x100bc236 undone).

S72 forced 6 IMP tiles in dual mode to test a hypothesis that S73 refuted: the 8-line
resizer stall came from T2 b (S73 with b = 738 -> full 2268-line frames). With the resizer
running, the dual IMP job still ends at record start. Nikon's own split for width 3446 in
dual mode is 4 tiles (928/928/902), the S72 one 6 tiles with a 486 last tile, so S74 returns
to the native split. Everything else (FEE3 override + hook) is S73, so b is still set live.
Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_open_gate_s72 as s72

S73 = (b.ROOT/'output/open-gate-s73/EG1630UF.BIN',
       '8b9d273f796f855cf858162ea91d281047a5f0779267fe904d5dc737c598c5b0')


def build():
    path, expected = S73
    source = path.read_bytes()
    if b.sha(source) != expected or binascii.crc_hqx(source, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    edits = [b.Edit(s72.TILE_EDIT - b.BASE, s72.NEW, s72.OLD, 'native dual-IMP tile split restored')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=expected, base=b.BASE,
                                  capacity=len(source) - 2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    s71 = s72.load()
    changed = [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y]
    if not set(changed) <= set(range(s72.TILE_EDIT - b.BASE, s72.TILE_EDIT - b.BASE + 6)):
        raise ValueError('Unexpected binary difference')
    if image[s72.TILE_EDIT - b.BASE:s72.TILE_EDIT - b.BASE + 6] != s71[s72.TILE_EDIT - b.BASE:s72.TILE_EDIT - b.BASE + 6]:
        raise ValueError('Tile split is not the S71 code')
    base_manifest = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    s71_manifest = json.loads(s72.S71[0].with_suffix('.json').read_text(encoding='utf-8'))
    report.update({k: base_manifest[k] for k in ('debug_layout', 'word_ranges', 'ram_ranges',
                                                 'gate_setting', 'magic', 'override')})
    report.update(step='S74', artifact_type='standalone decoded EG module',
                  # photo_safety_probe compares against source_path: S71 + declared S73 edits.
                  source_path=str(s72.S71[0].resolve()), source_sha256=b.sha(s71), base='S73 EG1630UF',
                  base_sha256=expected, sha256=b.sha(image), size=len(image),
                  changed_offsets=sorted(set(base_manifest['changed_offsets']) | set(s71_manifest['changed_offsets'])),
                  expected_tiles_3446=dict(count=4, first=928, middle=928, last=902, overlap=40),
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
