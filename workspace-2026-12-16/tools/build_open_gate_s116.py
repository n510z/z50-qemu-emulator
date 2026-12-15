# SPDX-License-Identifier: GPL-3.0-or-later
"""S116 = S115 + the two size-table words that S115 missed.

Camera evidence (2026-11-08, S115 standing): record-path geometry was fully
correct (T1 5278/3248, b=826 accepted, stage 3248x2268, encoder 0x8CB0 =
3248x2160, resizer full frames), but the central size-table readers via
0x101e6118/0x101e6122 still got the STOCK 3840x2160 rows (S115 baked the
stub defaults but not the table). Result: the ISP/IMP configuration side ran
3840-class against a 3248 chain -> single-IMP decision (afec=0, IMP1 never
configured) -> half-processed frames (green screen/artifacts). Arming ONLY
the size entry (PRM1 flag 4, 3248x2160) removed the artifacts on camera.

Fix: bake both size-table entries (0x1136b1b4, 0x1136b1c0) to 3248. This is
exactly what the S61 lineage did for 3328 and what the live arm supplied to
the s84_size hooks during the working S108 test. Everything else is byte
identical to S115 (EG1630VM, 8858a7f2...).
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b

SOURCE = (b.ROOT/'output/open-gate-s115/EG1630VM.BIN',
          '8858a7f234706eba8f129ca2087d41a20a2b45aa409729b7944e613858e50da0')
WIDTH, HEIGHT = 3248, 2160
SIZE_ENTRIES = (0x1136b1b4, 0x1136b1c0)   # {u16 W, u16 H} rows, stock 3840x2160


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S115')
    edits = []
    for at in SIZE_ENTRIES:
        w, h = struct.unpack_from('<2H', source, at-b.BASE)
        if (w, h) != (3840, 2160):
            raise ValueError(f'Size entry at {at:#x}: {w}x{h} != stock 3840x2160')
        edits.append(b.Edit(at-b.BASE, struct.pack('<2H', w, h),
                            struct.pack('<2H', WIDTH, HEIGHT),
                            f'size table {at:#x} {w} -> {WIDTH}'))
    body = source[:-2]
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=b.sha(source),
                                 base=b.BASE, capacity=len(body))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed <= allowed or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(step='S116', base='S115 EG1630VM', source_path=str(SOURCE[0].resolve()),
                  source_sha256=SOURCE[1], base_sha256=SOURCE[1], sha256=b.sha(image),
                  size=len(image), camera_verified=False, open_gate_verified=False,
                  size_table=dict(entries=[hex(a) for a in SIZE_ENTRIES],
                                  width=WIDTH, height=HEIGHT,
                                  evidence='S115 camera: size-only arm removed artifacts; '
                                           'afec=0/IMP1=0 diagnosed without it'),
                  open_items=['S116 camera acceptance (record finalize + artifacts + wall FFT)',
                              'P4 playback journal read',
                              'P3 residual 7.14/8.27'],
                  changed_offsets=sorted(set(previous['changed_offsets']) |
                                         {hex(b.BASE+i) for i in changed}))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()):
        p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image))))


if __name__ == '__main__':
    main()
