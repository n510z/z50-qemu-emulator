# SPDX-License-Identifier: GPL-3.0-or-later
"""S121: S120 + honest square-pixel 3:2 open gate (3200x2160, no pasp).

S120 (camera-verified: full 3:2 LCD in preview AND recording, clean playback)
squeezes the full 5600x3728 sensor into an anamorphic 3840x2160 file with
pasp 56:65, which external players ignore. S121 keeps the whole S120 chain and
changes only the horizontal resizer output and the coded width so the final
behind-encoder scaling stage runs at exactly 1:1 (T1_out == coded width):
crop == rescale == full clean frame, no beat, no garbage band (TZ-S121 §6).

Changes on top of S120 (EG1630VR.BIN):
  1. T1 record type 8 (0x1136d14c): computed 7/4 filter, out 5600->3200.
     Phases per block P = m * den/gcd(den,2) with the smallest m that puts the
     coefficient cycle S = 2*num*P/den into Nikon's observed 12..18 slot range
     (every stock T1 record follows this; 13/8 used m=1 -> S=13). For 7/4:
     P=4, S=14, masks alternate the two distinct phases (consecutive masks
     advance 2*step = 3.5 columns), a=10. Width 5600*4/7 = 3200 exact, no
     fractional Bayer-phase beat. T2 stays 4000 / 13/8 / b=492 (ISP bit-6 law).
  2. Coded width 3840 -> 3200 everywhere the S107 lineage carries it:
     central size table 0x1136b1b4/0x1136b1c0, video mode table rows
     0x106459cc..+5, and the fallback `movw r0,#0xf00` inside every armed
     width thunk the parallel session placed behind the 0x100bc2xx veneers.
     Heights stay 2160. Buffers stay 4000/6000 (T2 stage law).
  3. Quarter/eighth preview tables 0x113690e8 / 0x11369160: width halves
     1000 -> 800 and 500 -> 400 (t1_out/4, t1_out/8; heights 567/284 stay).
  4. Playback class for the new clips: the five 0x104f pool/ring/class/mode
     checks move 3248 -> 3200 and the S120 UV-offset hook re-keys its width
     comparison (encoder always writes UV at Y+0x7e9000, row stride = W).
  5. pasp getter returns the stock (NULL, 0) permanently: the S98 stub's
     entry branch at 0x11e15ef0 becomes an unconditional jump to its NULL
     return, so the MOV sample entry carries no aspect box at all (S120's
     anamorphic 3840 pasp 56:65 path is disabled for square-pixel files).
  6. IMP0 screen window cut: the S88 imp_rect tail-call literal at
     0x10111930 (-> 0x11e14b24) is repointed to a new stub that keeps the
     armed behaviour and, when not armed, unit 0 (LCD pipeline) and the stock
     4K-record rect 0x0f8c000a (x=10, w=3980) substitute w=3180: the LCD no
     longer shows the unwritten 3200..3999 columns while recording. IMP1
     (encoder path) keeps the stock window so the final stage still sees the
     full 3980-row window exactly like the camera-proven S114-r1 chain.

Emulator gates before flashing: photo_safety_probe, recording_lab,
pipeline_v9 hazards, per-block Unicorn execution, full run_tests.
Armed pre-test of the 7/4 record on S120 was impossible: even a fully stock
FEE5 arm reproducibly blocks StartMovieRecord with 0xA004 on this build
(reports/usb-captures/20261108-stockarm-138arm), so the first S121 recording
must be USB-live-watched (PTP survives pipeline failures since S71).
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_z50 as b
import build_open_gate_s62 as s62
from resizer_filter_model import design
from video_profiles_lab import assemble

SOURCE = (b.ROOT / 'output/open-gate-s120/EG1630VR.BIN',
          '2529d1c95efd71381d111bd548c15dfa2d00dfa08d21b05af51606325d4d07f2')
WIDTH, HEIGHT = 3200, 2160
T1, T1_LEN = 0x1136d14c, 0x178
SIZE_TABLE = (0x1136b1b4, 0x1136b1c0)
MODE_TABLE, MODE_ROW = 0x106459cc, 28
QUARTER_W, QUARTER_H_TABLE = 0x113690e8, 5   # (w,h) halfword rows, w = t1_out/4
EIGHTH_W = 0x11369160                          # w = t1_out/8
THUNK_GUARD = bytes.fromhex('002801d1')        # cmp r0,#0 ; bne .+2 (armed null check)
THUNK_FALLBACK_STOCK = bytes.fromhex('40f60070')  # movw r0,#0xf00
THUNK_FALLBACK_NEW = assemble(f'movw r0, #{WIDTH:#x}', 0x1000)
THUNK_FALLBACK_CODED = assemble('movw r0, #0xcb0', 0x1000)
PLAYBACK_SITES = (0x104f165e, 0x104f20d8, 0x104f232a, 0x104f252e, 0x104f29b0)
PLAYBACK_STOCK = {0x104f165e: bytes.fromhex('40f6b049'), 0x104f20d8: bytes.fromhex('b1f54b6f'),
                  0x104f232a: bytes.fromhex('b0f54b6f'), 0x104f252e: bytes.fromhex('b0f54b6f'),
                  0x104f29b0: bytes.fromhex('b1f54b6f')}
PASP_STUB, PASP_NEVER = 0x11e15ef0, assemble('b 0x11e15f00', 0x11e15ef0)
IMP0_TAILCALL, IMP0_OLD_STUB = 0x10111930, 0x11e14b25
IMP0_NEW_W = 0x0c6c        # full rect 0x0c6c000a = w 3180 << 16 | x 10
STOCK_RECT = 0x0f8c000a    # x=10, w=3980


def t1_record_74(stock):
    """7/4 horizontal record: P=4 alternating masks, S=14, c0 = step/2."""
    P_distinct, (b1, b2) = design(7, 4, 7 / 8)
    if P_distinct != 2:
        raise ValueError('7/4 design phase count changed')
    def seq(block):
        taps, coef = [], []
        for k in range(4):                      # masks alternate the two phases
            p = block[k % 2]
            taps.append(len(p)); coef += list(p)
        return taps, coef
    taps1, coef1 = seq(b1)
    taps2, coef2 = seq(b2)
    S = 2 * 7 * 4 // 4
    if (sum(taps1), sum(taps2), S) != (14, 14, 14) or not all(sum(p) == 128 for p in b1 + b2):
        raise ValueError('7/4 slot arithmetic broke')
    r = bytearray(stock)
    r[0xd0:0x120] = s62.t1_block(taps1, coef1)
    r[0x120:0x170] = s62.t1_block(taps2, coef2)
    struct.pack_into('<H', r, 0x170, WIDTH)
    struct.pack_into('<H', r, 0x172, 5600)
    r[0x174], r[0x175], r[0x176] = 10, 8, S
    return bytes(r), dict(phases=4, order='alternating', taps1=taps1, taps2=taps2,
                          coef1=coef1, coef2=coef2, a=10, s=S, c0=7/8)


def imp0_stub(at):
    """IMP0 window writer: armed path preserved, else unit 0 + stock rect -> 3180."""
    return assemble(f'''
        movw ip, #0x673d;
        movt ip, #0x1020;
        blx ip;
        movw r1, #0xc000;
        movt r1, #0xd038;
        ldr r2, [r1];
        movw r3, #0x5250;
        movt r3, #0x314d;
        cmp r2, r3;
        bne static_cut;
        ldr r2, [r1, #4];
        tst.w r2, #0x40;
        beq static_cut;
        movw r3, #0xa;
        movt r3, #0xf8c;
        cmp r0, r3;
        bne static_cut;
        ldr r0, [r1, #0x34];
        ldr r2, [r1, #0x38];
        adds r2, #1;
        str r2, [r1, #0x38];
        b write;
        static_cut:
        ldrb r1, [r4, #4];
        lsls r1, r1, #0x12;
        bne write;
        movw r1, #0xa;
        movt r1, #0xf8c;
        cmp r0, r1;
        bne write;
        movw r0, #0xa;
        movt r0, #{IMP0_NEW_W:#x};
        write:
        movw r2, #0x40c;
        movt r2, #0x2038;
        ldrb r1, [r4, #4];
        lsls r1, r1, #0x12;
        str r0, [r2, r1];
        pop {{r4, r5, r6, pc}};
    ''', at)


def build(imp0_cut=True, coded_width=None):
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S120 (EG1630VR.BIN)')
    coded = coded_width or WIDTH            # r2 bisect: coded 3248 with T1 7/4@3200
    edits = []

    # 1. T1 7/4 record
    stock_t1 = source[T1 - b.BASE:T1 - b.BASE + T1_LEN]
    if struct.unpack_from('<2H4B', stock_t1, 0x170) != (4000, 5600, 10, 8, 14, 0):
        raise ValueError('T1 type 8 is not the stock 7/5 record')
    new_t1, t1_design = t1_record_74(stock_t1)
    edits += [b.Edit(T1 - b.BASE + i, stock_t1[i:i + 1], new_t1[i:i + 1], f'T1 7/4 +{i:#x}')
              for i in range(T1_LEN) if stock_t1[i] != new_t1[i]]

    # 2a. size table + mode rows
    for at in SIZE_TABLE:
        if struct.unpack_from('<2H', source, at - b.BASE) != (3840, HEIGHT):
            raise ValueError(f'size table {at:#x} is not 3840x2160')
        if coded != 3840:
            edits.append(b.Edit(at - b.BASE, struct.pack('<H', 3840), struct.pack('<H', coded),
                                f'central size table {at:#x} width'))
    for row in range(6):
        at = MODE_TABLE + row * MODE_ROW
        if struct.unpack_from('<2H', source, at - b.BASE) != (3840, HEIGHT):
            raise ValueError(f'mode table row {row} is not 3840x2160')
        if coded != 3840:
            edits.append(b.Edit(at - b.BASE, struct.pack('<H', 3840), struct.pack('<H', coded),
                                f'video mode table row {row} width'))

    # 2b. armed width thunk fallbacks (appended region only)
    body_limit = len(source) - 2
    thunk_sites = []
    off = source.find(THUNK_GUARD)
    while off != -1:
        fb = off + len(THUNK_GUARD)
        if source[fb:fb + 4] == THUNK_FALLBACK_STOCK and fb + 4 <= body_limit:
            thunk_sites.append(b.BASE + fb)
        off = source.find(THUNK_GUARD, off + 1)
    if len(thunk_sites) < 5:
        raise ValueError(f'expected >=5 width thunk fallbacks, found {len(thunk_sites)}')
    thunk_new = THUNK_FALLBACK_NEW if coded == WIDTH else assemble(f'movw r0, #{coded:#x}', 0x1000)
    for at in thunk_sites:
        edits.append(b.Edit(at - b.BASE, THUNK_FALLBACK_STOCK, thunk_new,
                            f'armed width thunk fallback 3840 -> {coded}'))

    # 3. quarter/eighth tables (rows are (w, h) halfword pairs; h stays)
    for base_at, stock_w, stock_h, new_w, name in ((QUARTER_W, 1000, 567, WIDTH // 4, 'quarter'),
                                                   (EIGHTH_W, 500, 284, WIDTH // 8, 'eighth')):
        for row in range(QUARTER_H_TABLE):
            at = base_at + row * 4
            got = struct.unpack_from('<2H', source, at - b.BASE)
            if got != (stock_w, stock_h):
                raise ValueError(f'{name} row {row} is not ({stock_w},{stock_h}): {got}')
            edits.append(b.Edit(at - b.BASE, struct.pack('<H', stock_w), struct.pack('<H', new_w),
                                f'{name} table row {row} width'))

    # 4. playback class + UV hook re-key (skipped for coded 3248: S120 sites already are)
    for at in PLAYBACK_SITES if coded != 3248 else ():
        exp = PLAYBACK_STOCK[at]
        if source[at - b.BASE:at - b.BASE + 4] != exp:
            raise ValueError(f'playback site {at:#x} bytes changed')
        kind = 'movw sb' if at == 0x104f165e else ('cmp.w r1' if at in (0x104f20d8, 0x104f29b0) else 'cmp.w r0')
        reg = {'movw sb': 'sb', 'cmp.w r1': 'r1', 'cmp.w r0': 'r0'}[kind]
        new = assemble(f'{kind.split()[0]} {reg}, #{WIDTH:#x}' if kind.startswith('movw')
                       else f'cmp.w {reg}, #{WIDTH:#x}', at)
        if len(new) != 4:
            raise ValueError(f'playback edit at {at:#x} is {len(new)}B')
        edits.append(b.Edit(at - b.BASE, exp, new, f'playback class {kind} 3248 -> {WIDTH}'))
    uv_stub_at = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8')) \
        ['p4_playback_fix']['uv_hook_stub']
    if isinstance(uv_stub_at, str):
        uv_stub_at = int(uv_stub_at, 16)
    uv_key_old = assemble('movw r3, #0xcb0', uv_stub_at)
    uv_key_new = assemble(f'movw r3, #{WIDTH:#x}', uv_stub_at)
    pos = source[uv_stub_at - b.BASE:uv_stub_at - b.BASE + 0x40].find(uv_key_old)
    if pos < 0:
        raise ValueError('UV hook width key (movw #0xcb0) not found in its stub')
    at = uv_stub_at + pos
    edits.append(b.Edit(at - b.BASE, uv_key_old, uv_key_new, f'UV hook width key 3248 -> {WIDTH}'))

    # 5. pasp permanently stock-NULL
    if source[PASP_STUB - b.BASE:PASP_STUB - b.BASE + 2] != bytes.fromhex('0ad1'):
        raise ValueError('pasp stub entry branch moved')
    edits.append(b.Edit(PASP_STUB - b.BASE, bytes.fromhex('0ad1'), PASP_NEVER,
                        'pasp getter always returns (NULL,0) — square-pixel files carry no pasp'))

    # 6. IMP0 window stub + repoint
    if struct.unpack_from('<I', source, IMP0_TAILCALL - b.BASE)[0] != IMP0_OLD_STUB:
        raise ValueError('imp_rect tail-call literal is not the S88 stub')
    if source.count(struct.pack('<I', IMP0_OLD_STUB)) != 1:
        raise ValueError('old imp_rect stub referenced more than once')
    body = source[:-2]
    if imp0_cut:
        stub_at = (b.BASE + len(body) + 3) & ~3
        stub = imp0_stub(stub_at)
        append = bytes(stub_at - b.BASE - len(body)) + stub
        edits.append(b.Edit(IMP0_TAILCALL - b.BASE, struct.pack('<I', IMP0_OLD_STUB),
                            struct.pack('<I', stub_at | 1),
                            'IMP0 screen window: repoint imp_rect tail call to the unit-0 cut stub'))
    else:
        stub_at = IMP0_OLD_STUB & ~1
        append = b''

    image, patch = b.apply_patch(source, edits, append, expected_sha256=SOURCE[1],
                                 base=b.BASE, capacity=len(body) + len(append))
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0) or len(image) != len(body) + len(append) + 2:
        raise ValueError('Invalid output changes, CRC or size')

    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(
        step={True: 'S121', False: 'S121-r1'}[imp0_cut] if coded in (None, WIDTH) else f'S121-cw{coded}', base='S120 EG1630VR (T1 4000 7/5, T2 4000 13/8, 3840x2160 pasp 56:65)',
        source_path=str(SOURCE[0].resolve()), source_sha256=SOURCE[1], base_sha256=SOURCE[1],
        sha256=b.sha(image), size=len(image), appended_bytes=len(append),
        width=coded, height=HEIGHT, pasp=None, display_width=WIDTH,
        t1_74=t1_design,
        imp0_window=(dict(stub=hex(stub_at), unit=0, stock_rect=hex(STOCK_RECT),
                          new_rect=f'0x{IMP0_NEW_W << 16 | 0xa:08x}', imp1_unchanged=True)
                    if imp0_cut else dict(stub=None, note='S121-r1: no window cut; S88 armed stub stays, S114-r1 geometry')),
        width_thunk_fallbacks=[hex(a) for a in thunk_sites],
        armed_pretetest='impossible on S120: stock FEE5 arm blocks StartMovieRecord 0xA004 (20261108-stockarm-138arm)',
        camera_verified=False, open_gate_verified=False,
        open_items=['Flash + USB-live-watched first 4K recording (resizer verdict: full frames vs 8-line stall)',
                    'p28 grid measurement on the recorded clip (gate <= 0.35)',
                    'LCD during recording: no right garbage band (IMP0 cut), full 3:2',
                    'In-camera playback of a 3200x2160 clip (class + UV offset)'],
        changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--no-imp0-cut', action='store_true', help='S121-r1: keep the stock IMP windows (S114-r1 geometry)')
    p.add_argument('--coded-width', type=int, default=None, help='bisect: coded width apart from the T1 output (e.g. 3248)')
    a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()):
        p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build(imp0_cut=not a.no_imp0_cut, coded_width=a.coded_width)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          width=report['width'], height=HEIGHT, pasp=None,
                          thunks=report['width_thunk_fallbacks'])))


if __name__ == '__main__':
    main()
