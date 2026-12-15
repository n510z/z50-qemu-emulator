# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake-completeness contract for open-gate builders (S119+ split-stage rule).

Camera hardware laws (S89..S94, grid-sweep, S114-r1, S117/S118, s118-live-fix):
  1. T2 stage output width (+0x1a -> 0x20069e7c) MUST stay 4000 (b=492): any
     T2 +0x1a != 4000 (3968, 3446, 3248) suppresses ISP per-frame status bit 6
     (0x40), causing unbounded frames_in_flight and record/stop hang.
  2. All T2-coupled consumers MUST stay on the coherent 4000/3840 stage:
     buffer stub 6000/4000, frame literal 6000*2268 (0xcfa440), ISP row 5 >= 3976,
     IMP rect rows 3980 @ x=10, unit 0x2020 width 4000 (scales 0x2249), and
     central size table 0x1136b1b4/b1c0 = 3840x2160 (4K stop-thumbnail path).
  3. Open-gate 3:2 horizontal geometry runs via split-stage: T1 area 8 record
     out=3446, in=5600, 13/8, tail=13, quarter tables 861/430, while H.264
     mode rows (0x106459cc rows 1..4) and the 7 movie width stubs carry `width`
     (3248 in S114-r1/S119, 3280 in S94/S108).
  4. Optional --playback check verifies the 5 movie-player 0x104f width sites
     (0x104f165e, 0x104f20d8, 0x104f232a, 0x104f252e, 0x104f29b0) accept `width`.

  python tools/check_bake_coverage.py output/open-gate-s119/EG1630VQ.BIN 3248 --playback
"""
import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b  # noqa: E402

T1, T2 = 0x1136d14c, 0x1136e0c8
SIZE_ENTRIES = (0x1136b1b4, 0x1136b1c0)
STUB_STRIDE, STUB_WIDTH = 0x11e147c2, 0x11e147c6
FRAME_LITERAL = 0x101247ac
ROW5 = 0x11e07e64
QUARTERS = (0x113690e8, 0x11369160)
RECT_ROWS = (0x11369494, 0x11369498, 0x1136949c, 0x113694a0, 0x113694a4)
RECT_X = 0x113694a8
UNIT, UNIT_W, UNIT_SCALES = 0x11304f00, 0x18, (8, 0xc, 0x10)
MODE_TABLE, MODE_ROW_STRIDE, ROWS_4K = 0x106459cc, 28, (1, 2, 3, 4)
PLAYBACK_SITES = (0x104f165e, 0x104f20d8, 0x104f232a, 0x104f252e, 0x104f29b0)


def check(image, width, playback=False):
    stage_w, stage_stride, stage_b, stage_scale = 4000, 6000, 492, 0x2249
    t1_out, t1_in = 3446, 5600
    rows = []

    def row(family, ok, detail):
        rows.append(dict(family=family, ok=bool(ok), detail=detail))

    h = lambda at: struct.unpack_from('<H', image, at-b.BASE)[0]
    w32 = lambda at: struct.unpack_from('<I', image, at-b.BASE)[0]
    row('t1_out', h(T1+0x170) == t1_out, f'{h(T1+0x170)} want {t1_out}')
    row('t1_in', h(T1+0x172) == t1_in, f'{h(T1+0x172)} want {t1_in}')
    row('t1_tail', image[T1+0x176-b.BASE] == 13, f'{image[T1+0x176-b.BASE]} want 13')
    row('t2_out_4000_bit6', h(T2+0x1a) == stage_w,
        f'{h(T2+0x1a)} want {stage_w} (ISP bit 6 contract)')
    row('t2_b', h(T2+0x7c) == stage_b, f'{h(T2+0x7c)} want {stage_b}')
    for at in SIZE_ENTRIES:
        got = struct.unpack_from('<2H', image, at-b.BASE)
        row(f'size_{at:#x}', got == (3840, 2160), f'{got} want (3840, 2160)')
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

    def ins_imm(at):
        ins = next(cs.disasm(image[at-b.BASE:at-b.BASE+4], at))
        return int(ins.op_str.split('#')[1], 0) if '#' in ins.op_str else None

    row('stub_stride', ins_imm(STUB_STRIDE) == stage_stride,
        f'{ins_imm(STUB_STRIDE)} want {stage_stride}')
    row('stub_width', ins_imm(STUB_WIDTH) == stage_w,
        f'{ins_imm(STUB_WIDTH)} want {stage_w}')
    row('frame_literal', w32(FRAME_LITERAL) == stage_stride*2268,
        f'{w32(FRAME_LITERAL):#x} want {stage_stride*2268:#x}')
    for off in (0, 0x10, 0x18):
        row(f'row5_{off:#x}', h(ROW5+off) >= 3976, f'{h(ROW5+off)} want >= 3976')
    row('quarter_w4', all(h(QUARTERS[0]+4*r) == t1_out//4 for r in range(5)),
        f'want {t1_out//4}')
    row('quarter_w8', all(h(QUARTERS[1]+4*r) == t1_out//8 for r in range(5)),
        f'want {t1_out//8}')
    row('rect_rows', all(h(at) == stage_w-20 for at in RECT_ROWS),
        f'{[h(a) for a in RECT_ROWS]} want {stage_w-20}')
    row('rect_x', h(RECT_X) == 10, f'{h(RECT_X)} want 10')
    row('unit_w', h(UNIT+UNIT_W) == stage_w, f'{h(UNIT+UNIT_W)} want {stage_w}')
    row('unit_scales', all(w32(UNIT+o) == stage_scale for o in UNIT_SCALES),
        f'{[hex(w32(UNIT+o)) for o in UNIT_SCALES]} want {stage_scale:#x}')
    mode_ws = [h(MODE_TABLE + r*MODE_ROW_STRIDE) for r in ROWS_4K]
    row('mode_rows_4k', all(w == width for w in mode_ws), f'{mode_ws} want {width}')
    if playback:
        pb = [ins_imm(at) for at in PLAYBACK_SITES]
        row('playback_0x104f', all(v == width for v in pb), f'{pb} want {width}')
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=Path)
    p.add_argument('width', type=int)
    p.add_argument('--playback', action='store_true')
    p.add_argument('--json', action='store_true')
    a = p.parse_args()
    rows = check(a.image.read_bytes(), a.width, playback=a.playback)
    if a.json:
        print(json.dumps(rows, indent=1))
    else:
        for r in rows:
            print(('OK  ' if r['ok'] else 'MISS') + ' ' + r['family'] +
                  ('  ' + r['detail'] if r['detail'] else ''))
    misses = [r for r in rows if not r['ok']]
    print(f'{len(rows)-len(misses)}/{len(rows)} families baked')
    return 1 if misses else 0


if __name__ == '__main__':
    raise SystemExit(main())
