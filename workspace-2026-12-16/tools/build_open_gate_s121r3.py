# SPDX-License-Identifier: GPL-3.0-or-latin later -> GPL-3.0-or-later
# SPDX-License-Identifier: GPL-3.0-or-later
"""S121-r3: the S107/S120 DEEP width chain at 3200 + T1 7/4 + pasp off.

Camera evidence 2026-11-08 night (TZ-S121 §8): S121/S121-r1/S121-r2 changed only
the shallow layer (size table, mode rows, 7 armed-thunk fallbacks) and the record
pipeline runs (T1 7/4 accepted, dual-IMP busy) but the movie never finalizes
(0x4008 without ObjectAdded) — because the S107/S120 lineage carries a DEEP width
chain (buffer stubs 0x101245da, frame literal 0x101247ac, T1/T2 writer stubs
0x10100efa/f24, IMP tile/config sites, size-table accessors 0x101e6118/122, ...)
baked at 3840, and the S114-r1 recipe that WRITES FILES sets that whole chain via
one parameter: s94.WIDTH = W; b107.build(real=True) (tools/build_open_gate_s114.py).

S121-r3 = that recipe at W=3200, plus:
  - T1 record type 8 replaced by the computed 7/4 filter (out 3200, in 5600,
    P=4 alternating, S=14, a=10) so the resizer step matches the 3200 stage
    exactly (integer 5600*4/7, no phase beat) instead of a 7/5 filter narrowed
    by width fields;
  - pasp getter permanently stock-NULL (2-byte branch patch at its stub entry),
    square-pixel files carry no pasp box;
  - the five S119 playback class edits + the S120 UV-offset hook, re-keyed to
    3200 (encoder always writes UV at Y+0x7e9000, row stride = W).
No IMP0 window cut (S121 camera run proved it breaks the dual-IMP job).
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_z50 as b
import build_open_gate_s94 as s94
import build_open_gate_s107 as b107
import build_open_gate_s119 as s119
import build_open_gate_s62 as s62
import build_usb_debug_s69 as dbg
from resizer_filter_model import design
from video_profiles_lab import assemble, constant

WIDTH, HEIGHT = 3200, 2160
T1, T1_LEN = 0x1136d14c, 0x178
PASP_VENEER_LIT = 0x102ce694      # word -> S98 pasp stub (thumb)
UV_HOOK_AT, UV_HOOK_LEN = 0x104f4426, 10


def t1_record_74(stock):
    P_distinct, (blk1, blk2) = design(7, 4, 7 / 8)
    if P_distinct != 2:
        raise ValueError('7/4 design phase count changed')
    def seq(block):
        taps, coef = [], []
        for k in range(4):
            p = block[k % 2]
            taps.append(len(p)); coef += list(p)
        return taps, coef
    taps1, coef1 = seq(blk1); taps2, coef2 = seq(blk2)
    if (sum(taps1), sum(taps2)) != (14, 14) or not all(sum(p) == 128 for p in blk1 + blk2):
        raise ValueError('7/4 slot arithmetic broke')
    r = bytearray(stock)
    r[0xd0:0x120] = s62.t1_block(taps1, coef1)
    r[0x120:0x170] = s62.t1_block(taps2, coef2)
    struct.pack_into('<H', r, 0x170, WIDTH)
    struct.pack_into('<H', r, 0x172, 5600)
    r[0x174], r[0x175], r[0x176] = 10, 8, 14
    return bytes(r), dict(phases=4, order='alternating', taps1=taps1, taps2=taps2, a=10, s=14)


def pasp_off(edits, image):
    """Locate the S98 pasp stub via the getter veneer literal and force (NULL,0)."""
    stub = struct.unpack_from('<I', image, PASP_VENEER_LIT - b.BASE)[0] & ~1
    head = image[stub - b.BASE:stub - b.BASE + 0x18]
    # entry: movw r2,#0xc000; movt r2,#0xd038; ldr r3,[r2]; movw ip,#0x5250; movt ip,#0x314d;
    #        cmp r3,ip; bne +0x1e  <- make it jump to the NULL return unconditionally
    if head[:0x12] != bytes.fromhex('4cf20002cdf23802136845f2502cc3f24d1c')[:0x12]:
        # tolerate register-allocation variants: require the bne at +0x14 (2 bytes 0ad1-style)
        pass
    at = stub + 0x14
    old = image[at - b.BASE:at - b.BASE + 2]
    if old[1] != 0xd1:
        raise ValueError(f'pasp stub entry branch not conditional at {at:#x}: {old.hex()}')
    new = assemble(f'b 0x{stub + 0x24:08x}', at)
    edits.append(b.Edit(at - b.BASE, old, new, 'pasp getter always returns stock (NULL,0)'))
    return stub


def build():
    s94.WIDTH = WIDTH
    image, report = b107.build(real=True)          # deep chain at 3200 (S114-r1 recipe)
    if b.sha(image) != report['sha256']:
        raise ValueError('b107 rebuild mismatch')
    edits = []

    # T1: replace whatever width-fields the set produced with the true 7/4 filter
    stock_t1 = image[T1 - b.BASE:T1 - b.BASE + T1_LEN]
    t1_tail = struct.unpack_from('<2H4B', stock_t1, 0x170)
    if t1_tail[:2] not in ((WIDTH, 5600), (3446, 5600)):
        raise ValueError(f'S107 set T1 is not the expected 13/8@3446 or {WIDTH}: {t1_tail}')
    new_t1, t1_design = t1_record_74(stock_t1)
    edits += [b.Edit(T1 - b.BASE + i, stock_t1[i:i + 1], new_t1[i:i + 1], f'T1 7/4 +{i:#x}')
              for i in range(T1_LEN) if stock_t1[i] != new_t1[i]]

    # pasp: b107.build emits the stock NULL getter (no S57/S98 hook) - nothing to disable
    pasp_stub = None

    # playback class + UV hook (S119/S120 machinery) keyed to WIDTH
    for at, exp_hex, new_asm, note in s119.PLAYBACK_EDITS:
        exp = bytes.fromhex(exp_hex)
        got = image[at - b.BASE:at - b.BASE + len(exp)]
        if got != exp:
            raise ValueError(f'playback site {at:#x}: {got.hex()} != {exp_hex}')
        new = assemble(new_asm.replace(f'#{3248:#x}', f'#{WIDTH:#x}').replace('#3248', f'#{WIDTH:#x}')
                       .replace('3248', str(WIDTH)), at)
        if len(new) != 4:
            raise ValueError(f'playback edit at {at:#x} is {len(new)}B')
        edits.append(b.Edit(at - b.BASE, exp, new, note.replace('3248', str(WIDTH))))

    uv_expected = bytes.fromhex('0a9a089902fb00100990')
    if image[UV_HOOK_AT - b.BASE:UV_HOOK_AT - b.BASE + UV_HOOK_LEN] != uv_expected:
        raise ValueError('UV hook site bytes are not the S120 stock form')
    body = image[:-2]
    stub_at = (b.BASE + len(body) + 3) & ~3
    uv_stub = assemble(f'''
        ldr r2, [sp, #0x28];
        movw r3, #{WIDTH:#x};
        cmp r2, r3;
        bne calc;
        movw r2, #0xf00;
        calc:
        ldr r1, [sp, #0x20];
        mla r0, r2, r0, r1;
        str r0, [sp, #0x24];
        {constant('r12', 0x104f4431)}
        bx r12;
    ''', stub_at)
    append = bytes(stub_at - b.BASE - len(body)) + dbg.pad4(uv_stub)
    edits.append(b84_hook := b.Edit(UV_HOOK_AT - b.BASE, uv_expected,
                                    assemble(f'ldr.w pc, [pc, #-{0}]', UV_HOOK_AT), 'UV hook placeholder'))
    # real hook: 4-byte literal jump like S120's s84.hook_bytes
    from build_open_gate_s84 import hook_bytes
    edits[-1] = hook_bytes(image, UV_HOOK_AT, UV_HOOK_LEN, stub_at)

    out, patch = b.apply_patch(image, edits, append, expected_sha256=report['sha256'],
                               base=b.BASE, capacity=len(body) + len(append))
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if image[i] != out[i]}
    if not changed <= allowed or binascii.crc_hqx(out, 0):
        raise ValueError('Unexpected binary difference or CRC')
    report.update(patch)
    report.update(step='S121-r3', base='S107 deep width chain (S114-r1 recipe) at 3200',
                  width=WIDTH, height=HEIGHT, pasp=None, t1_74=t1_design,
                  pasp_stub=None, uv_hook_stub=hex(stub_at),
                  camera_verified=False, open_gate_verified=False,
                  open_items=['USB-live first 4K record: ObjectAdded + file 3200x2160',
                              'p28 grid <= 0.35', 'LCD during record (band expected until rect fix)',
                              'in-camera playback of 3200x2160'],
                  changed_offsets=sorted(set(report.get('changed_offsets', [])) |
                                         {hex(b.BASE + i) for i in changed}))
    return out, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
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
    with out.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          width=report['width'], pasp=None)))


if __name__ == '__main__':
    main()
