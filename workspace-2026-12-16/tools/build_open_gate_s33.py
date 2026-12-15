# SPDX-License-Identifier: GPL-3.0-or-later
"""S33: open-gate attempt on the working 4K pipeline (full sensor height, 4K line timing).

Hardware S32 (2026-10-31, reports/s32-camera-*): with S24's photo-LV sensor mode
the whole 1080p capture chain (sensor 0x11, statistics, 0x1b/0x1c/0x22/0x24)
runs at 30 writes/s, then everything stops together until record stop; the
movie keeps only ~5 new frames/s. The loss is at the encoder side, so S24's
1080p route (photo-LV readout into the 1080p encoder) is abandoned here.

Sensor-mode records dumped on the camera (reports/diag-s22-card.json): mode 21
is byte-identical to the 4K mode 13 (line timing 850, width 5600) except
halfword 11 (190 vs 186), 12 = rows (3728 vs 3174, full 3:2 height) and 20
(285 vs 7). Request -> column map 0x1011b8e6: request 5 (4K movie) -> columns
12/13, request 9 -> columns 20/21. Correction value 0x1011b69a is 0x5860 for
requests 0-7 and 9 and 0x1d80 only for 8, so mode 21 under request 5 gets the
same correction as under its native request 9 (the S23 failure was mode 19,
native request 8 / 0x1d80, run under request 6 / 0x5860).

S33 = hardware-verified S13 + byte table 0x119a9f2e columns 12/13 -> modes 20/21
in all three rows. 4K keeps its request, ISP/resizer/encoder configuration.
1080p, 120p and photo live view (columns 0..11) are untouched. Expected
outcomes: (a) works, 4K window shifted/cropped to the top 3174 rows, (b) 3:2
squeezed into 3840x2160, (c) lower frame rate / error / hang in 4K movie mode.
Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b

SOURCE = b.ROOT/'output/install-safe/EG1630SD.BIN'
SOURCE_SHA = 'b3cb6829f6d1b2f3236670922fffa1247a903ead44d0ce08c89856dc6cdeb894'
MODE_TABLE, ROW = 0x119a9f2e, 0x18
COLUMNS = {12: 20, 13: 21}
COLUMN_MAP = 0x1011b8e6          # request -> column (tbb), checked below
CORRECTION = 0x1011b69a


def check_firmware_facts(source):
    """Fail if the code this experiment relies on is not the S13/C2.60 code."""
    tbb = source[COLUMN_MAP+0x12-b.BASE:COLUMN_MAP+0x12+12-b.BASE]
    # tbb offsets: request 5 -> 0x1011b96a (columns 12/13), request 9 -> 0x1011b9a2 (20/21)
    if tbb != bytes.fromhex('0615262b323940474e555c62'):
        raise ValueError('Request->column jump table changed')
    # movw r3,#0x5860 (shared correction for requests 0-7 and 9)
    if source[CORRECTION+0x1a-b.BASE:CORRECTION+0x1e-b.BASE] != bytes.fromhex('45f66003'):
        raise ValueError('Correction constant 0x5860 not found where expected')


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S13 decoded EG')
    if source[MODE_TABLE-b.BASE:MODE_TABLE-b.BASE+3*ROW] != bytes(range(24)) * 3:
        raise ValueError('Sensor mode index table is not the stock identity table')
    check_firmware_facts(source)
    edits = []
    for row in range(3):
        for column, mode in COLUMNS.items():
            at = MODE_TABLE + row*ROW + column
            edits.append(b.Edit(at-b.BASE, bytes([column]), bytes([mode]),
                                f'Sensor mode table row {row}: column {column} -> mode {mode}'))
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2)
    restored = bytearray(image)
    for e in edits:
        restored[e.offset:e.offset+len(e.expected)] = e.expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    if bytes(restored) != source or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Reverse patch, size or CRC failed')
    allowed = {i for e in edits for i in range(e.offset, e.offset+len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S33', artifact_type='standalone decoded EG module',
                  source='S13 (hardware-verified normal recording)', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image),
                  sensor_mode_table={f'column {c}': f'mode {m}' for c, m in COLUMNS.items()},
                  changed_offsets=[hex(e.offset+b.BASE) for e in edits],
                  untouched='columns 0..11 (photo LV requests 0-4), 14..23 (1080p, 120p, request 8/9/10/11)',
                  correction_group='request 5 and native request 9 of mode 21 both 0x5860',
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False,
                  remaining_unknown=['frame period of mode 21 at 23.98/25/29.97p',
                                     'whether RAW size / ISP input follow the mode record (3728) or the request (3174)',
                                     'buffer 0x11 slot 0x11a8000 vs 3728-row RAW'])
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(args.source.read_bytes())
    report['source_path'] = str(args.source.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
