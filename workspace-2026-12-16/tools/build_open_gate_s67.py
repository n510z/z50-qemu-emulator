# SPDX-License-Identifier: GPL-3.0-or-later
"""S67 / S67-diag: S66 + the hard-coded 4K resizer output buffer (stride/width/frame size).

Hardware S66-diag (2026-11-02, reports/s66-diag-camera): with the T1 tail fixed the resizer
no longer resets; it outputs 8 lines (0x20069548 = 8, DMA 0x20069a78 -> 0x82809b00) and
stalls, ISP status 0x20068210 bit 0x100. The following stage still runs 4000 wide:
0x20069208 = 4000, 0x20069518 = 4000 << 16, stride 0x20069a08 = 6000, frame size 0x2006953c
(0xcfa440 = 6000*2268 in working logs, 0 in S66). Their source is 0x101244aa (descriptor:
+2 stride, +4 W, +6 H) via 0x10124616, with the 4K-record branch ([0x491]==2) hard-coded:
  0x101245da movw r2,#6000 (stride), 0x101245de movw r1,#4000 (width), 0x101245e2 #2268;
and 0x1012464a returns the frame size from literal 0x101247ac = 0x00cfa440 (single reader).
Other branches compute stride = (W*3/2 + 15) & ~15. For W 3446: stride 5184, size
5184*2268 = 0xb36700 (pool slot minimum 0x11a8000 in 0x10124746 stays).
Variants: plain = S66 (EG1630U5) + 3 edits; diag = S66-diag (EG1630U6) + 3 edits.
Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
from video_profiles_lab import assemble

WIDTH, STRIDE, HEIGHT = 3446, 5184, 2268
SITES = {0x101245da: ('r2', 6000, STRIDE, 'resizer output stride'),
         0x101245de: ('r1', 4000, WIDTH, 'resizer output width')}
LITERAL, OLD_SIZE = 0x101247ac, 6000*2268
SOURCES = {'plain': (b.ROOT/'output/open-gate-s66/EG1630U5.BIN',
                     '0c987a9da3aec5464112e1df828cfc81f918177bc0d2949998efed7f1ddc9f7f'),
           'diag': (b.ROOT/'output/diag-s66/EG1630U6.BIN',
                    'f4c007c5f71e69c5108a484ff75bedad39489095eb010ffb2bca5fdb37dfff59')}


def build(source, variant):
    path, sha = SOURCES[variant]
    if b.sha(source) != sha or binascii.crc_hqx(source, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    edits = []
    for at, (reg, old, new, note) in SITES.items():
        stock = assemble(f'movw {reg},#{old}', at)
        if source[at-b.BASE:at-b.BASE+len(stock)] != stock:
            raise ValueError(f'Unexpected bytes at {at:#x}')
        edits.append(b.Edit(at-b.BASE, stock, assemble(f'movw {reg},#{new}', at), note))
    if source[0x101245e2-b.BASE:0x101245e6-b.BASE] != assemble(f'movw r0,#{HEIGHT}', 0x101245e2):
        raise ValueError('4K height movw not found')
    if struct.unpack_from('<I', source, LITERAL-b.BASE)[0] != OLD_SIZE:
        raise ValueError('frame size literal changed')
    edits.append(b.Edit(LITERAL-b.BASE, struct.pack('<I', OLD_SIZE), struct.pack('<I', STRIDE*HEIGHT), 'frame size literal'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=sha, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y]
    if not set(changed) <= allowed:
        raise ValueError('Unexpected binary difference')
    manifest = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    report.update(step='S67' if variant == 'plain' else 'S67-diag', variant=variant,
                  artifact_type='standalone decoded EG module', source=path.name, source_sha256=sha,
                  source_path=str(path.resolve()), sha256=b.sha(image), size=len(image),
                  changed_offsets=manifest.get('changed_offsets', []) + [hex(i+b.BASE) for i in changed],
                  buffer=dict(width=WIDTH, stride=STRIDE, height=HEIGHT, frame_bytes=STRIDE*HEIGHT),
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
