# SPDX-License-Identifier: GPL-3.0-or-later
"""S117 = S116 with the P4 journal ring moved out of kernel pool 0x1f.

Camera evidence (2026-11-08, S116 standing): manual 4K record froze on a
static frame with endless card writes. The kernel pool table (read live via
FEE2, reports/usb-captures/s116-pool-table.bin) shows pool 0x1f spans
0xd0258800..0xd045f200 (3 x 0xace00 slots = the quarter-scale 0x22/0x24
buffers the record pipeline itself allocates). The S115/S116 ring at
0xd03a0000 sits inside slot 1: journal writes corrupt the quarter buffers
and the buffers corrupt the journal - the thumbnail/finalize chain breaks,
which also retroactively explains the S73..S93 "finalization fails" class
(the whole lineage scratch 0xd0386000..0xd0397000 shares slot 1).

The area 0xd045f200..0xd1000000 is covered by no pool (185 MB free). The
ring moves to 0xd0800000, everything else is byte-identical to S116
(size-table bake included): this builder re-runs the S115 edit set with the
new RING, then applies the S116 size-table words on top.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_open_gate_s115 as s115
import build_open_gate_s116 as s116

NEW_RING = 0xd0800000


def build():
    s115.RING = NEW_RING            # journal_code reads it when emitting stubs
    image, report = s115.build()    # S115 edit set from S114-r1, new ring
    # S116 size-table bake on top of the rebuilt image
    source = image
    if b.sha(source) != report['sha256']:
        raise ValueError('rebuild mismatch')
    edits = []
    for at in s116.SIZE_ENTRIES:
        w, h = struct.unpack_from('<2H', source, at - b.BASE)
        if (w, h) != (3840, 2160):
            raise ValueError(f'Size entry at {at:#x}: {w}x{h}')
        edits.append(b.Edit(at - b.BASE, struct.pack('<2H', w, h),
                            struct.pack('<2H', s116.WIDTH, s116.HEIGHT),
                            f'size table {at:#x} {w} -> {s116.WIDTH}'))
    body = source[:-2]
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=b.sha(source),
                                 base=b.BASE, capacity=len(body))
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report.update(patch)
    # The chained apply_patch above stamps the INTERMEDIATE image hash into
    # source_sha256; the saved predecessor on disk is S116.
    s116_path, s116_sha = s116.SOURCE
    s116_bytes = s116_path.read_bytes()
    diff_vs_s116 = {i for i in range(len(image) - 2)
                    if image[i] != s116_bytes[i]}
    report.update(step='S117', base='S116 EG1630VN (S115 edit set, ring relocated)',
                  source_path=str(s116_path.resolve()), source_sha256=s116_sha,
                  sha256=b.sha(image), size=len(image),
                  p4_journal=dict(report['p4_journal'],
                                  ring=hex(NEW_RING),
                                  relocated_from=hex(0xd03a0000),
                                  reason='inside kernel pool 0x1f slot 1 (quarter '
                                         'buffers): journal <-> buffer corruption '
                                         'froze recording; pool table read live'),
                  changed_offsets=sorted(set(report['changed_offsets']) |
                                         {hex(b.BASE + i) for i in changed} |
                                         # the ring-constant bytes differ vs the SAVED
                                         # S116 artifact (emitted stubs live inside
                                         # its body); photo_safety diff-declares them
                                         {hex(b.BASE + i) for i in diff_vs_s116}))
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
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          ring=hex(NEW_RING))))


if __name__ == '__main__':
    main()
