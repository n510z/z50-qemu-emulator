# SPDX-License-Identifier: GPL-3.0-or-later
"""S115 = S114-r1 + the P2 beat-free resizer plan baked + the P4 RAM journal.

P2 (grid, measured on camera 2026-11-07): the S114-r1 chain runs the resizer at
T1 out 3446 while the encoder/IMP1 cascade is 3248 wide; the fractional
3446->3248 resample is the measured 13-16 px comb (prediction 3248/198 = 16.4).
Fix: make the resizer output width equal the encoder width so the final cascade
runs 1:1. The camera-proven 13/8 filter banks are kept; only geometry moves:
  T1 +0x170 out W 3446 -> 3248, +0x172 in W 5600 -> 5278 (= 3248*13/8, the
      Nikon convention in_w == out_w*num/den; ~5.7% horizontal FOV cost),
  T2 +0x1a out W 3446 -> 3248, +0x7c b 492 -> 826 (the camera-fit 4/9 line
      b = round(492 + (4000-W)*4/9), exact at 4000/492, 3968/506, 3446/738,
      3440/741; HYPOTHESIS at 3248 until the camera run - the FEE3/FEE5 live
      overrides can sweep it without a reflash),
  s84 buffer-stub stock fallback 6000/4000/2268 -> 4880/3248/2268 (stride
      (W*3/2+15)&~15), frame-size literal 0xcfa440 -> STRIDE*2268,
  ISP row 5 width halfwords (-0/-0x10/-0x18) by delta -198,
  quarter tables 861/430 -> 812/406 (W/4, W/8).
Encoder width, mode rows and the 7 width stubs stay 3248 as in S114-r1.

P4 (playback): USB attach exits playback on this firmware, so registers cannot
be sampled during playback. S115 adds a boot-armed RAM ring journal (no card
I/O): every output-descriptor build (0x101244aa), T1 horizontal writer
(0x10115578) and IMP size writer (0x10111050) appends one 16-byte slot
{r0, r1, seq, tag} to RING 0xd03a0000 (16 KiB, inside the FEE0-whitelisted
0xc0000000-0xd1000000 range). After playback, attach USB and read the ring
with FEE0. Volatile: a power cycle clears it. Hooks are unconditional (all
modes journal); passthrough is byte-equivalent (prologue re-emitted, flags
restored by the re-executed prologue).

Both P2 values remain live-testable on the STANDING S114-r1 via
tools/z50_usb/z50_params.py arm --width 3248 --in-width 5278 --b 826
--size-from-width BEFORE this build is flashed. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

import build_z50 as b
from video_profiles_lab import assemble, constant

SOURCE = (b.ROOT/'output/open-gate-s114/EG1630VL.BIN',
          'c115d7f62ce1f8da241f4739eb78bce6db8eb269ff59727b0f780f4b4458d899')
WIDTH, IN_W, FILTER_B = 3248, 5278, 826
STRIDE = (WIDTH*3//2+15) & ~15          # 4880
FRAME = STRIDE*2268
DELTA = WIDTH - 3446                    # -198
RING, RING_LEN, RING_MAGIC = 0xd03a0000, 0x4000, 0x314a3450   # 'P4J1'
RING_SLOTS = (RING_LEN - 16)//16 - 1    # 1022 (header word 12 reserved)

HALFWORDS = {
    0x1136d2bc: ('T1 +0x170 out W', 3446, WIDTH),
    0x1136d2be: ('T1 +0x172 in W', 5600, IN_W),
    # S114-r1 carries T2 stage out W 4000 (the 3446 edit existed only in the
    # S62..S83 branch): the standing chain ran T1 3446 / stage 4000 / encoder
    # 3248 - three disagreeing widths. S115 aligns all three at 3248.
    0x1136e0e2: ('T2 +0x1a out W', 4000, WIDTH),
    0x1136e144: ('T2 +0x7c line-buffer b', 492, FILTER_B),
}
QUARTERS = ((0x113690e8, 861, WIDTH//4), (0x11369160, 430, WIDTH//8))
ROW5_EG = 0x11e07e64                    # scatter-copied to 0xc18fa7b0 at boot
MOVW_STOCK = {0x11e147c2: ('r2', 6000, STRIDE), 0x11e147c6: ('r1', 4000, WIDTH)}
FRAME_LITERAL = 0x101247ac
# site, original prologue bytes (PC-independent), resume, journal tag, prologue asm.
# The trampoline (nop pad to 4-align + ldr.w pc,[pc,#0] + literal) replaces
# len(prologue_bytes) bytes; the stub re-executes exactly those instructions.
HOOKS = (
    (0x10115578, '2de9f04701280c46', 0x10115580, 1,
     'push.w {r4,r5,r6,r7,r8,sb,sl,lr};cmp r0,#1;mov r4,r1;'),
    (0x10111050, '70b505460e460846', 0x10111058, 2,
     'push {r4,r5,r6,lr};mov r5,r0;mov r6,r1;mov r0,r1;'),
    # 0x101244aa is 2-aligned only: nop pad, 10 replaced bytes.
    (0x101244aa, '2de9f05f044602220326', 0x101244b4, 3,
     'push.w {r4,r5,r6,r7,r8,sb,sl,fp,ip,lr};mov r4,r0;movs r2,#2;movs r6,#3;'),
)
JUMP = bytes.fromhex('dff800f0')        # ldr.w pc,[pc,#0] at a 4-aligned site
NOP = bytes.fromhex('00bf')


def journal_code(at, tag, resume, prologue_asm):
    """Append one {orig r0, orig r1, seq, tag} slot; then the relocated
    prologue and a jump back. Everything the stub touches is stacked."""
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        {constant('r3', RING)}
        ldr r2,[r3];{constant('r1', RING_MAGIC)}cmp r2,r1;beq jinit;
        str r1,[r3];movs r2,#0;str r2,[r3,#4];str r2,[r3,#8];str r2,[r3,#12];
        jinit:ldr r1,[r3,#4];movw r2,#{RING_SLOTS};cmp r1,r2;bhi jdrop;
        lsls r1,r1,#4;adds r1,r1,r3;adds r1,#16;
        ldr r2,[sp];str r2,[r1];
        ldr r2,[sp,#4];str r2,[r1,#4];
        ldr r2,[r3,#8];str r2,[r1,#8];
        movs r2,#<tag>;str r2,[r1,#12];
        ldr r2,[r3,#4];adds r2,#1;str r2,[r3,#4];
        jdrop:ldr r2,[r3,#8];adds r2,#1;str r2,[r3,#8];
        pop {{r0,r1,r2,r3,r12,lr}};
        {prologue_asm}
        {constant('r12', resume | 1)}bx r12;'''.replace('#<tag>', f'#{tag}'), at)


def load():
    path, expected = SOURCE
    data = path.read_bytes()
    if b.sha(data) != expected or binascii.crc_hqx(data, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    return data


def build():
    source = load()
    edits = []
    for at, (what, old, new) in HALFWORDS.items():
        got = struct.unpack_from('<H', source, at-b.BASE)[0]
        if got != old:
            raise ValueError(f'{what} at {at:#x}: {got} != {old}')
        edits.append(b.Edit(at-b.BASE, struct.pack('<H', old), struct.pack('<H', new), what))
    for base, old, new in QUARTERS:
        for row in range(5):
            at = base + 4*row
            got = struct.unpack_from('<H', source, at-b.BASE)[0]
            if got != old:
                raise ValueError(f'quarter row {row} at {at:#x}: {got} != {old}')
            edits.append(b.Edit(at-b.BASE, struct.pack('<H', old), struct.pack('<H', new),
                                f'quarter {old} -> {new}'))
    for off in (0, 0x10, 0x18):
        at = ROW5_EG + off
        old = struct.unpack_from('<H', source, at-b.BASE)[0]
        if old + DELTA <= 0:
            raise ValueError(f'row5 halfword at {at:#x} too small')
        edits.append(b.Edit(at-b.BASE, struct.pack('<H', old), struct.pack('<H', old + DELTA),
                            f'ISP row5 +{off:#x} width {old} -> {old + DELTA}'))
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for at, (reg, old, new) in MOVW_STOCK.items():
        ins = next(cs.disasm(source[at-b.BASE:at-b.BASE+4], at))
        if ins.mnemonic != 'movw' or ins.op_str != f'{reg}, #{old:#x}':
            raise ValueError(f'Unexpected instruction at {at:#x}: {ins.mnemonic} {ins.op_str}')
        code = assemble(f'movw {reg},#{new}', at)
        if len(code) != 4:
            raise ValueError('movw must stay 4 bytes')
        edits.append(b.Edit(at-b.BASE, source[at-b.BASE:at-b.BASE+4], code,
                            f's84 buffer stock {reg} {old} -> {new}'))
    old_frame = struct.unpack_from('<I', source, FRAME_LITERAL-b.BASE)[0]
    if old_frame != 0xcfa440:
        raise ValueError(f'Unexpected frame-size literal: {old_frame:#x}')
    edits.append(b.Edit(FRAME_LITERAL-b.BASE, struct.pack('<I', old_frame),
                        struct.pack('<I', FRAME), f'frame size {old_frame:#x} -> {FRAME:#x}'))

    body = source[:-2]
    append_at = (b.BASE + len(body) + 3) & ~3
    blobs, layout = [], {}

    def emit(name, factory):
        address = append_at + sum(map(len, blobs))
        layout[name] = address
        blobs.append(factory(address))

    for site, old_hex, resume, tag, prologue_asm in HOOKS:
        old = bytes.fromhex(old_hex)
        if source[site-b.BASE:site-b.BASE+len(old)] != old:
            raise ValueError(f'Unexpected prologue at {site:#x}')
        pad = NOP if site & 2 else b''
        if (len(old) - len(pad)) % 4 or len(pad) + len(JUMP) + 4 > len(old):
            raise ValueError(f'Hook geometry at {site:#x} does not fit')
        name = 'hook_%x' % site
        emit(name, lambda at, r=resume, t=tag, p=prologue_asm:
             journal_code(at, t, r, p))
        jump = (pad + JUMP + struct.pack('<I', layout[name] | 1))
        jump += NOP * ((len(old) - len(jump)) // 2)
        edits.append(b.Edit(site-b.BASE, old, jump, f'journal hook at {site:#x}'))

    append = bytes(append_at - b.BASE - len(body)) + b''.join(blobs)
    image, patch = b.apply_patch(source, edits, append, expected_sha256=b.sha(source),
                                 base=b.BASE, capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if source[i] != image[i]}
    expected_len = len(body) + len(append) + 2      # apply_patch recomputes the trailer
    if not changed <= allowed or len(image) != expected_len or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    previous = json.loads(SOURCE[0].with_suffix('.json').read_text(encoding='utf8'))
    report = dict(previous)
    report.update(patch)
    report.update(step='S115', base='S114-r1 EG1630VL', source_path=str(SOURCE[0].resolve()),
                  source_sha256=SOURCE[1], base_sha256=SOURCE[1], sha256=b.sha(image),
                  size=len(image), camera_verified=False, open_gate_verified=False,
                  width=WIDTH, height=2160, pasp=None,
                  p2=dict(plan='T1 out == encoder width (1:1 final cascade)',
                          t1_out_w=WIDTH, t1_in_w=IN_W, step='13/8 (coefficients unchanged)',
                          t2_out_w=WIDTH, t2_b=FILTER_B,
                          b_rule='round(492 + (4000-W)*4/9) [HYPOTHESIS until camera run]',
                          stride=STRIDE, frame_size=hex(FRAME),
                          live_test='z50_params.py arm --width 3248 --in-width 5278 --b 826 --size-from-width'),
                  p4_journal=dict(ring=hex(RING), length=hex(RING_LEN), magic=hex(RING_MAGIC),
                                  slots=RING_SLOTS, slot_bytes=16,
                                  layout='{u32 r0, u32 r1, u32 seq, u32 tag}',
                                  tags=dict(t1_writer=1, imp_size=2, output_descriptor=3),
                                  hooks={hex(s): hex(layout['hook_%x' % s]) for s, *_ in HOOKS},
                                  read='FEE0 bulk read after playback (USB attach exits playback; RAM survives)'),
                  open_items=['P2 camera verification (live arm first, then this build)',
                              'P4 playback analysis from the ring journal',
                              'P3 residual 7.14/8.27'],
                  debug_layout=dict(previous['debug_layout'],
                                    **{f's115_hook_{k}': hex(v) for k, v in
                                       ((hex(s)[2:], layout['hook_%x' % s]) for s, *_ in HOOKS)}),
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
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image),
                          stride=STRIDE, frame=hex(FRAME), ring=hex(RING))))


if __name__ == '__main__':
    main()
