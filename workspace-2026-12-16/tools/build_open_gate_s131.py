# SPDX-License-Identifier: GPL-3.0-or-later
"""S131 = S128 with the horizontal 5/3 filter stored the way Nikon stores short cycles (two cycles).

Camera, S128 (owner clips DSC_0155/0156, reports/s128-camera): 4K24 and 4K30 record with the 3780-row
window, the vertical 5/3 (T2) is clean, the 27.94 grid is absent, but the picture carries vertical
stripes: once per 24 T1-output columns (= 40 sensor columns = 20 same-colour inputs = TWO cycles of the
10-slot table) one single column is ~+11 % and the column 6 further is ~-11 % (14/128 = the edge tap of
the 4-tap phase). A filter-shape fault would repeat every cycle (12 columns) and would also show in T2,
which runs the same coefficients; a fault every second cycle is a sequencing fault of the T1 engine.

Every Nikon T1 record (Z50/Z30 here, Z6/Z7 in docs/AGENTS.md "T1 RULE") keeps the slot cycle
S = sum of taps >= 12 and >= a + 2, and reaches that by REPEATING the minimal cycle:
    step  minimal S   stored P / S
    4/1       8          2 / 16      (2 cycles)
    3/1       6          3 / 18      (3 cycles: 12 < a + 2 = 13)
    2/1       4          3 / 12      (3 cycles)
    3/2       3          4 / 12      (4 cycles)
    4/3       8          6 / 16      (2 cycles)   <- a 3-phase cycle doubled, exactly this case
    7/5      14          5 / 14
    13/12    13          6 / 13
The camera-proven 13/8 has S 13. S128's 5/3 was stored with its minimal cycle, P 3 / S 10: the only T1
record ever run below S 12 (and below a + 2 = 12). S131 stores the SAME taps and coefficients twice:
P 6, S 20, tail a 10 / 8 / S 20. The filter, the output width 3360, the block offset (a - 8 = 2) and
every other byte of S128 are unchanged; only the cycle length seen by the engine changes.
S95's "T1 8/5 comb" is not evidence against T1 steps: that build declared the pyramid 875/437 against
the real 1000/500 (the mismatch later proven to be the 27.94 grid, S126).

Hypothesis-grade: the engine rule is read off Nikon's tables and the stripe period, not off RTL.
Not camera-verified. If the stripes stay, fall back to S126.
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_open_gate_s62 as s62  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402

OUT_NAME = 'EG1630W3.BIN'
SOURCE = (b.ROOT/'output/open-gate-s128/EG1630W1.BIN',
          '04ea06115104c6d2604c9d51d6a8e61527c3be9aa61ff342b6b38fb628acb0de')
T1 = 0x1136d14c
T1_TABLE = 0x1136e4dc                       # pairs (pointer, count) of T1 records
BLOCKS = (0xd0, 0x120)
REPEAT = 2
MIN_SPAN = 12                               # smallest S in any Nikon T1 record


def parse_block(record, at):
    """(taps, coefficients) of one T1 block; phases must be contiguous and each sum to 128."""
    masks = [m for m in struct.unpack_from('<7I', record, at) if m]
    ends = [e for e in struct.unpack_from('<7I', record, at + 0x1c) if e]
    coef = record[at + 0x38:at + 0x50]
    taps, slot = [], 0
    for mask, end in zip(masks, ends):
        n = bin(mask).count('1')
        if mask != ((1 << n) - 1) << slot or end != 1 << (slot + n - 1) or sum(coef[slot:slot + n]) != 128:
            raise ValueError('T1 block is not a contiguous unit-gain cycle')
        taps.append(n)
        slot += n
    if len(masks) != len(ends) or any(coef[slot:]):
        raise ValueError('T1 block layout')
    return taps, list(coef[:slot])


def envelope(record):
    """(P, S, a): phases per block, slot cycle and tail a of a T1 record."""
    spans = []
    for at in BLOCKS:
        ends = [e for e in struct.unpack_from('<7I', record, at + 0x1c) if e]
        spans.append((len(ends), max(ends).bit_length()))
    if spans[0] != spans[1] or record[0x176] != spans[0][1] or record[0x175] != 8:
        raise ValueError('T1 tail does not describe its blocks')
    return spans[0][0], spans[0][1], record[0x174]


def stock_records(image):
    """Every distinct T1 record the firmware table points at (address, bytes)."""
    seen, out = set(), []
    pairs = struct.unpack_from('<34I', image, T1_TABLE - b.BASE)
    for p, n in zip(pairs[::2], pairs[1::2]):
        if not 0x11000000 <= p < 0x12000000 or n > 8:
            continue
        for k in range(n):
            at = p + k*0x178
            r = image[at - b.BASE:at - b.BASE + 0x178]
            if at not in seen and struct.unpack_from('<H', r, 0x170)[0]:
                seen.add(at)
                out.append((at, r))
    return out


def nikon_rule(image):
    """The rule S131 relies on, checked on the records of this very image (all but type 8 are stock)."""
    rows = []
    for at, r in stock_records(image):
        if at == T1:
            continue
        P, S, a = envelope(r)
        if S < MIN_SPAN or S < a + 2:
            raise ValueError(f'Nikon record {at:#x} breaks the rule: P {P} S {S} a {a}')
        rows.append((at, P, S, a))
    # Nikon's own doubling: the 4/3 record is the 3-phase cycle [3,2,3] stored twice.
    r43 = image[0x1136c87c - b.BASE:0x1136c87c - b.BASE + 0x178]
    for at in BLOCKS:
        taps, coef = parse_block(r43, at)
        half = len(taps)//2
        if len(taps) != 6 or taps[:half] != taps[half:] or coef[:len(coef)//2] != coef[len(coef)//2:]:
            raise ValueError('stock 4/3 is not a doubled 3-phase cycle')
        if s62.t1_block(taps[:half]*2, coef[:len(coef)//2]*2) != r43[at:at + 0x50]:
            raise ValueError('doubling does not reproduce the stock 4/3 block')
    return rows


def t1_record(old):
    P, S, a = envelope(old)
    if (P, S, a) != (3, 10, 10) or struct.unpack_from('<2H', old, 0x170) != (3360, 5600):
        raise ValueError('T1 type 8 is not the S128 5/3 record')
    new = bytearray(old)
    design = {}
    for name, at in zip(('block1', 'block2'), BLOCKS):
        taps, coef = parse_block(old, at)
        new[at:at + 0x50] = s62.t1_block(taps*REPEAT, coef*REPEAT)
        design[name] = dict(taps=taps*REPEAT, coefficients=coef*REPEAT)
    new[0x176] = S*REPEAT
    P2, S2, a2 = envelope(new)
    if (P2, S2, a2) != (P*REPEAT, S*REPEAT, a) or P2 > 7 or S2 > 24 or S2 < MIN_SPAN or S2 < a2 + 2:
        raise ValueError('doubled cycle leaves the T1 record limits')
    return bytes(new), dict(design, phases=P2, span=S2, tail=[a2, 8, S2], old=dict(phases=P, span=S))


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S128 (EG1630W1.BIN)')
    rule = nikon_rule(source)
    old = source[T1 - b.BASE:T1 - b.BASE + 0x178]
    new, design = t1_record(old)
    edits = [b.Edit(T1 - b.BASE + i, old[i:i + 1], new[i:i + 1], f'T1 type 8 two-cycle 5/3 +{i:#x}')
             for i in range(0x178) if old[i] != new[i]]
    image, patch, changed = s127.apply(source, SOURCE[1], edits)
    if len(image) != len(source):
        raise ValueError('size')
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    width = report['width']
    s127.check_width(image, width)
    report.update(patch)
    report.update(
        step='S131',
        base='S128 + T1 type 8 5/3 stored as two cycles (P 6, S 20)',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        appended_bytes=0,
        camera_verified=False,
        open_gate_verified=False,
        t1_two_cycle=dict(design, nikon_records=[dict(address=hex(at), phases=P, span=S, a=a) for at, P, S, a in rule],
                          rule=f'S >= {MIN_SPAN} and S >= a + 2 in every Nikon T1 record; S128 ran P 3 / S 10'),
        camera_basis='S128 DSC_0155/0156: records 4K24/4K30, T2 5/3 clean, stripes every 24 T1 columns',
        known_residuals=[
            'LCD right band while recording (unwritten buffer columns 3360..3999), not in the file',
            'PDAF 12-row residue near 6.95 and 8.28 coded rows, ~0.25 % (as S128 camera)',
        ],
        open_items=[
            'Camera: 4K24 and 4K30 on a flat wall -> no vertical stripes (tools/s128_pattern_scan.py)',
            'Camera: file 3216x2160 closes, frames live, 1080p and still photo unchanged',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s131'/OUT_NAME)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          t1=report['t1_two_cycle']['tail'], phases=report['t1_two_cycle']['phases'],
                          edits=len(report['edits']))))


if __name__ == '__main__':
    main()
