# SPDX-License-Identifier: GPL-3.0-or-later
"""S118 = S117 + the two width couplings the S115 bake missed.

Camera evidence (2026-11-08, S117 standing, reports/usb-captures/
20261108-072827-s117-4k30-hang): the record freeze is the S75-class dual-IMP
job failure. While 'hung' the pipeline is alive (P4 ring: the output-descriptor
builder retries forever at ~1.6 Hz), T1/T2/stage/IMP0 all carry the baked 3248
plan (T1 5278/3248, stage 3248x2268, IMP0 0xcb008dc, 4 tiles 896/896/800,
resizer full frames line_cnt 2268), the dual decision is taken (afec=1) - but
IMP1 is NEVER configured (size 0) and D0A4 degrades to 0x400 after stop.

Root cause: the working FEE5 arm (z50_params.parameter_set) applies NINE
override families; S115 baked seven. The two missing ones are width couplings
of the IMP side, both read live in the hang dumps at their STOCK 4000 values:
  1. IMP output rectangle +0x40c = 0x0f8c000a (x=10, w=3980 = 4000-20) on a
     3248-wide IMP0 -> the window extends 742 px past the frame; the right IMP
     of the dual pair gets an out-of-range region and its configuration aborts.
     Source: geometry rows {w:3980, h:2240} at 0x11369494 (5 identical row
     copies; x=10/y=14 rows at 0x113694a8 stay). The arm replaces the word on
     the way to the register (S88 hook); the bake edits the table halfwords:
     3980 -> 3228 (= 3248-20) in all five rows.
  2. unit 0x2020 record (table 0x11304ec8 index 2 = 0x11304f00, reader
     FUN_100bb344 field +0x18): width stays 4000 (live S86 camera evidence:
     reg 0x20202048 = 4000 at resizer width 3440) with three 0x2249 words.
     The arm writes width=bw and round(0x3000*bw/5600)=7127 (0x1bd7) into
     +8/+0xc/+0x10; the bake sets 3248 / 7127x3.

Everything else is byte-identical to S117 (EG1630VO). The FEE5 live arm on
S117 with --width 3248 supplies exactly these values (rect (3248-20)<<16|10),
so the standing camera can prove the fix before this build is flashed.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b

SOURCE = (b.ROOT/'output/open-gate-s117/EG1630VO.BIN',
          'a82f29840746b4911cc37463fcaacb985e3dd22bd9c02d1f927e98fc58a094d0')
WIDTH = 3248
RECT_ROWS = (0x11369494, 0x11369498, 0x1136949c, 0x113694a0, 0x113694a4)
STOCK_RECT_W, NEW_RECT_W = 3980, WIDTH - 20          # x=10 rows (0x113694a8..) stay
UNIT_RECORD, UNIT_WIDTH_OFF, UNIT_SCALE_OFFS = 0x11304f00, 0x18, (8, 0xc, 0x10)
STOCK_UNIT_W, STOCK_UNIT_SCALE = 4000, 0x2249
NEW_UNIT_SCALE = round(0x3000*WIDTH/5600)            # 7127 = 0x1bd7 (arm formula)


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S117')
    edits = []
    for at in RECT_ROWS:
        w, h = struct.unpack_from('<2H', source, at-b.BASE)
        if (w, h) != (STOCK_RECT_W, 2240):
            raise ValueError(f'Rect row at {at:#x}: {w}x{h} != {STOCK_RECT_W}x2240')
        edits.append(b.Edit(at-b.BASE, struct.pack('<2H', w, h),
                            struct.pack('<2H', NEW_RECT_W, h),
                            f'IMP rect row {at:#x} w {w} -> {NEW_RECT_W}'))
    rec = source[UNIT_RECORD-b.BASE:UNIT_RECORD-b.BASE+0x1c]
    if struct.unpack_from('<H', rec, UNIT_WIDTH_OFF)[0] != STOCK_UNIT_W:
        raise ValueError('Unit record width is not stock 4000')
    for off in UNIT_SCALE_OFFS:
        if struct.unpack_from('<I', rec, off)[0] != STOCK_UNIT_SCALE:
            raise ValueError(f'Unit scale word at +{off:#x} is not stock {STOCK_UNIT_SCALE:#x}')
    edits.append(b.Edit(UNIT_RECORD-b.BASE+UNIT_WIDTH_OFF,
                        struct.pack('<H', STOCK_UNIT_W), struct.pack('<H', WIDTH),
                        f'unit 0x2020 width {STOCK_UNIT_W} -> {WIDTH}'))
    for off in UNIT_SCALE_OFFS:
        edits.append(b.Edit(UNIT_RECORD-b.BASE+off,
                            struct.pack('<I', STOCK_UNIT_SCALE), struct.pack('<I', NEW_UNIT_SCALE),
                            f'unit 0x2020 +{off:#x} {STOCK_UNIT_SCALE:#x} -> {NEW_UNIT_SCALE:#x}'))
    body = source[:-2]
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=b.sha(source),
                                 base=b.BASE, capacity=len(body))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed <= allowed or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(step='S118', base='S117 EG1630VO', source_path=str(SOURCE[0].resolve()),
                  source_sha256=SOURCE[1], base_sha256=SOURCE[1], sha256=b.sha(image),
                  size=len(image), camera_verified=False, open_gate_verified=False,
                  imp_rect=dict(rows=[hex(a) for a in RECT_ROWS], stock_w=STOCK_RECT_W,
                                width=NEW_RECT_W, x=10,
                                evidence='S117 hang dump: IMP0 +0x40c = 0x0f8c000a '
                                         '(x10 w3980) with IMP0 size 3248; IMP1 never '
                                         'configured; descriptor builder retries 1.6 Hz'),
                  unit_2020=dict(record=hex(UNIT_RECORD), width=WIDTH,
                                 scale_words=NEW_UNIT_SCALE,
                                 evidence='live S86: 0x20202048 = 4000 at resizer 3440; '
                                          'arm formula round(0x3000*W/5600)'),
                  open_items=['S118 camera acceptance: record must finalize (button), '
                              'wall FFT (grid gone), P4 playback journal'],
                  changed_offsets=sorted(set(previous['changed_offsets']) |
                                         {hex(b.BASE+i) for i in changed}))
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
        f.write(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          rect_w=NEW_RECT_W, unit_scale=NEW_UNIT_SCALE)))


if __name__ == '__main__':
    main()
