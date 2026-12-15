# SPDX-License-Identifier: GPL-3.0-or-later
"""S128 = full sensor open gate: step 5/3 on both axes, sensor readout 3780 rows, coded 3216x2160.

Why the 13/8 line stops at 97.5 % of the height (docs/research/S127-RU.md):
  - The final stage scales isotropically (3976 -> 3840 wide), so only 2236 buffer rows reach the file
    (ISP row 5: 3976x2236 at (12, 16) of the 4000x2268 T2 output). Visible sensor rows = 2236 * step.
  - T2 must stay 4000x2268 (S52/S93 laws) and must not read past its input (S55 hang), so
    step <= input_rows / 2268, and the polyphase engine takes <= 5 phases (S53: 7 fail).
    With the 3728-row window the largest such step is 13/8 -> 3633 rows (S54..S126).
  - 100 % needs step 5/3 (2236 * 5/3 = 3727 rows) and therefore 2268 * 5/3 = 3780 input rows.

S128 keeps everything downstream of T2 byte-identical to S126/S127 (T2 out 4000x2268, pyramid
1000/500, buffers, IMP, final stage, central size table) and changes only the readout side:
  1. sensor ch8 reg 0x0000 window (S50/S97 rewrite): start 26 -> 2, rows 3728 -> 3780.
     start 2 keeps the camera-proven row law start + RAW y 190 + TG 285 = 9 mod 12 (2+190+285 = 477).
     Visible rows 16..2252 -> window rows 26.7..3753 -> sensor rows 28.7..3755 (native 4K start
     26 + 3728 = 3754): the readout gains 24 rows above and 28 below, all inside the T2 crop margins.
  2. TG rows 0x2006123c: new 8-byte hook in the TG writer 0x100d97cc (ldrh [r1,#8]; str [r0,#0x23c]):
     3728 -> 3780 only when the sensor request global 0xc18fae0c == 5 (4K movie: request 5 ->
     columns 12/13, static tbb 0x1011b8f4; 1080p 6 -> 14/15 camera S22/S23). Photo modes 3/7/11
     share mode 21's TG fields and are left alone by the request gate.
  3. RAW window (S37 hook constant 0x11e13894): rows 3728 -> 3780.
  4. T1/T2 types 4/8 input heights (S40 sites): 3728 -> 3780.
  5. T2 type 8: computed 5/3 vertical filter (3 phases, setup 01 03 00 02, a 17, b 492: same model
     and constants that reproduce the camera-proven 13/8 record byte for byte), out 4000x2268.
  6. T1 type 8: the same 5/3 blocks in T1 layout (the S82 conversion that reproduces the proven T1
     13/8 byte for byte), out 3360, tail a 10 / 8 / S 10. 3360 * 5/3 = 5600 = the whole width.
  7. coded width 3216 (S127 sites): buffer columns 12..3342 of 3360 written (18 columns of margin,
     every pyramid neighbour fully written). Sensor 20..5570 x 29..3755 -> 99.1 % x 99.9 %.
     Pixel aspect: 5/3 * 3976/3840 = 1.7257 vs 5/3 * 2236/2160 = 1.7253 (0.02 %).
Untested on camera: 3780-row readout timing, the 5/3 filters (3 phases never ran alone on the camera:
S52/S55 failed for other reasons), T1 5/3. Fall back to S127/S126 if 4K stalls.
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
import build_open_gate_s62 as s62  # noqa: E402
import build_open_gate_s84 as s84  # noqa: E402
import build_open_gate_s127 as s127  # noqa: E402
import build_usb_debug_s69 as dbg  # noqa: E402
from video_profiles_lab import assemble, constant  # noqa: E402

OUT_NAME = 'EG1630W1.BIN'
WIDTH, HEIGHT = 3216, 2160
OLD_ROWS, ROWS = 3728, 3780
OLD_START, START = 26, 2
NUM, DEN = 5, 3
T1_OUT = 5600*DEN//NUM                      # 3360
T1, T2 = 0x1136d14c, 0x1136e0c8
HEIGHT_SITES = {'T1 type 4 input height': 0x1136cce4, 'T1 type 8 input height': T1,
                'T2 type 4 input height': 0x1136df0c + 22, 'T2 type 8 input height': T2 + 22}
WINDOW_START_AT = 0x11e139ce                # movs r3,#26  (S97)
WINDOW_ROWS_LO_AT = 0x11e139d6              # movs r3,#0x90 (3728 & 0xff)
WINDOW_ROWS_HI_AT = 0x11e139da              # movs r3,#0x0e (3728 >> 8)
RAW_ROWS_AT = 0x11e13894                    # S37 trampoline movw r3,#3728
TG_HOOK_AT, TG_HOOK_LEN = 0x100d97cc, 8
TG_HOOK_EXPECTED = bytes.fromhex('0a89c0f83c224a7c')   # ldrh r2,[r1,#8]; str.w r2,[r0,#0x23c]; ldrb r2,[r1,#0x11]
TG_RESUME = 0x100d97d4
SENSOR_REQUEST, REQUEST_4K = 0xc18fae0c, 5


def movs_r3(imm):
    return bytes([imm, 0x23])


def tg_stub(at):
    return assemble(f'''
        ldrh r2, [r1, #8];
        movw r3, #{OLD_ROWS};
        cmp r2, r3;
        bne store;
        {constant('r3', SENSOR_REQUEST)}
        ldrb r3, [r3];
        cmp r3, #{REQUEST_4K};
        bne store;
        movw r2, #{ROWS};
        store:
        str.w r2, [r0, #0x23c];
        ldrb r2, [r1, #0x11];
        {constant('r12', TG_RESUME | 1)}
        bx r12;
    ''', at)


def filters(image):
    t2_old = image[T2 - b.BASE:T2 - b.BASE + 0x94]
    t1_old = image[T1 - b.BASE:T1 - b.BASE + 0x178]
    # The model must reproduce the camera-proven 13/8 pair before it is trusted for 5/3.
    s53.NUM, s53.DEN = 13, 8
    if s53.record_bytes(t2_old)[0] != t2_old:
        raise ValueError('filter model does not reproduce the proven T2 13/8 record')
    s62.OUT_W = 3446
    if s62.record_bytes(t1_old, t2_old)[0][0xd0:0x172] != t1_old[0xd0:0x172]:
        raise ValueError('T1 conversion does not reproduce the proven T1 13/8 record')
    s53.NUM, s53.DEN = NUM, DEN
    t2_new, design = s53.record_bytes(t2_old)
    if struct.unpack_from('<H', t2_new, 0x1a)[0] != 4000 or struct.unpack_from('<H', t2_new, 0x6c)[0] != 2268:
        raise ValueError('T2 output must stay 4000x2268')
    s62.OUT_W = T1_OUT
    t1_new, _ = s62.record_bytes(t1_old, t2_new)
    t1_new = bytearray(t1_new)
    slots = sum(design['taps1'])
    if slots != sum(design['taps2']) or slots != 2*NUM*design['phases']//DEN:
        raise ValueError('T1 slot rule S = 2*step*P broken')
    t1_new[0x176] = slots                    # tail a 10 / 8 / S
    if (t1_new[0x174], t1_new[0x175]) != (10, 8):
        raise ValueError('T1 tail a/8 changed')
    return t1_old, bytes(t1_new), t2_old, t2_new, design


def build():
    base, base_report = s127.build(width=WIDTH)          # S126 + coded width 3216 (S127 sites)
    base_sha = b.sha(base)
    edits = []

    def edit(at, old, new, note):
        have = base[at - b.BASE:at - b.BASE + len(old)]
        if have != old:
            raise ValueError(f'{note}: {at:#x} holds {have.hex()}, expected {old.hex()}')
        edits.append(b.Edit(at - b.BASE, old, new, note))

    edit(WINDOW_START_AT, movs_r3(OLD_START), movs_r3(START), f'sensor window start {OLD_START} -> {START}')
    edit(WINDOW_ROWS_LO_AT, movs_r3(OLD_ROWS & 0xff), movs_r3(ROWS & 0xff), f'sensor window rows {OLD_ROWS} -> {ROWS} (low byte)')
    if base[WINDOW_ROWS_HI_AT - b.BASE:WINDOW_ROWS_HI_AT - b.BASE + 2] != movs_r3(ROWS >> 8):
        raise ValueError('sensor window rows high byte')
    raw = base[RAW_ROWS_AT - b.BASE:RAW_ROWS_AT - b.BASE + 4]
    if s127.movw_imm(raw) != OLD_ROWS:
        raise ValueError('S37 RAW rows constant')
    edit(RAW_ROWS_AT, raw, s127.movw_with(raw, ROWS), f'RAW window rows {OLD_ROWS} -> {ROWS}')
    for label, at in HEIGHT_SITES.items():
        edit(at, struct.pack('<H', OLD_ROWS), struct.pack('<H', ROWS), f'{label} {OLD_ROWS} -> {ROWS}')

    t1_old, t1_new, t2_old, t2_new, design = filters(base)    # input heights stay in HEIGHT_SITES edits
    for rec, old, new, name in ((T2, t2_old, t2_new, 'T2 type 8'), (T1, t1_old, t1_new, 'T1 type 8')):
        edits += [b.Edit(rec - b.BASE + i, old[i:i + 1], new[i:i + 1], f'{name} 5/3 +{i:#x}')
                  for i in range(len(old)) if old[i] != new[i]]

    if base[TG_HOOK_AT - b.BASE:TG_HOOK_AT - b.BASE + TG_HOOK_LEN] != TG_HOOK_EXPECTED:
        raise ValueError('TG writer bytes changed')
    body = base[:-2]
    stub_at = (b.BASE + len(body) + 3) & ~3
    stub = dbg.pad4(tg_stub(stub_at))
    append = bytes(stub_at - b.BASE - len(body)) + stub
    edits.append(s84.hook_bytes(base, TG_HOOK_AT, TG_HOOK_LEN, stub_at))

    image, patch, changed = s127.apply(base, base_sha, edits, append)
    s127.check_width(image, WIDTH)
    rec = lambda at, n: image[at - b.BASE:at - b.BASE + n]  # noqa: E731
    if rec(T2, 0x94)[22:24] != struct.pack('<H', ROWS) or rec(T1, 2) != struct.pack('<H', ROWS):
        raise ValueError('record heights')
    if struct.unpack_from('<H', image, T1 + 0x170 - b.BASE)[0] != T1_OUT:
        raise ValueError('T1 out width')
    last = s127.last_buffer_column(WIDTH)
    if last > T1_OUT - 16:
        raise ValueError('coded width reaches the unwritten band')
    t2_rows_read = 2268*NUM/DEN
    visible = [round(16*NUM/DEN + START, 1), round(2252*NUM/DEN + START, 1)]
    report = dict(base_report)
    report.update(patch)
    report.update(
        step='S128',
        base='S127 recipe on S126 (coded width 3216) + full-sensor readout chain',
        source_path=base_report['source_path'],
        source_sha256=base_report['source_sha256'],
        base_sha256=base_report['source_sha256'],
        sha256=b.sha(image),
        size=len(image),
        appended_bytes=len(append),
        width=WIDTH,
        height=HEIGHT,
        pasp=None,
        camera_verified=False,
        open_gate_verified=False,
        full_sensor=dict(
            step=f'{NUM}/{DEN} both axes', t1=dict(out=T1_OUT, reads=T1_OUT*NUM/DEN, tail=list(image[T1 + 0x174 - b.BASE:T1 + 0x177 - b.BASE])),
            t2=dict(out=[4000, 2268], reads=t2_rows_read, input_rows=ROWS, setup=rec(T2, 8)[4:8].hex(), tail=rec(T2, 0x80)[0x78:0x80].hex()),
            filter_design=dict(phases=design['phases'], taps1=design['taps1'], taps2=design['taps2'],
                               block1=design['block1'], block2=design['block2']),
            sensor_window=dict(start=START, rows=ROWS, row_law=(START + 190 + 285) % 12),
            tg_hook=dict(site=hex(TG_HOOK_AT), stub=hex(stub_at), gate=f'[{SENSOR_REQUEST:#x}] == {REQUEST_4K} and rows == {OLD_ROWS}'),
            visible_sensor_rows=visible,
            coverage=dict(sensor_columns=[round(12*NUM/DEN, 1), round(last*NUM/DEN, 1)],
                          of_width=round((last - 12)*NUM/DEN/5600, 4), of_height=round(2236*NUM/DEN/3728, 4)),
            pixel_aspect=[round(NUM/DEN*3976/3840, 4), round(NUM/DEN*2236/2160, 4)]),
        known_residuals=[
            'LCD right band while recording (IMP0 rect 3980 over unwritten columns 3360..3999, wider than S126)',
            'PDAF 12-row residue, at step 5/3 expected near 12*3/5*2160/2236 = 6.95 coded rows',
        ],
        open_items=[
            'Camera: 4K24 then 4K30 button record -> 3216x2160 file closes, frames live',
            'Camera: sensor delivers 3780 rows in the 4K frame time (4K30 first risk)',
            'Camera: no dark/garbage rows at the top/bottom edge, no comb from the 3-phase filters',
            'Camera: 1080p record and still photo unchanged (TG hook gated on request 5)',
        ],
        edits=[dict(address=hex(e.offset + b.BASE), bytes=len(e.expected), note=e.name) for e in edits],
        changed_offsets=sorted(set(base_report['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s128'/OUT_NAME)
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
                          width=WIDTH, height=HEIGHT, full_sensor=report['full_sensor']['coverage'])))


if __name__ == '__main__':
    main()
