# SPDX-License-Identifier: GPL-3.0-or-later
"""S126 = S122 with the 4K-record pyramid tables 0x113690e8 / 0x11369160 back to stock 1000 / 500.

One change, 10 halfwords, nothing else (geometry, hooks, stubs, central size table unchanged).

Why (S125 research + 2026-11-09 re-check, docs/research/S126-RU.md):
  - The quarter/eighth buffers 0x22/0x24 are written by the resizer's second channel
    (0x20069300, slots 0x87cb1400 = pool 0x22 base) with a geometry that has no register in
    that block and never changed with the live parameters; T2 output (+0x1a) is 4000 in every
    closing build, so the producer raster is 4000/4 x 567 (stride 4512) and 4000/8 x 284 (1504).
  - FUN_10125aa4 / FUN_10125dda build the CONSUMER descriptors from the tables:
    stride = ((W*36+7)>>3)+15 & ~15. Live dump S89 (2026-11-04): table width 992 -> command list
    0xc920b200 header stride 0x1170 instead of 0x11a0, i.e. unit 0x2020 reads with the declared stride.
  - S94..S122 declared 861/430 (T1/4, T1/8: z50_params.py used the T1 width). 4512 vs 3888 beats every
    4512/624 = 94/13 pyramid rows: 4 * 94/13 * 2160/2236 = 27.940003 coded rows. Camera S122:
    27.9407 (10 fits), archive DSC_0138 27.940-27.944, DSC_0137 (T1 3440) 27.940.
  - Archive fits (same method): T1 4000 + 1000 (S96 t1-75) 0.02-0.04 % (= floor);
    T1 4000 + 861 (S108 grid-sweep) 0.13-0.44 %; T1 3446 + 861 (S108, S122) 0.5-2.0 %.
    The table value decides whether the component exists; the unwritten right band 3446..3999
    (garbage pulled into view by the wrap) decides how strong it is.

Expected: same 3248x2160 file as S122, the 27.94-row grid gone. Residuals kept: LCD right band
while recording, PDAF residue 7.14 rows (~0.3 %). Not camera-verified.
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
import build_open_gate_s122 as s122  # noqa: E402

SOURCE = (b.ROOT/'output/open-gate-s122/EG1630VW.BIN',
          '0965c8fb51582e23751b6f3c5189348825a9bdc136aba55253a03d244e386d52')
OUT_NAME = 'EG1630VZ.BIN'
TABLE_22, TABLE_24 = 0x113690e8, 0x11369160
STOCK = ((TABLE_22, 1000), (TABLE_24, 500))
ROWS = 5


def pyramid_stride(width, bpp):
    """FUN_10125aa4 / FUN_10125dda line pitch."""
    return (((width*bpp + 7) >> 3) + 15) & ~15


def table_widths(image, table):
    return [struct.unpack_from('<H', image, table + 4*row - b.BASE)[0] for row in range(ROWS)]


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S122 (EG1630VW.BIN)')
    s122.check_recipe(source)
    edits = []
    for (table, stock), (_, baked) in zip(STOCK, s122.QUARTERS):
        if table_widths(source, table) != [baked]*ROWS:
            raise ValueError(f'{table:#x}: expected {baked} in all rows')
        for row in range(ROWS):
            at = table + 4*row
            edits.append(b.Edit(at - b.BASE, struct.pack('<H', baked), struct.pack('<H', stock),
                                f'4K record pyramid width {at:#x}: {baked} -> stock {stock}'))
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=SOURCE[1], base=b.BASE,
                                 capacity=len(source) - 2)
    if len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC')
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(source) - 2) if source[i] != image[i]}
    if not changed or not changed <= allowed:
        raise ValueError('Unexpected change')
    for table, stock in STOCK:
        if table_widths(image, table) != [stock]*ROWS:
            raise ValueError(f'{table:#x} not stock')
    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    reverted = {hex(b.BASE + i) for i in changed}
    report = dict(previous)
    report.update(patch)
    report.update(
        step='S126',
        base='S122 EG1630VW (3248x2160 square pixel, camera-proven file)',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        appended_bytes=0,
        width=s122.WIDTH,
        height=s122.HEIGHT,
        pasp=None,
        camera_verified=False,
        open_gate_verified=False,
        pyramid=dict(
            producer='resizer ch2 from T2 out 4000: quarter 1000x567 stride 4512, eighth 500x284 stride 1504',
            declared_before=dict(quarter=[861, 567, pyramid_stride(861, 36)], eighth=[430, 284, pyramid_stride(430, 24)]),
            declared_after=dict(quarter=[1000, 567, pyramid_stride(1000, 36)], eighth=[500, 284, pyramid_stride(500, 24)]),
            removed_beat_rows=[round(4*4512/(4512-3888)*2160/2236, 6), round(8*1504/(1504-1296)*2160/2236, 6)]),
        known_residuals=[
            'LCD right band while recording (IMP0 rect 3980 over unwritten columns 3446..3999)',
            'PDAF 12-row residue at 7.14 coded rows (~0.3 %)',
        ],
        open_items=[
            'Camera: 4K30/4K24 button record -> 3248x2160 file closes as on S122',
            'Camera: flat bright wall, precise fit: no 27.94-row peak (S122: 0.9-2.0 %)',
            'Camera: right edge of the file (last ~70 coded columns) without colour tint',
            'Camera: 1080p record and still photo unchanged',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        # Same convention as S122: every byte any step of the line touched (photo_safety_probe declares by it).
        changed_offsets=sorted(set(previous['changed_offsets']) | reverted),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s126'/OUT_NAME)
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
                          width=s122.WIDTH, height=s122.HEIGHT, pasp=None)))


if __name__ == '__main__':
    main()
