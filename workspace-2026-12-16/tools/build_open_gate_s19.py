# SPDX-License-Identifier: GPL-3.0-or-later
"""S19: S18 plus photo-LV post-ISP frame-buffer geometry for 1080p record type 3.

Hardware 2026-10-31: S18 (packets, ISP row and statistics aligned) still turns
the 1080p recording green/purple. emulator/pipeline_consistency_lab.py shows the
remaining conflict: buffer builder 0x10126074 (ids 0x1b/0x20/0x2c) and the crop
helper 0x10125248 pick their rows by state[0]/[0x490..0x492], never by the
readout type, so they still describe 1862x1050, stride 1872, while ISP row 0
delivers 1388x926 (photo LV uses 1390x928, stride 1392).

Two CPU cores run this firmware, so shared state is never modified. Each hook
runs the native builder unchanged, then, only under the S15/S16 condition plus
state[1] == 0, overwrites the output with the native photo-LV (mode 0, area 0)
result. Constants are taken by executing the native builders on the source
image. Stride/end follow the native formula, including the [0x2a16] in
{0x1b, 0x12} case. Code lives only in zero padding of the hardware-loaded
S13 appended block; the module length is unchanged.
The encoder input buffer (0x101271c4) stays 1920x1088: the frame is expected
to be squeezed 3:2 -> 16:9 if pixels arrive at all. Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path
import struct
import sys

import build_z50 as b
from video_profiles_lab import assemble, constant
from z30_extensions.assembly import jump

sys.path.insert(0, str(b.ROOT/'emulator'))
from recording_lab import Context, RAM, load_image  # noqa: E402
from readout_geometry_lab import selector_state  # noqa: E402

SOURCE = b.ROOT/'output/open-gate-s18/EG1630SK.BIN'
SOURCE_SHA = '5272590ccb7f0f64c5c5b158181136d6641875fb56738f5ff0e2e1fae6629a9c'
CROP, CROP_PREFIX = 0x10125248, bytes.fromhex('30b5002313805380')
BUFFER, BUFFER_PREFIX = 0x10126074, bytes.fromhex('2de9f05f04464ff00008')
# Zero padding inside the S13 appended block (loaded and executed on hardware).
COND = (0x11e131f0, 0x48)          # shared condition, before S15 hook 0x11e13238
CROP_WRAP = (0x11e13300, 0x38)     # before S15 trampoline 0x11e13338
CROP_DATA = (0x11e134d4, 0x24)     # crop trampoline + constants, before menu setter 0x11e134f8
BUFFER_TRAMP = (0x11e13410, 0x28)  # after S18 hook, before menu init 0x11e13438
BUFFER_WRAP = (0x11e13778, 0xc0)   # after the third menu label, end of the block
WIDE_STRIDE_FLAGS = (0x1b, 0x12)   # state[0x2a16] values that widen stride (native)


def photo_outputs(image):
    """Native photo-LV (mode 0, area 0, [0x2a16]=0) results of both builders."""
    c = Context(image)
    state, obj, holder = RAM + 0x10000, RAM + 0x8000, RAM + 0x7000
    s = bytearray(selector_state(mode=0))
    c.write(state, bytes(s))
    c.write(RAM, bytes(12))
    c.call(CROP, (state, RAM, RAM + 4))
    crop = bytes(c.u.mem_read(RAM, 12))
    c.write(obj, bytes(0x80))
    c.write(holder, struct.pack('<I', 0x40000000))
    c.word(obj + 4, holder)
    c.call(BUFFER, (obj, state, 0x1b))
    d = bytes(c.u.mem_read(obj, 0x48))
    width, height = struct.unpack_from('<2H', d, 0x1e)
    wide_w, wide_h = struct.unpack_from('<2H', d, 0x44)
    if struct.unpack_from('<I', d, 0x40)[0] != 1 or d[0x18:0x1a] != b'\x02\x00':
        raise ValueError('Unexpected native photo buffer descriptor')
    return dict(crop=crop, head=d[0x18:0x2c], tail=d[0x34:0x48], width=width, height=height,
                stride=(width + 15) & ~15, wide_stride=(max(width, wide_w) + 15) & ~15,
                wide_height=max(height, wide_h) + 2)


def code(source, photo):
    cond = assemble('''
        movs r1,#0;
        ldrb r2,[r0];cmp r2,#1;bne no;
        ldrb r2,[r0,#1];cbnz r2,no;
        ldrb.w r2,[r0,#0x491];cmp r2,#1;bne no;
        ldrb.w r2,[r0,#0x492];cmp r2,#1;bls no;
        ldrb.w r2,[r0,#0x490];cmp r2,#2;bne no;
        add.w r2,r0,#0x1000;ldrb.w r2,[r2,#0x402];cmp r2,#3;bne no;
        movs r1,#1;
        no:mov r0,r1;bx lr;''', COND[0])
    crop_tramp = CROP_PREFIX + jump(CROP_DATA[0] + len(CROP_PREFIX), CROP + len(CROP_PREFIX), 8)
    crop_consts = CROP_DATA[0] + 0x18
    crop_wrap = assemble(f'''
        push {{r4,r5,r6,lr}};mov r4,r0;mov r5,r1;mov r6,r2;
        {constant('r12', CROP_DATA[0] | 1)}blx r12;
        mov r0,r4;bl #{COND[0]};cbz r0,done;
        {constant('r0', crop_consts)}ldm r0,{{r1,r2,r3}};
        str r1,[r5];str r2,[r6];str r3,[r6,#4];
        done:pop {{r4,r5,r6,pc}};''', CROP_WRAP[0])
    buffer_tramp = BUFFER_PREFIX + jump(BUFFER_TRAMP[0] + len(BUFFER_PREFIX), BUFFER + len(BUFFER_PREFIX), 10)
    head_at = BUFFER_WRAP[0] + 0x80
    tail_at = head_at + 0x14
    flags = ''.join(f'cmp r2,#{f};beq wide;' for f in WIDE_STRIDE_FLAGS)
    buffer_wrap = assemble(f'''
        push {{r4,r5,r6,r7,lr}};mov r4,r0;mov r5,r1;mov r6,r2;
        {constant('r12', BUFFER_TRAMP[0] | 1)}blx r12;
        mov r0,r5;bl #{COND[0]};cbz r0,done;
        {constant('r0', head_at)}add.w r1,r4,#0x18;
        ldm r0!,{{r2,r3,r7,r12,lr}};stm r1!,{{r2,r3,r7,r12,lr}};
        add.w r1,r4,#0x34;
        ldm r0!,{{r2,r3,r7,r12,lr}};stm r1!,{{r2,r3,r7,r12,lr}};
        movw r7,#{photo['stride']};movw r3,#{photo['height']};
        cmp r6,#0x20;beq calc;
        add.w r2,r5,#0x2000;ldrb.w r2,[r2,#0xa16];{flags}b calc;
        wide:movw r7,#{photo['wide_stride']};movw r3,#{photo['wide_height']};
        calc:strh r7,[r4,#0x1a];strh r7,[r4,#0x1c];
        cmp r6,#0x2c;beq done;
        ldr r2,[r4,#0x2c];mla r2,r7,r3,r2;adds r2,#0xf;bic r2,r2,#0xf;str r2,[r4,#0x30];
        done:pop {{r4,r5,r6,r7,pc}};''', BUFFER_WRAP[0])
    if len(buffer_wrap) > head_at - BUFFER_WRAP[0]:
        raise ValueError('Buffer wrapper overlaps its constants')
    buffer_block = buffer_wrap.ljust(head_at - BUFFER_WRAP[0], b'\0') + photo['head'] + photo['tail']
    crop_block = crop_tramp.ljust(crop_consts - CROP_DATA[0], b'\0') + photo['crop']
    blocks = [(COND, cond), (CROP_WRAP, crop_wrap), (CROP_DATA, crop_block),
              (BUFFER_TRAMP, buffer_tramp), (BUFFER_WRAP, buffer_block)]
    for (at, size), blob in blocks:
        if len(blob) > size:
            raise ValueError(f'Block at {at:#x} needs {len(blob)} > {size} bytes')
        if source[at-b.BASE:at-b.BASE+size] != bytes(size):
            raise ValueError(f'Padding at {at:#x} is occupied')
    return blocks


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S18 decoded EG')
    if source[CROP-b.BASE:CROP-b.BASE+8] != CROP_PREFIX or source[BUFFER-b.BASE:BUFFER-b.BASE+10] != BUFFER_PREFIX:
        raise ValueError('Builder prologue changed')
    photo = photo_outputs(load_image(SOURCE))
    blocks = code(source, photo)
    edits = [b.Edit(CROP-b.BASE, CROP_PREFIX, jump(CROP, CROP_WRAP[0], 8), 'Crop helper -> photo-LV wrapper'),
             b.Edit(BUFFER-b.BASE, BUFFER_PREFIX, jump(BUFFER, BUFFER_WRAP[0], 10),
                    'Frame-buffer builder -> photo-LV wrapper')]
    edits += [b.Edit(at-b.BASE, bytes(size), blob.ljust(size, b'\0'), f'S19 block {at:#x}')
              for (at, size), blob in blocks]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2)
    restored = bytearray(image)
    allowed = {i for e in edits for i in range(e.offset, e.offset+len(e.expected))}
    for e in edits:
        restored[e.offset:e.offset+len(e.expected)] = e.expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    if bytes(restored) != source or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Reverse patch, size or CRC failed')
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S19', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  inherited='S18: record type 3, full-area packets, ISP row 0, photo-LV statistics',
                  photo_buffer=dict(size=[photo['width'], photo['height']], stride=photo['stride'],
                                    wide_stride=photo['wide_stride'], wide_height=photo['wide_height']),
                  photo_crop_hex=photo['crop'].hex(),
                  blocks={hex(at): len(blob) for (at, _), blob in blocks},
                  reverse_patch_verified=True, camera_verified=False, open_gate_verified=False,
                  recording_started=None, movie_written=False,
                  remaining_unmodeled=['buffer 0x20 takes the native photo layout (kind 2), not the FHD half-height kind 1',
                                       'resizer 0x1b -> encoder 1920x1088 not executed',
                                       'sensor timing, DMA, IRQ, codec completion, MOV/MP4'])
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(args.source.read_bytes())
    report['source_path'] = str(args.source.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
