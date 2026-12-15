# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode S46-diag WD21B.BIN: registers, sensor mode records and the sensor serial
setting blocks (blob2 [0xc18faf34+0x18] + 0xae3c0 .. +0xd6be0).

Writes each request's block to <output dir>/blocks/req<N>_<offset>.bin and a
report with: values 3174/3728/1058/1242/... found as 16-bit big- or
little-endian words per block, and word-level differences between the 4K
blocks (request 5 stock +0xc4540, request 4/9 +0xbece0 used by S35+) and the
other blocks. Values are candidates, not proof of a register meaning.
"""
import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read_diag_s20 as r20

RECORD = r20.RECORD
REG_WORDS = 24 + 8 + 4
SENSOR_BLOCK = r20.SENSOR_BLOCK
BLOB_FIRST = 0xae3c0
BLOCKS = {'req0_2': (0xae3c0, 0x5860), 'req1': (0xb3c20, 0x5860), 'req3': (0xb9480, 0x5860),
          'req4_9': (0xbece0, 0x5860), 'req5_4k_stock': (0xc4540, 0x5860), 'req6_1080p': (0xc9da0, 0x5860),
          'req7': (0xcf600, 0x5860), 'req8': (0xd4e60, 0x1d80)}
KNOWN = {3174, 3728, 3176, 3712, 1058, 1242, 1864, 5600, 5568, 186, 190, 110, 28, 56, 3176 // 2, 3728 // 2}


def words(data, order):
    return struct.unpack(f'{order}{len(data)//2}H', data[:len(data)//2*2])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('log', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    raw = a.log.read_bytes()
    blob_at = RECORD + 4 * REG_WORDS + SENSOR_BLOCK
    blob = raw[blob_at:]
    if raw[:4] != b'WLD1' or len(blob) != 0xd6be0 - BLOB_FIRST:
        raise SystemExit(f'Unexpected S46 log: {len(raw)} bytes, blob {len(blob)}')
    regs = struct.unpack_from(f'<{REG_WORDS}I', raw, RECORD)
    out = a.output.parent / 'blocks'
    out.mkdir(parents=True, exist_ok=True)
    report = dict(file=str(a.log), bytes=len(raw),
                  tg=[hex(v) for v in regs[:24]], raw_block=[hex(v) for v in regs[24:32]], raw_810=[hex(v) for v in regs[32:]],
                  blob_all_ff=blob.count(0xff) == len(blob), blocks={})
    data = {}
    for name, (off, size) in BLOCKS.items():
        d = blob[off-BLOB_FIRST:off-BLOB_FIRST+size]
        data[name] = d
        (out / f'{name}_{off:#x}.bin').write_bytes(d)
        hits = {o: [(i*2, v) for i, v in enumerate(words(d, '>' if o == 'be' else '<')) if v in KNOWN] for o in ('be', 'le')}
        report['blocks'][name] = dict(offset=hex(off), size=size, nonzero=sum(1 for x in d if x), hits_be=hits['be'][:80], hits_le=hits['le'][:80])
    ref = data['req4_9']
    for name, d in data.items():
        if name == 'req4_9' or len(d) != len(ref):
            continue
        a_, b_ = words(ref, '>'), words(d, '>')
        diff = [(i*2, x, y) for i, (x, y) in enumerate(zip(a_, b_)) if x != y]
        report['blocks'][name]['diff_vs_req4_9_be'] = dict(count=len(diff), first=diff[:120])
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps({k: (v if k != 'blocks' else {n: (b['nonzero'], len(b['hits_be']), b.get('diff_vs_req4_9_be', {}).get('count'))
                                                     for n, b in v.items()}) for k, v in report.items()
                      if k in ('bytes', 'blob_all_ff', 'blocks')}, indent=1))


if __name__ == '__main__':
    main()
