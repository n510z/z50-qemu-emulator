# SPDX-License-Identifier: GPL-3.0-or-later
"""S62: S61 + horizontal resizer 13/8 -> undistorted 3:2 picture in a 3328x2160 frame.

Server research 2026-11-01: the horizontal 4K step is the T1 record type 8
(0x1136d14c, 0x178 bytes), written by 0x10115578(1, rec+0xd0) to 0x20069dd0..
0x20069e74: +0xd0 block-1 phase masks (7 words, bit i = coefficient slot i of the
phase), +0xec block-1 end markers (last slot of each phase), +0x108 block-1
coefficients (24 bytes, /128), +0x120/+0x13c/+0x158 the same for block 2,
+0x170 out W | in W (-> 0x20069e70), +0x174..0x176 tail (-> 0x20069e74).
Stock 5600 -> 4000 = 7/5 with EXACTLY the coefficients of the vertical T2 7/5
record, so the horizontal filter family equals the vertical one.

S54..S61 scale vertically 13/8 but horizontally 7/5 (anisotropic, pasp 56:65);
S60/S61 then cut 3328 columns out of a 3840-wide picture (camera: crop). S62
uses the camera-proven vertical 13/8 filter (4 phases, taken byte for byte from
the T2 record of the source) for the horizontal step too:
  T1 type 8   masks/ends/coefficients of both blocks from T2 type 8 taps/coefs,
              out W 4000 -> 3446 (5600 * 8/13 = 3446.2, never reads past 5600)
  T2 type 8   +0x1a resizer output width 4000 -> 3446
  ISP row 5   0x11e07e64 (in W, in H, offX/2, offY/2, crop W, crop H, out W, out H)
              (4000,2268,6,8,3976,2236,3976,2236) -> (3446,2268,0,8,3446,2236,3446,2236)
The last ISP scaler keeps the stock isotropic factor 3840/3976 = 2160/2236, so the
3446-wide crop becomes 3329 columns; encoder/table width 3328 (S61) takes them.
Picture = 3446*13/8 x 2236*13/8 = 5600 x 3633 sensor pixels, square pixels.
Risks: crop x offset 0 (stock 12 px margin) may show a few edge columns; any
other consumer still sized for 4000 columns (e.g. stride 0x20069a08 = 6000 is
larger and harmless if it is a stride). Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s61/EG1630TY.BIN'
SOURCE_SHA = 'ab38843ba29393cd97759e606f2829718aeb54c5617bfafe8d307e6ac48bd71e'
T1, T2, ROW5 = 0x1136d14c, 0x1136e0c8, 0x11e07e64
OUT_W, IN_W = 3446, 5600
ROW5_STOCK = (4000, 2268, 6, 8, 3976, 2236, 3976, 2236)
ROW5_NEW = (OUT_W, 2268, 0, 8, OUT_W, 2236, OUT_W, 2236)


def t2_blocks(t2):
    """Taps per phase and coefficients of the source T2 type 8 record (S54 13/8)."""
    P = t2[0x05]
    blocks = []
    for taps_at, coef_at, size in ((0x1c, 0x2c, 16), (0x44, 0x54, 24)):
        taps = list(t2[taps_at:taps_at+P])
        coef = list(t2[coef_at:coef_at+size])[:sum(taps)]
        blocks.append((taps, coef))
    return P, blocks


def t1_block(taps, coef):
    """7 mask words, 7 end-marker words, 24 coefficient bytes (contiguous slots)."""
    if len(taps) > 7 or sum(taps) > 24:
        raise ValueError('Filter does not fit a T1 block')
    masks, ends, slot = [], [], 0
    for n in taps:
        masks.append(((1 << n) - 1) << slot); ends.append(1 << (slot+n-1)); slot += n
    masks += [0]*(7-len(masks)); ends += [0]*(7-len(ends))
    return struct.pack('<7I', *masks) + struct.pack('<7I', *ends) + bytes(coef).ljust(24, b'\0')


def record_bytes(t1_old, t2_old):
    P, ((taps1, coef1), (taps2, coef2)) = t2_blocks(t2_old)
    for taps, coef in ((taps1, coef1), (taps2, coef2)):
        pos = 0
        for n in taps:
            if sum(coef[pos:pos+n]) != 128:
                raise ValueError('Source phase does not sum to 128')
            pos += n
    r = bytearray(t1_old)
    r[0xd0:0x120] = t1_block(taps1, coef1)
    r[0x120:0x170] = t1_block(taps2, coef2)
    struct.pack_into('<H', r, 0x170, OUT_W)
    return bytes(r), dict(phases=P, taps1=taps1, taps2=taps2, coef1=coef1, coef2=coef2)


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S61 decoded EG')
    t1 = source[T1-b.BASE:T1-b.BASE+0x178]
    t2 = source[T2-b.BASE:T2-b.BASE+0x94]
    if struct.unpack_from('<2H4B', t1, 0x170) != (4000, IN_W, 10, 8, 14, 0) or t1[0x108:0x10e] != bytes.fromhex('084533174425'):
        raise ValueError('T1 type 8 is not the stock 7/5 record')
    if t2[0x04:0x08] != bytes([1, 4, 0, 2]) or struct.unpack_from('<H', t2, 0x1a)[0] != 4000 or t2[0x7a] != 13 or t2[0x7e] != 8:
        raise ValueError('T2 type 8 is not the S54 13/8 record')
    if struct.unpack_from('<8I', source, ROW5-b.BASE) != ROW5_STOCK:
        raise ValueError('ISP stage row 5 is not the stock 4K row')
    new_t1, design = record_bytes(t1, t2)
    edits = [b.Edit(T1-b.BASE+i, t1[i:i+1], new_t1[i:i+1], f'T1 type 8 +{i:#x}') for i in range(0x178) if t1[i] != new_t1[i]]
    edits.append(b.Edit(T2+0x1a-b.BASE, struct.pack('<H', 4000), struct.pack('<H', OUT_W), 'T2 type 8 output width'))
    for k, (old, new) in enumerate(zip(ROW5_STOCK, ROW5_NEW)):
        if old != new:
            edits.append(b.Edit(ROW5+4*k-b.BASE, struct.pack('<I', old), struct.pack('<I', new), f'ISP row 5 word {k}'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = [i for i, (x, y) in enumerate(zip(source[:-2], image[:-2])) if x != y]
    if not set(changed) <= allowed:
        raise ValueError('Unexpected binary difference')
    report.update(step='S62', artifact_type='standalone decoded EG module', source='S61', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), changed_offsets=[hex(i+b.BASE) for i in changed],
                  change='T1 type 8 horizontal 13/8 (filter copied from T2 13/8), resizer/ISP width 3446, crop x 0',
                  design=design, frame=[3328, 2160], sensor_window=[OUT_W*13//8, 2236*13//8],
                  pasp=None, camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'design': report['design']}))


if __name__ == '__main__':
    main()
