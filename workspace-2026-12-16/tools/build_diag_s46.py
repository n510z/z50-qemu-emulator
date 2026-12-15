# SPDX-License-Identifier: GPL-3.0-or-later
"""S46-diag: S45's 4K chain + stop logger dumping the sensor serial setting blocks.

Hardware S45 (2026-10-31, reports/s45-camera): with the Z6 3/2 vertical filter
the whole ISP chain records 3728 rows, but input rows >= ~3174 are empty (pink
band): the sensor itself still reads the 16:9 band. Its readout window is set
by serial setting blocks in the sensor-driver data, not in EG:
0x1011b69a(msg) picks blob2 = [0xc18faf34 + 0x18] + offset by request byte
msg[0] (tbb 0x1011b6c0): 0/2 +0xae3c0, 1 +0xb3c20, 3 +0xb9480, 4/9 +0xbece0,
5 +0xc4540, 6 +0xc9da0, 7 +0xcf600 (0x5860 bytes each), 8 +0xd4e60 (0x1d80),
then 0x10120ab6 -> 0x100e485a sends it. Values are 16-bit big-endian.
S35 already maps 4K (request 5) to the request-4/9 block.

Log A:\\WD21B.BIN at 4K record stop (gate 'record'): S20 header/state, TG and
RAW registers, sensor request/cfg + 24 mode records (S22 layout), then the
whole blob2 range +0xae3c0 .. +0xd6be0 (0x28820 bytes). Decode:
tools/read_diag_s46.py. Base = S24 logger + S33/S34/S35/S37/S38/S40/S45 edits.
The large synchronous write may stall the camera for a while after stop.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_diag_s20 as s20
import build_diag_s36 as s36
import build_open_gate_s33 as s33
import build_open_gate_s34 as s34
import build_open_gate_s35 as s35
import build_open_gate_s37 as s37
import build_open_gate_s38 as s38
import build_open_gate_s40 as s40
import build_open_gate_s45 as s45
from video_profiles_lab import constant

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
RANGES = ((0x20061230, 24), (0x20068500, 8), (0x20068810, 4))
BLOB2_SLOT, BLOB_FIRST, BLOB_END = 0x18, 0xae3c0, 0xd4e60 + 0x1d80


def sensor_dump_with_blob(original=s20.sensor_dump):
    def dump():
        return original() + f'''
            {constant('r1', s20.SENSOR_CTX)}ldr r1,[r1,#{BLOB2_SLOT}];cbz r1,noblob;
            {constant('r2', BLOB_FIRST)}add r1,r2;ldr r0,[sp,#8];
            {constant('r2', BLOB_END - BLOB_FIRST)}add r3,sp,#0x60;{s20.call(s20.WRITE)}
            noblob:'''
    return dump


def build(source, z6):
    if b.sha(source) != s20.S24_SHA:
        raise ValueError('Requires exact saved S24 EG')
    if source[s35.TBB-b.BASE:s35.TBB-b.BASE+10] != s35.STOCK_TBB:
        raise ValueError('0x1011b6c0 tbb changed')
    if source[s36.HOOK-b.BASE:s36.HOOK-b.BASE+8] != s36.HOOK_PROLOGUE:
        raise ValueError('0x101159d8 prologue changed')
    s33.check_firmware_facts(source)
    saved = s20.sensor_dump
    s20.sensor_dump = sensor_dump_with_blob(saved)
    try:
        raw, report = s20.build(source, 'record', RANGES, True, False)
    finally:
        s20.sensor_dump = saved
    at = b.BASE + len(raw) - 2
    at = (at + 3) & ~3
    append = bytes(at - (b.BASE + len(raw) - 2)) + s37.trampoline(at)
    append = append.ljust((len(append)+3) & ~3, b'\0')
    edits = [b.Edit(s33.MODE_TABLE+row*s33.ROW+column-b.BASE, bytes([column]), bytes([mode]),
                    f'S33 sensor mode table row {row}: column {column} -> mode {mode}')
             for row in range(3) for column, mode in s33.COLUMNS.items()]
    edits.append(b.Edit(s34.SITE-b.BASE, s34.OLD, s34.NEW, 'S34: 4K types 4/8 full size -> 5600x3728'))
    edits.append(b.Edit(s35.TBB+s35.REQUEST-b.BASE, bytes([s35.OLD]), bytes([s35.NEW]), 'S35 request 5 block'))
    edits.append(b.Edit(s36.HOOK-b.BASE, s36.HOOK_PROLOGUE,
                        bytes.fromhex('dff800f0') + (at | 1).to_bytes(4, 'little'), 'S37 RAW-window hook'))
    edits += [b.Edit(s38.TABLE+r*s38.RECORD+4-b.BASE, s38.OLD_H.to_bytes(2, 'little'), s38.NEW_H.to_bytes(2, 'little'),
                     f'S38 record {r} height 3728') for r in s38.RECORDS]
    edits += [b.Edit(a-b.BASE, s40.OLD_H.to_bytes(2, 'little'), s40.NEW_H.to_bytes(2, 'little'), f'S40 {k}')
              for k, a in s40.SITES.items()]
    edits += [b.Edit(s45.Z50_REC+lo-b.BASE, raw[s45.Z50_REC+lo-b.BASE:s45.Z50_REC+hi-b.BASE],
                     z6[s45.Z6_REC+lo-b.BASE:s45.Z6_REC+hi-b.BASE], f'S45 T2 type 8 +{lo:#x}..{hi:#x} <- Z6')
              for lo, hi in s45.RANGES]
    image, patch = b.apply_patch(raw, edits, append, expected_sha256=b.sha(raw), base=b.BASE,
                                 capacity=len(raw)-2+len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(raw[:-2], image[:len(raw)-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S46-diag', sha256=b.sha(image), size=len(image), camera_verified=False,
                  logger_base_sha256=b.sha(raw), hook_trampoline=hex(at), hook_patch=patch,
                  changed_offsets=[hex(i+b.BASE) for i, (x, y) in enumerate(zip(raw[:-2], image[:len(raw)-2])) if x != y],
                  register_ranges=[[hex(a), n] for a, n in RANGES], sensor_dump=True,
                  blob2=dict(slot=hex(s20.SENSOR_CTX + BLOB2_SLOT), first=hex(BLOB_FIRST), bytes=BLOB_END - BLOB_FIRST),
                  log_file='A:\\WD21B.BIN (4K record stop)',
                  question='which serial setting-block values set the sensor vertical window (3174 vs 3728)')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--z6', type=Path, default=s45.Z6)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Saved artifacts are immutable')
    z6 = a.z6.read_bytes()
    if b.sha(z6) != s45.Z6_SHA:
        p.error('Z6 EG hash mismatch')
    image, report = build(a.source.read_bytes(), z6); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
