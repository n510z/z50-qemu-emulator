# SPDX-License-Identifier: GPL-3.0-or-later
"""S35: S34 + 4K request uses the sensor setting block of mode 21's native request.

Hardware S34-diag (2026-10-31, reports/s34-diag-camera): TG runs mode 21
(0x20061238 = 0x00be0038, 0x2006123c = 3728, 0x2006127c = 285 = mode-21 field
[20]) but the RAW block keeps mode 13 geometry (0x20068508 = 0x00ba0038,
0x2006850c = 5600x3174, 0x20068814 = 0xba). S34's 0x1017fc28 change did not
reach it; the 4K field of view stayed identical to 1080p.

0x1011b69a picks a sensor setting block from the driver blob by request type
(tbb at 0x1011b6c0 = 09 0b 09 0f 11 13 15 17 19 11): request 4 and 9 ->
blob+0xbece0 (modes 10/11 and 20/21: 5600x3728, line timing 850), request 5
(4K) -> blob+0xc4540 (mode 13). S35 changes the request-5 tbb byte 0x13 -> 0x11
so 4K loads the 0xbece0 block that belongs to mode 21's native request 9 (same
0x5860 size). Request 5 itself and every other request-5 consumer (ISP, 4K
encoder) are unchanged; photo requests 0-4, 1080p 6, 7, 8, 9 untouched.
Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/open-gate-s34/EG1630T4.BIN'
SOURCE_SHA = 'acb5e8588186c3de36bef98d8d46fd949c9ef635a6450a3e9ae9ac4ab8b5d9c3'
TBB = 0x1011b6c0
STOCK_TBB = bytes.fromhex('090b090f111315171911')
REQUEST = 5
OLD, NEW = 0x13, 0x11   # -> 0x1011b6e6 (blob+0xc4540) becomes 0x1011b6e2 (blob+0xbece0)


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S34 decoded EG')
    if source[TBB-b.BASE:TBB-b.BASE+10] != STOCK_TBB:
        raise ValueError('Sensor setting block selector 0x1011b69a is not the expected C2.60 code')
    # The two targets must still load the offsets this experiment relies on.
    if source[0x1011b6e2-b.BASE:0x1011b6e4-b.BASE] != bytes.fromhex('6648') or \
       source[0x1011b6e6-b.BASE:0x1011b6e8-b.BASE] != bytes.fromhex('6648'):
        raise ValueError('Block offset loads changed')
    at = TBB + REQUEST
    edits = [b.Edit(at-b.BASE, bytes([OLD]), bytes([NEW]),
                    'Sensor setting block: request 5 (4K) -> blob+0xbece0 (request 9 / mode 21 block)')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA, base=b.BASE, capacity=len(source)-2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    if any(x != y and i != at-b.BASE for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S35', artifact_type='standalone decoded EG module', source='S34', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), changed_offsets=[hex(at)],
                  change='0x1011b6c0[5]: 0x13 -> 0x11 (request 5 uses blob+0xbece0 like requests 4 and 9)',
                  inherited='S34 (full size 5600x3728 types 4/8) + S33 (mode table 12/13 -> 20/21)',
                  camera_verified=False, open_gate_verified=False)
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
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
