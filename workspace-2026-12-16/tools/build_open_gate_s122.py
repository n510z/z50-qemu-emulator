# SPDX-License-Identifier: GPL-3.0-or-later
"""S122 = S119 (camera-proven 3248x2160 square-pixel Open Gate) + S120 UV-offset hook for 3248 playback.

Why this base and not S121-r3 (session 2026-11-08, static + all camera logs):
  1. Every build that CLOSED a 4K file with coded width != 3840 (S94, S97, S105-b,
     S108 incl. 13.3 min, S114-r1, S118 live fix, S119) used the same recipe:
     T1 type 8 = 13/8 out 3446 (tail 0a 08 0d), T2 = 4000 / 13/8 / b 492,
     quarters 861/430 (= T1/4, T1/8), coded width ONLY via the 7 S105 width stubs
     + mode rows 0x106459cc, and the central size table 0x1136b1b4/0x1136b1c0
     left STOCK at 3840x2160 (S94: JPEG thumbnails select on frame width 0xf00;
     S109: MOV close needs 4 thumbnails, else jpeg_mask 0x19 hang).
     S116, S121, S121-r1 and S121-r2 patched that table and none produced a file
     (S121-r1: stop 0x2001 + 0x4008 without ObjectAdded, then A004).
  2. The final ISP stage after IMP crops ISP row 5 (3976 cols at x 12) and scales it
     by 3840/3976 = 0.9658, then the encoder takes the LEFT W columns (S60 crop, t1-3446
     run: picture ends at column ~3295 of 3840). It does NOT rescale to W. Hence:
       - square pixels need T1 step == T2 step == 13/8 -> T1 out 3446;
       - a clean right edge needs W <= (3446 - 12) * 0.9658 = 3316.
     S121-r3 (T1 7/4 -> 3200, coded 3200) violates both: ~121 unwritten buffer columns
     on the right of every frame and a 7.7 % horizontal squeeze (1.812 vs 1.682).
     3248 = 203 MB columns, aspect 1.504 (3:2 within 0.3 %), 0.1 % from square.
  3. S119 recorded and closed 3248x2160 by button on camera; its only playback
     defect was the purple/green top 36.5 %: the LCD/HDMI body 0x104f4352 placed UV at
     Y + 3248*2160 while the H.264 decoder writes UV at Y + 0x7e9000 for the 4K class.
     S120's 10-byte hook at 0x104f4426 (stub: width 3248 -> 3840 in the UV mla only,
     row stride [sp,#0x28] stays 3248) fixes exactly that; S120 never recorded 3248.

Known residuals (unchanged from S119, documented, not hidden):
  - LCD right band while RECORDING only (IMP0 rect 3980 shows buffer columns 3446..3999).
    The runtime IMP0-only cut breaks the dual-IMP job (S121); not attempted here.
  - Faint period-28 row ripple p28 ~0.8-0.97 (~1.3 % of level), present in every
    T1 13/8 @ 3446 build; mechanism unproven.
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(r'Z:\proshivka\emulator\tools')
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
import build_usb_debug_s69 as dbg  # noqa: E402
import build_open_gate_s84 as s84  # noqa: E402
import build_open_gate_s120 as s120  # noqa: E402

SOURCE = (b.ROOT/'output/open-gate-s119/EG1630VQ.BIN',
          '7da099dfe74cce8334ae72b651890599074b187e58343ce0017c3f987f684dec')
OUT_NAME = 'EG1630VW.BIN'
WIDTH, HEIGHT = 3248, 2160
SIZE_TABLE = 0x1136b1ac
T1_TAIL = 0x1136d14c + 0x170
T2_OUT_W = 0x1136e0e2
T2_TAIL = 0x1136e140
QUARTERS = ((0x113690e8, 861), (0x11369160, 430))
WIDTH_STUBS = (0x11e15b32, 0x11e15b72, 0x11e15bb2, 0x11e15bf2, 0x11e15c32, 0x11e15c72, 0x11e15cb2)


def check_recipe(source):
    """The camera-proven 3:2 file recipe must be intact in the base before anything is added."""
    def h(at, n=1):
        return struct.unpack_from(f'<{n}H', source, at - b.BASE)
    if h(SIZE_TABLE, 6) != (1280, 720, 1920, 1080, 3840, 2160) or h(SIZE_TABLE + 0x14) != (3840,):
        raise ValueError('Central size table must stay stock 3840x2160')
    if source[T1_TAIL - b.BASE:T1_TAIL - b.BASE + 7] != bytes.fromhex('760de0150a080d'):
        raise ValueError('T1 type 8 must be 13/8 out 3446 tail 13')
    if h(T2_OUT_W) != (4000,):
        raise ValueError('T2 out width must stay 4000')
    if source[T2_TAIL - b.BASE:T2_TAIL - b.BASE + 8] != bytes.fromhex('11000d00ec010800'):
        raise ValueError('T2 13/8 a=17 b=492 expected')
    for table, q in QUARTERS:
        if any(v != q for v in h(table, 9)[::2]):
            raise ValueError(f'Quarter table {table:#x} must be {q}')
    for i in range(6):
        if h(b.TABLE + 28 * i) != (WIDTH,):
            raise ValueError(f'Mode row {i} must carry the coded width')
    movw = s84.b  # same module as build_z50
    for at in WIDTH_STUBS:
        ins = source[at - movw.BASE:at - movw.BASE + 4]
        imm = ((ins[0] & 0xf) << 12) | (((ins[1] >> 2) & 1) << 11) | (((ins[3] >> 4) & 7) << 8) | ins[2]
        if imm != WIDTH:
            raise ValueError(f'Width stub {at:#x} carries {imm}, expected {WIDTH}')


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S119 (EG1630VQ.BIN)')
    check_recipe(source)
    if source[s120.UV_HOOK_AT - b.BASE:s120.UV_HOOK_AT - b.BASE + s120.UV_HOOK_LEN] != s120.UV_HOOK_EXPECTED:
        raise ValueError(f'Unexpected bytes at {s120.UV_HOOK_AT:#x}')

    body = source[:-2]
    stub_at = (b.BASE + len(body) + 3) & ~3
    stub_code = dbg.pad4(s120.uv_offset_stub(stub_at))
    append = bytes(stub_at - b.BASE - len(body)) + stub_code
    edits = [s84.hook_bytes(source, s120.UV_HOOK_AT, s120.UV_HOOK_LEN, stub_at)]

    image, patch = b.apply_patch(source, edits, append, expected_sha256=SOURCE[1],
                                 base=b.BASE, capacity=len(body) + len(append))
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    check_recipe(image)

    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(
        step='S122',
        base='S119 EG1630VQ (S114-r1 recipe: T1 13/8 3446, T2 4000 b492, coded 3248, size table 3840)',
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
        p4_playback_fix=dict(
            open_gate_width=WIDTH,
            decoder_uv_offset='0x7e9000',
            uv_hook_site=hex(s120.UV_HOOK_AT),
            uv_hook_stub=hex(stub_at),
            class_sites=previous.get('p4_playback_fix', {}).get('sites'),
        ),
        known_residuals=[
            'LCD right band while recording (IMP0 rect 3980 over unwritten columns 3446..3999)',
            'period-28 row ripple p28 ~0.8-0.97 (T1 13/8 @ 3446 class, mechanism unproven)',
        ],
        open_items=[
            'Camera: 4K30/4K24 button record -> 3248x2160 file, ObjectAdded, no pasp',
            'Camera: in-camera playback of 3248x2160 clips without coloured top',
            'Camera: 1080p record and still photo unchanged',
        ],
        changed_offsets=sorted(set(previous['changed_offsets']) |
                               {hex(b.BASE + i) for i in changed}),
    )
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=b.ROOT/'output/open-gate-s122'/OUT_NAME)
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
                          width=WIDTH, height=HEIGHT, pasp=None)))


if __name__ == '__main__':
    main()
