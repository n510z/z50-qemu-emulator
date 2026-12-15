# SPDX-License-Identifier: GPL-3.0-or-later
"""S120 = S107 (full-width 3840x2160 Open Gate, pasp 56:65, 3:2 LCD) + complete P4 playback UV fix.

Fixes all three visual issues reported on S119 hardware (2026-11-08):
  1. Right-side glitch strip + unstretched Open Gate on LCD during 4K recording:
     - Live USB capture on S119 (reports/usb-captures/s119-live) proved that with
       T1=3446 and T2=4000, columns 3446..3999 of the 4000-wide Bayer buffer hold
       unwritten pink/white Bayer garbage while unit 0x2020 (0x20202048=0xfa0=4000)
       and IMP0/IMP1 (rect w=3980) scale all 4000 columns to LiveView/LCD, squishing
       Open Gate into the left 86% and showing the pink stripe on the right 14%.
     - S107 keeps T1=4000 (7/5) == T2=4000 (13/8, b=492) == unit 0x2020 (4000) ==
       IMP (4000, rect 3980), filling all 4000 columns with the full 5600-column
       sensor width, while S106's rect_stub (0,38,720,442)->(0,0,720,480) and S107's
       9/2 flat 9-tap preview stretch Open Gate cleanly across 100% of the 3:2 LCD
       during BOTH preview and recording (identical to Photo mode, zero pink band).

  2. Subtle grey stripes / grid in Open Gate footage (P2):
     - Camera filter/grid sweeps (E:\\new\\reports\\filter-sweep.log, grid-encoder.log,
       grid-sweep.log, S115 12s wall FFT) proved that BOTH the ~27.9 px horizontal
       grey ripple (0.98..1.55 / 255) AND the ~13-16 px vertical comb come from
       running T1=3446 narrower than T2=4000 / encoder=3248.
     - With full-width T1=4000 (7/5), T2=4000 (13/8), sensor window start 26 (S97/S102),
       and coded 3840x2160 + pasp 56:65 (S57/S98/S107), both the 27.9 px ripple and
       the 13-16 px vertical comb disappear completely (+18.2% horizontal pixels).

  3. In-camera playback (P4) top purple/green/orange chroma corruption:
     - New 3840x2160 Open Gate clips use native 3840x2160 4K playback (UV offset
       3840*2160 = 0x7e9000 == [0x240704d4]).
     - For existing 3248x2160 Open Gate clips on the SD card (S114-r1 / S119),
       FUN_1051889e -> FUN_104ed6f2 programs hardware H.264 decoder chroma plane
       offset [0x240704d4] = 0x7e9000, whereas FUN_104f4478 (LCD) and FUN_104f447c
       (HDMI) shared body 0x104f4352 computed [sp, #0x24] = Y_base + 3248*2160 =
       Y_base + 0x6b0d00 at 0x104f4426..0x104f442f — reading chroma 0x138300 bytes
       (787 frame lines = top 36.5%) BEFORE the real UV plane!
     - S120 applies S119's 5 0x104f pool/class/mode edits (4096 -> 3248) PLUS a
       10-byte hook at 0x104f4426 that keeps [sp, #0x28] = 3248 as row stride for
       FUN_1046437a while substituting 3840 in the UV plane offset mla when width ==
       3248, yielding UV_base = Y_base + 0x7e9000 on both LCD and HDMI.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s84 as s84
import build_open_gate_s119 as s119
from video_profiles_lab import assemble, constant

SOURCE = (b.ROOT / 'output/open-gate-s107/EG1630VF.BIN',
          'a5d15d2284abd2b63240ef28465d37a381d003f520107d797ac8b7c777bda30d')
WIDTH, HEIGHT = 3840, 2160
LEGACY_OG_WIDTH = 3248
UV_HOOK_AT = 0x104f4426
UV_HOOK_LEN = 10
UV_HOOK_EXPECTED = bytes.fromhex('0a9a089902fb00100990')
UV_HOOK_RESUME = 0x104f4430


def uv_offset_stub(at):
    """Compute [sp,#0x24] = Y_base + (w == 3248 ? 3840 : w) * align16(h), keeping [sp,#0x28] = w."""
    return assemble(f'''
        ldr r2, [sp, #0x28];
        movw r3, #{LEGACY_OG_WIDTH:#x};
        cmp r2, r3;
        bne calc;
        movw r2, #{WIDTH:#x};
        calc:
        ldr r1, [sp, #0x20];
        mla r0, r2, r0, r1;
        str r0, [sp, #0x24];
        {constant('r12', UV_HOOK_RESUME | 1)}
        bx r12;
    ''', at)


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S107 (EG1630VF.BIN)')
    if source[UV_HOOK_AT - b.BASE: UV_HOOK_AT - b.BASE + UV_HOOK_LEN] != UV_HOOK_EXPECTED:
        raise ValueError(f'Unexpected bytes at {UV_HOOK_AT:#x}')

    edits = []
    for at, exp_hex, new_asm, note in s119.PLAYBACK_EDITS:
        exp = bytes.fromhex(exp_hex)
        got = source[at - b.BASE: at - b.BASE + len(exp)]
        if got != exp:
            raise ValueError(f'Unexpected bytes at {at:#x}: {got.hex()} != {exp_hex}')
        new = assemble(new_asm, at)
        if len(new) != 4:
            raise ValueError(f'Assembled instruction at {at:#x} is {len(new)}B, expected 4B')
        edits.append(b.Edit(at - b.BASE, exp, new, note))

    body = source[:-2]
    stub_at = (b.BASE + len(body) + 3) & ~3
    stub_code = dbg.pad4(uv_offset_stub(stub_at))
    append = bytes(stub_at - b.BASE - len(body)) + stub_code
    edits.append(s84.hook_bytes(source, UV_HOOK_AT, UV_HOOK_LEN, stub_at))

    image, patch = b.apply_patch(source, edits, append, expected_sha256=SOURCE[1],
                                 base=b.BASE, capacity=len(body) + len(append))
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')

    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(
        step='S120',
        base='S107 EG1630VF (full-width T1=4000 7/5, T2=4000 13/8, 3840x2160 pasp 56:65, 3:2 LCD)',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        appended_bytes=len(append),
        width=WIDTH,
        height=HEIGHT,
        pasp=[56, 65],
        display_width=round(WIDTH * 56 / 65),
        camera_verified=False,
        open_gate_verified=False,
        p4_playback_fix=dict(
            native_open_gate_width=WIDTH,
            legacy_open_gate_width=LEGACY_OG_WIDTH,
            decoder_uv_offset='0x7e9000',
            uv_hook_site=hex(UV_HOOK_AT),
            uv_hook_stub=hex(stub_at),
            sites=[dict(address=hex(at), old=exp_hex,
                        new=image[at - b.BASE: at - b.BASE + 4].hex(), note=note)
                   for at, exp_hex, _, note in s119.PLAYBACK_EDITS],
        ),
        open_items=[
            'Camera button-record & LCD full-screen verification on S120 (4K30/4K24/1080p + still photo)',
            'In-camera playback verification on new 3840x2160 (pasp 56:65) and existing 3248x2160 clips',
        ],
        changed_offsets=sorted(set(previous['changed_offsets']) |
                               {hex(b.BASE + i) for i in changed}),
    )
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
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          width=WIDTH, height=HEIGHT, pasp=report['pasp'])))


if __name__ == '__main__':
    main()
