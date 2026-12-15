# SPDX-License-Identifier: GPL-3.0-or-later
"""S130 = full-sensor square-pixel open gate 3248x2160, no comb, no LCD band, no post-resize.

docs/research/S130-TZ-RU.md. Camera basis (reports/s128-camera): S128 records 4K24+4K30 with the
3780-row window [K]; its vertical T2 5/3 is clean [K] but its horizontal T1 5/3 combs (vertical
stripes, 23 file columns = 24 T1-out columns) [K]. With the stock isotropic final scaler a square
pixel forces T1_step == T2_step == 5/3, i.e. forces the combing filter. So S130 makes the FINAL
SCALER anisotropic (preserve_aspect 0) and keeps T1 at the camera-proven stock 7/5:

  sensor window 2/3780 (S128) -> T1 stock 7/5 -> 4000 columns (whole buffer written: no LCD band)
  -> T2 5/3 (S128, clean vertically) -> 4000x2268 -> pyramid stock 1000/500 (no 27.94 grid)
  -> IMP (rect law untouched) -> ISP row 5 (4000,2268, offX 0, offY 14, crop 4000x2236)
  -> final scaler src (4000,2236) origin (0,14) -> dst (3248,2160) aspect 0
  -> encoder 3248 (= S126 coded width, 16*203).

Sensor per file pixel: h = 7/5*4000/3248 = 1.724138, v = 5/3*2236/2160 = 1.725309 (0.068 % apart:
square in-file, no post-resize). Coverage: columns 0..5600 = 100.0 %; rows 25.3..3752 of the native
4K window 26..3754 = 99.96 %; the OB rows 2..26 / 3754..3782 stay outside the crop (no dark edges).

Only new code = three gated hooks on the final-scaler destination (central size table NOT touched,
S116/S121 lesson): H1 0x101271f8 and H2 0x10122ec0 replace the accessor result with a private
(3248,2160) pair when size_code==2 and sensor request==5 (4K movie); H3 0x1012a3c0 forces
ctx+0x914 (preserve_aspect) to 0 only when the job's dst width is 3248 (self-gating). Wiring proven
natively by tools/s125_scaler_probe.py: ctx+0x8f8 source rect, ctx+0x900 encoder-descriptor rect
(dst w at +0xa), ctx+0x914 aspect; coefficients FUN_10127c8e, RAM copy 0xc18b6630.
Everything else is a proven recipe: window/TG/RAW/heights and T2 5/3 from S128, T1 stock 7/5 bytes
from S61, row 5 baked edit path from S62, coded width 3248 already S126's.
Not camera-verified. Fall back to S126 if 4K stalls.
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
import build_open_gate_s53 as s53  # noqa: E402
import build_open_gate_s84 as s84  # noqa: E402
import build_open_gate_s126 as s126  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402
import build_open_gate_s128 as s128  # noqa: E402
import build_usb_debug_s69 as dbg  # noqa: E402
from video_profiles_lab import assemble, constant  # noqa: E402

OUT_NAME = 'EG1630W2.BIN'
SOURCE = (b.ROOT/'output/open-gate-s126/EG1630VZ.BIN',
          'ac5ba1bb6cda119440c46f893ba6e7ad4def029bf90f5cd442d3a8430c774d05')
STOCK_T1_SRC = (b.ROOT/'output/open-gate-s61/EG1630TY.BIN',
                'ab38843ba29393cd97759e606f2829718aeb54c5617bfafe8d307e6ac48bd71e')
WIDTH, HEIGHT = 3248, 2160
OLD_ROWS, ROWS = 3728, 3780
OLD_START, START = 26, 2
NUM, DEN = 5, 3
T1, T2, ROW5 = 0x1136d14c, 0x1136e0c8, 0x11e07e64
T1_OUT = 4000
ROW5_STOCK = (4000, 2268, 6, 8, 3976, 2236, 3976, 2236)
ROW5_NEW = (4000, 2268, 0, 7, 4000, 2236, 4000, 2236)
HEIGHT_SITES = {'T1 type 4 input height': 0x1136cce4, 'T2 type 4 input height': 0x1136df0c + 22}
ACCESSOR = 0x101e6118
SENSOR_REQUEST, REQUEST_4K = 0xc18fae0c, 5
H1, H1_LEN, H1_RESUME = 0x101271f8, 10, 0x10127202
H2, H2_LEN, H2_RESUME = 0x10122ec0, 8, 0x10122ec8
H3, H3_LEN, H3_RESUME = 0x1012a3c0, 12, 0x1012a3ca


def size_gate(reg):
    return f'''
        cmp {reg}, #2;
        bne out;
        {constant('r2', SENSOR_REQUEST)}
        ldrb r2, [r2];
        cmp r2, #{REQUEST_4K};
        bne out;
    '''


def h1_stub(at, pair):
    return assemble(f'''
        push {{lr}};
        mov r3, r0;
        bl #{ACCESSOR};
        {size_gate('r3')}
        {constant('r0', pair)}
        out:
        ldrh r1, [r0];
        strh r1, [r4, #0x22];
        pop {{lr}};
        {constant('r12', H1_RESUME | 1)}
        bx r12;
    ''', at)


def h2_stub(at, pair):
    return assemble(f'''
        push {{lr}};
        mov r3, r0;
        bl #{ACCESSOR};
        {size_gate('r3')}
        {constant('r0', pair)}
        out:
        mov r1, r0;
        movs r0, #1;
        pop {{lr}};
        {constant('r12', H2_RESUME | 1)}
        bx r12;
    ''', at)


def h3_stub(at):
    return assemble(f'''
        ldr r3, [r4, #0x8];
        cbz r3, stock;
        ldr r3, [r3, #0xa];
        movw r2, #{WIDTH};
        cmp r3, r2;
        bne stock;
        movs r2, #0;
        b done;
        stock:
        ldr r2, [r4, #0x1c];
        done:
        uxth r1, r1;
        adds r7, #0x40;
        strd r1, r0, [sp, #8];
        {constant('r12', H3_RESUME | 1)}
        bx r12;
    ''', at)


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S126')
    stock = STOCK_T1_SRC[0].read_bytes()
    if b.sha(stock) != STOCK_T1_SRC[1]:
        raise ValueError('Requires exact saved S61 (stock 7/5 T1)')
    s127.check_width(source, WIDTH)                      # coded width already 3248
    edits = []

    def edit(at, old, new, note):
        have = source[at - b.BASE:at - b.BASE + len(old)]
        if have != old:
            raise ValueError(f'{note}: {at:#x} holds {have.hex()}, expected {old.hex()}')
        edits.append(b.Edit(at - b.BASE, old, new, note))

    # readout side: byte-for-byte the S128 recipe
    edit(s128.WINDOW_START_AT, s128.movs_r3(OLD_START), s128.movs_r3(START), 'sensor window start')
    edit(s128.WINDOW_ROWS_LO_AT, s128.movs_r3(OLD_ROWS & 0xff), s128.movs_r3(ROWS & 0xff), 'sensor window rows lo')
    if source[s128.WINDOW_ROWS_HI_AT - b.BASE:s128.WINDOW_ROWS_HI_AT - b.BASE + 2] != s128.movs_r3(ROWS >> 8):
        raise ValueError('sensor window rows hi')
    raw = source[s128.RAW_ROWS_AT - b.BASE:s128.RAW_ROWS_AT - b.BASE + 4]
    if s127.movw_imm(raw) != OLD_ROWS:
        raise ValueError('S37 RAW rows constant')
    edit(s128.RAW_ROWS_AT, raw, s127.movw_with(raw, ROWS), 'RAW window rows')
    for label, at in HEIGHT_SITES.items():
        edit(at, struct.pack('<H', OLD_ROWS), struct.pack('<H', ROWS), label)

    # T2 vertical 5/3 (model must reproduce the proven 13/8 first), input height 3780
    t2_old = source[T2 - b.BASE:T2 - b.BASE + 0x94]
    s53.NUM, s53.DEN = 13, 8
    if s53.record_bytes(t2_old)[0] != t2_old:
        raise ValueError('filter model does not reproduce proven T2 13/8')
    s53.NUM, s53.DEN = NUM, DEN
    t2_new, design = s53.record_bytes(t2_old)
    t2_new = bytearray(t2_new)
    struct.pack_into('<H', t2_new, 22, ROWS)
    if struct.unpack_from('<H', t2_new, 0x1a)[0] != 4000 or struct.unpack_from('<H', t2_new, 0x6c)[0] != 2268:
        raise ValueError('T2 output must stay 4000x2268')
    edits += [b.Edit(T2 - b.BASE + i, t2_old[i:i + 1], t2_new[i:i + 1], f'T2 5/3 +{i:#x}')
              for i in range(0x94) if t2_old[i] != t2_new[i]]

    # T1 horizontal back to camera-proven stock 7/5, out 4000, input height 3780
    t1_old = source[T1 - b.BASE:T1 - b.BASE + 0x178]
    t1_new = bytearray(stock[T1 - b.BASE:T1 - b.BASE + 0x178])
    if struct.unpack_from('<2H4B', t1_new, 0x170) != (4000, 5600, 10, 8, 14, 0):
        raise ValueError('S61 T1 is not the stock 7/5 record')
    struct.pack_into('<H', t1_new, 0, ROWS)
    edits += [b.Edit(T1 - b.BASE + i, t1_old[i:i + 1], t1_new[i:i + 1], f'T1 stock 7/5 +{i:#x}')
              for i in range(0x178) if t1_old[i] != t1_new[i]]

    # ISP row 5: full width, offset (0,14), crop 4000x2236
    for k, (old, new) in enumerate(zip(ROW5_STOCK, ROW5_NEW)):
        if old != new:
            edit(ROW5 + 4*k, struct.pack('<I', old), struct.pack('<I', new), f'ISP row 5 word {k}')

    # TG rows hook (S128, gated on sensor request 5)
    if source[s128.TG_HOOK_AT - b.BASE:s128.TG_HOOK_AT - b.BASE + s128.TG_HOOK_LEN] != s128.TG_HOOK_EXPECTED:
        raise ValueError('TG writer bytes changed')

    body = source[:-2]
    cursor = (b.BASE + len(body) + 3) & ~3
    blocks = []

    def place(blob):
        nonlocal cursor
        blob = dbg.pad4(blob)
        at = cursor
        blocks.append(blob)
        cursor += len(blob)
        return at

    # reserve the private size pair first so stubs can reference it
    pair_at = cursor
    pair = struct.pack('<2H', WIDTH, HEIGHT)
    cursor += len(dbg.pad4(pair))
    h1_at = place(h1_stub(cursor, pair_at))
    h2_at = place(h2_stub(cursor, pair_at))
    h3_at = place(h3_stub(cursor))
    tg_at = place(s128.tg_stub(cursor))
    append = bytes(pair_at - b.BASE - len(body)) + dbg.pad4(pair) + b''.join(blocks)
    for site, length, target in ((H1, H1_LEN, h1_at), (H2, H2_LEN, h2_at), (H3, H3_LEN, h3_at),
                                 (s128.TG_HOOK_AT, s128.TG_HOOK_LEN, tg_at)):
        edits.append(s84.hook_bytes(source, site, length, target))

    image, patch, changed = s127.apply(source, SOURCE[1], edits, append)
    s127.check_width(image, WIDTH)
    for table, stock_w in s126.STOCK:
        if s126.table_widths(image, table) != [stock_w]*s126.ROWS:
            raise ValueError('pyramid tables must stay stock')
    rec = lambda at, n: image[at - b.BASE:at - b.BASE + n]  # noqa: E731
    if struct.unpack_from('<H', image, T1 + 0x170 - b.BASE)[0] != T1_OUT:
        raise ValueError('T1 out width must be 4000 (whole buffer written)')
    if struct.unpack_from('<8I', image, ROW5 - b.BASE) != ROW5_NEW:
        raise ValueError('row 5')
    if rec(T2, 0x94)[22:24] != struct.pack('<H', ROWS) or rec(T1, 2) != struct.pack('<H', ROWS):
        raise ValueError('record heights')
    report = dict(json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')))
    report.update(patch)
    report.update(
        step='S130',
        base='S126 + S128 readout + stock T1 7/5 + anisotropic final scaler (TZ S130)',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        appended_bytes=len(append),
        width=WIDTH,
        height=HEIGHT,
        pasp=None,
        camera_verified=False,
        open_gate_verified=False,
        full_sensor=dict(
            t1=dict(step='7/5 stock', out=T1_OUT, reads=5600),
            t2=dict(step=f'{NUM}/{DEN}', out=[4000, 2268], reads=2268*NUM/DEN, input_rows=ROWS,
                    phases=design['phases'], taps1=design['taps1'], taps2=design['taps2']),
            sensor_window=dict(start=START, rows=ROWS, row_law=(START + 190 + 285) % 12),
            row5=list(ROW5_NEW),
            final_scaler=dict(src=[4000, 2236], origin=[0, 14], dst=[WIDTH, HEIGHT], preserve_aspect=0,
                              hstep=round(4000/WIDTH, 6), vstep=round(2236/2160, 6),
                              hooks=dict(h1=hex(H1), h2=hex(H2), h3=hex(H3),
                                         stubs=[hex(h1_at), hex(h2_at), hex(h3_at)], size_pair=hex(pair_at))),
            coverage=dict(sensor_columns=[0, 5600], of_width=1.0,
                          sensor_rows=[round(14*NUM/DEN + START, 1), round(2250*NUM/DEN + START, 1)],
                          of_height=round(2236*NUM/DEN/3728, 4)),
            pixel_aspect=[round(7/5*4000/WIDTH, 6), round(NUM/DEN*2236/2160, 6)],
        ),
        known_residuals=['PDAF 12-row residue near 6.95 coded rows (~0.26 %, as S128 camera)'],
        open_items=[
            'Camera: 4K24 then 4K30 -> 3248x2160 file closes, frames live',
            'Camera: no vertical comb (s128_pattern_scan), no 27.94 grid (grid_precise_fit)',
            'Camera: no dark/garbage top/bottom rows, no right LCD band while recording',
            'Camera: 1080p and still photo unchanged; in-camera playback of 3248 clips',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted({hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s130'/OUT_NAME)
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
                          width=WIDTH, height=HEIGHT,
                          coverage=report['full_sensor']['coverage'],
                          pixel_aspect=report['full_sensor']['pixel_aspect'])))


if __name__ == '__main__':
    main()