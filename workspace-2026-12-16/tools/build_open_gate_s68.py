# SPDX-License-Identifier: GPL-3.0-or-later
"""S68 / S68-diag: full chain = S62 (S61 coded 3328x2160 + horizontal 13/8, width 3446)
+ S66 T1 tail cycle 13 + S67 resizer output buffer (stride 5184, width 3446, size).

Hardware S67-diag (2026-11-02, reports/s67-diag-camera): every stage now runs 3446 wide
(0x20069208, 0x20069518, IMP0 0x20380048 = 3446x2268, stride 5184), ISP error bit 0x100 is
gone, but image processor IMP1 0x203c0000 is left completely unconfigured (stock and S66:
configured like IMP0, 4000x2268, 6 tiles) and the resizer stops after 8 lines. Hypothesis:
the configuration aborts at the final scale to the encoder size: with encoder 3840 (S63..S67
are S54-based) 3446 -> 3840 is an upscale. S62 had encoder/table 3328 (downscale 3446 -> 3329,
same factor as stock 3976 -> 3840) but lacked the tail and buffer fixes found later.
Variants:
  plain  S62 (EG1630TZ) + tail 13 + buffer edits
  diag   S67-diag (EG1630U8) + S61 width edits (build_open_gate_s59 'table': ISP/descriptor/
         encoder/service/mode table/central size table 3328)
Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_open_gate_s59 as s59
import build_open_gate_s62 as s62
import build_open_gate_s67 as s67
from video_profiles_lab import assemble
import struct

SOURCES = {'plain': (b.ROOT/'output/open-gate-s62/EG1630TZ.BIN',
                     'e42736006d984d8e2264c3857b0a0c31ad9d11976f355ee1e664efcc5405206d'),
           'diag': (b.ROOT/'output/diag-s67/EG1630U8.BIN',
                    '769d4e71be57d029d875df9402b7c48469f907f487afab06798ce2737e618357')}


def tail_and_buffer(source):
    at = s62.T1 + 0x176
    if source[at-b.BASE] != 14:
        raise ValueError('T1 tail is not 14')
    edits = [b.Edit(at-b.BASE, bytes([14]), bytes([13]), 'T1 type 8 tail cycle length 14 -> 13')]
    for site, (reg, old, new, note) in s67.SITES.items():
        stock = assemble(f'movw {reg},#{old}', site)
        if source[site-b.BASE:site-b.BASE+4] != stock:
            raise ValueError(f'Unexpected bytes at {site:#x}')
        edits.append(b.Edit(site-b.BASE, stock, assemble(f'movw {reg},#{new}', site), note))
    if struct.unpack_from('<I', source, s67.LITERAL-b.BASE)[0] != s67.OLD_SIZE:
        raise ValueError('frame size literal changed')
    edits.append(b.Edit(s67.LITERAL-b.BASE, struct.pack('<I', s67.OLD_SIZE),
                        struct.pack('<I', s67.STRIDE*s67.HEIGHT), 'frame size literal'))
    return edits


def build(source, variant):
    path, sha = SOURCES[variant]
    if b.sha(source) != sha or binascii.crc_hqx(source, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    edits = tail_and_buffer(source) if variant == 'plain' else s59.edits_for(source, 'table')
    image, report = b.apply_patch(source, edits, b'', expected_sha256=sha, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y]
    if not set(changed) <= allowed:
        raise ValueError('Unexpected binary difference')
    manifest = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    report.update(step='S68' if variant == 'plain' else 'S68-diag', variant=variant,
                  artifact_type='standalone decoded EG module', source=path.name, source_sha256=sha,
                  source_path=str(path.resolve()), sha256=b.sha(image), size=len(image),
                  changed_offsets=manifest.get('changed_offsets', []) + [hex(i+b.BASE) for i in changed],
                  frame=[3328, 2160], resizer_width=3446, camera_verified=False)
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
