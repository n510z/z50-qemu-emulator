# SPDX-License-Identifier: GPL-3.0-or-later
"""S119 = S114-r1 (camera-proven split-stage 3248x2160 Open Gate) + P4 playback fix.

Camera root-cause proof (2026-11-08):
  1. Why S115..S118 hung on REC requiring battery pull:
     - S115..S117 left IMP rect (3980) and unit 0x2020 (4000) on a 3248 T2 stage,
       aborting IMP1 configuration (reports/usb-captures/20261108-072827-s117-4k30-hang).
     - S118 fixed those 18 bytes, exposing the hardware ISP bit-6 law established in
       S89..S93 (and grid-sweep 3968): whenever T2 +0x1a (0x20069e7c) != 4000, ISP
       per-frame status 0x20068210 bit 6 (0x40) stops firing, frames_in_flight grows
       without bound, and stop/record hangs. Also S116's "finalized" clip (handle
       0x5919006e, mvhd 19:08:58) was an older S114-r1 clip already on the card.
     - Live FEE5 verification on standing S118 (reports/usb-captures/s118-live-fix-testA):
       restoring T2=4000 (b=492), buffer=4000/6000, unit=4000, size=3840x2160, and
       T1=3446/5600 immediately restored clean StartMovieRecord -> ObjectAdded
       (0x59190072 = DSC_0114.MOV, 56.5 MB, 3248x2160 29.97p, 63 frames) ->
       MovieRecordComplete (0xc108) -> D0A4=0 with zero hang.
     - S114-r1 (EG1630VL.BIN, sha256 c115d7f6...) ALREADY has the exact coherent
       split-stage 4000/3446/3248 record & preview pipeline (verified on hardware
       with 12 s / 234 MB button recording in S115 session), without S115..S118's
       unconditional capture journal hooks.

  2. P4 in-camera movie playback fix for 3248x2160 Open Gate clips:
     - Movie playback in 0x104f..0x1051 stores clip width/height in _DAT_c1f6a89c /
       _DAT_c1f6a8a0. FUN_104f4478 / FUN_104f447c already pass dynamic width 3248 and
       UV offset Y + 3248*2160 to display resizer FUN_1046437a.
     - However, five functions in 0x104f check `width == 0x1000 || width == 0xf00`
       (unused Z6/Z7 DCI 4096 or UHD 3840):
         * FUN_104f1600 (0x104f165e: movw sb, #0x1000): pool 11 has only 7 allocated
           4K slots (FUN_104f11ea case 7); fallback 12 pushed 5 NULL pointers -> blink.
         * FUN_104f20d2 (0x104f20d8: cmp.w r1, #0x1000): ring index modulo 7 vs 12.
         * FUN_104f232a (0x104f232a: cmp.w r0, #0x1000): returned 1 (1080p) instead of
           0 (4K), making FUN_1051889e configure H.264 decoder luma size 0x1fe000 and
           slot step 0x2fd000 instead of 0x7e9000 / 0xbdd800 -> 3.3x buffer overflow
           and green/purple chroma corruption.
         * FUN_104f236e (0x104f252e: cmp.w r0, #0x1000) and
           FUN_104f2862 (0x104f29b0: cmp.w r1, #0x1000): display mode 1 (4K) vs 3.
     - Replacing unused `#0x1000` (4096) with `#0xcb0` (3248) at those 5 4-byte Thumb-2
       instructions preserves `#0xf00` (3840x2160) and 1920x1080 / 1280x720 playback
       unchanged while routing 3248x2160 Open Gate clips through the proper 4K pool.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
from video_profiles_lab import assemble

SOURCE = (b.ROOT/'output/open-gate-s114/EG1630VL.BIN',
          'c115d7f62ce1f8da241f4739eb78bce6db8eb269ff59727b0f780f4b4458d899')
WIDTH, HEIGHT = 3248, 2160

# (address, expected_hex, new_asm, note)
PLAYBACK_EDITS = (
    (0x104f165e, '41f20009', f'movw r9, #{WIDTH:#x}',
     'FUN_104f1600: 7-slot 4K decoded pool for width 3248 (replaces unused 4096)'),
    (0x104f20d8, 'b1f5805f', f'cmp.w r1, #{WIDTH:#x}',
     'FUN_104f20d2: decoded ring index modulo 7 for width 3248'),
    (0x104f232a, 'b0f5805f', f'cmp.w r0, #{WIDTH:#x}',
     'FUN_104f232a: return 4K decoder class 0 (0x7e9000 / step 0xbdd800) for 3248x2160'),
    (0x104f252e, 'b0f5805f', f'cmp.w r0, #{WIDTH:#x}',
     'FUN_104f236e: select 4K playback display mode 1 for width 3248'),
    (0x104f29b0, 'b1f5805f', f'cmp.w r1, #{WIDTH:#x}',
     'FUN_104f2862: select 4K playback display mode 1 for width 3248'),
)


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S114-r1 (EG1630VL.BIN)')
    edits = []
    for at, exp_hex, new_asm, note in PLAYBACK_EDITS:
        exp = bytes.fromhex(exp_hex)
        got = source[at-b.BASE:at-b.BASE+len(exp)]
        if got != exp:
            raise ValueError(f'Unexpected bytes at {at:#x}: {got.hex()} != {exp_hex}')
        new = assemble(new_asm, at)
        if len(new) != 4:
            raise ValueError(f'Assembled instruction at {at:#x} is {len(new)}B, expected 4B')
        edits.append(b.Edit(at-b.BASE, exp, new, note))
    body = source[:-2]
    image, patch = b.apply_patch(source, edits, b'', expected_sha256=SOURCE[1],
                                 base=b.BASE, capacity=len(body))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    if not changed <= allowed or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(
        step='S119',
        base='S114-r1 EG1630VL (split-stage T1=3446 / T2=4000 / encoder=3248)',
        source_path=str(SOURCE[0].resolve()),
        source_sha256=SOURCE[1],
        base_sha256=SOURCE[1],
        sha256=b.sha(image),
        size=len(image),
        width=WIDTH,
        height=HEIGHT,
        pasp=None,
        camera_verified=False,
        open_gate_verified=False,
        p4_playback_fix=dict(
            replaced_width=4096,
            preserved_uhd_width=3840,
            open_gate_width=WIDTH,
            sites=[dict(address=hex(at), old=exp_hex,
                        new=image[at-b.BASE:at-b.BASE+4].hex(), note=note)
                   for at, exp_hex, _, note in PLAYBACK_EDITS],
        ),
        open_items=[
            'Camera button-record verification on S119 (4K30/4K24/1080p + still photo)',
            'In-camera playback verification on 3248x2160 and 3840x2160 clips',
        ],
        changed_offsets=sorted(set(previous['changed_offsets']) |
                               {hex(b.BASE+i) for i in changed}),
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
                          width=WIDTH, height=HEIGHT)))


if __name__ == '__main__':
    main()
