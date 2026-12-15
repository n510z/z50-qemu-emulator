# SPDX-License-Identifier: GPL-3.0-or-later
"""S15: bounded capture-area experiment on the exact hardware-tested S13 EG.

Inherit S14's FHD readout selector. After the native capture packet builder,
remap area 2 to area 0 in its six type/area packets, only for ordinary FHD
movie state with selected type 3. No shared state or geometry tables are changed.
This does not implement sensor timing, ISP routing, a 3:2 encoder or MOV output.
"""
import argparse
import binascii
import json
from pathlib import Path

import build_z50 as b
import build_safe as safe
from video_profiles_lab import assemble, constant
from z30_extensions.assembly import jump

SOURCE = b.ROOT / 'output/install-safe/EG1630SD.BIN'
SOURCE_SHA = 'b3cb6829f6d1b2f3236670922fffa1247a903ead44d0ce08c89856dc6cdeb894'
PACKET = 0x1007b1c6
PREFIX = bytes.fromhex('2de9f0438946d0f83811')
RESUME = PACKET + len(PREFIX)
# S13 reserves 0x400 bytes before its menu. Reuse verified zero padding;
# existing labels, rate reader and callback keep their addresses and bytes.
HOOK = safe.APPEND + 0x200
TRAMPOLINE = safe.APPEND + 0x300
CAPACITY = 0x200
# Packet-vector index, type offset, area offset; derived from native stores.
AREA_FIELDS = ((0, 0, 1), (1, 2, 3), (2, 0, 1),
               (3, 0, 1), (5, 12, 13), (7, 0, 1))


def payload():
    stores = ''.join(
        f'ldr r1,[r5,#{index * 4}];cmp r1,#0;beq skip{index};'
        f'ldrb r2,[r1,#{kind}];cmp r2,#3;bne skip{index};'
        f'ldrb r2,[r1,#{area}];cmp r2,#2;bne skip{index};'
        f'strb r3,[r1,#{area}];skip{index}:;'
        for index, kind, area in AREA_FIELDS)
    wrapper = assemble(f'''
        push {{r4-r7,lr}};sub sp,#4;mov r4,r0;mov r5,r2;
        {constant('r12', TRAMPOLINE | 1)}blx r12;
        push {{r0-r3,r12,lr}};
        ldr r0,[r4,#0x138];
        ldrb r1,[r0];cmp r1,#1;bne done;
        ldrb r1,[r0,#0x491];cmp r1,#1;bne done;
        ldrb r1,[r0,#0x492];cmp r1,#1;bls done;
        add.w r1,r0,#0x1000;ldrb r1,[r1,#0x402];cmp r1,#3;bne done;
        ldrb r1,[r0,#0x490];cmp r1,#2;bne done;
        movs r3,#0;{stores}
        done:pop {{r0-r3,r12,lr}};add sp,#4;pop {{r4-r7,pc}};
    ''', HOOK)
    if len(wrapper) > TRAMPOLINE - HOOK:
        raise ValueError('Capture wrapper exceeds its reserved slot')
    # Displaced instructions contain no PC-relative operand. Native epilogue
    # returns to the wrapper via the LR saved by this original prologue.
    trampoline = PREFIX + jump(TRAMPOLINE + len(PREFIX), RESUME, 10)
    code = bytearray(CAPACITY)
    code[:len(wrapper)] = wrapper
    code[TRAMPOLINE-HOOK:TRAMPOLINE-HOOK+len(trampoline)] = trampoline
    return bytes(code)


def build(source):
    if b.sha(source) != SOURCE_SHA:
        raise ValueError('Requires exact saved S13 decoded EG, not S14 or a container')
    if binascii.crc_hqx(source, 0):
        raise ValueError('Source EG CRC mismatch')
    if source[PACKET-b.BASE:RESUME-b.BASE] != PREFIX:
        raise ValueError('Capture packet prologue changed')
    if source[HOOK-b.BASE:HOOK-b.BASE+CAPACITY] != bytes(CAPACITY):
        raise ValueError('S13 payload padding is occupied')
    edits = safe.readout_type_edits(source) + [
        b.Edit(PACKET-b.BASE, PREFIX, jump(PACKET, HOOK, len(PREFIX)),
               'Capture packet builder -> guarded full-height area wrapper'),
        b.Edit(HOOK-b.BASE, bytes(CAPACITY), payload(),
               'S15 wrapper and displaced-prologue trampoline in S13 zero padding')]
    image, report = b.apply_patch(source, edits, b'', expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2)
    restored = bytearray(image)
    allowed = {i for e in edits for i in range(e.offset, e.offset+len(e.expected))}
    for e in edits:
        restored[e.offset:e.offset+len(e.expected)] = e.expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    if bytes(restored) != source or len(image) != len(source) or binascii.crc_hqx(image, 0):
        raise ValueError('Reverse patch, length or CRC verification failed')
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:-2]))):
        raise ValueError('Unexpected change outside the patch windows')
    report.update(step='S15', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  source='S13: hardware-tested menu/rates, not open gate',
                  reverse_patch_verified=True, camera_verified=False,
                  open_gate_verified=False, recording_started=None, movie_written=False,
                  hook=hex(HOOK), trampoline=hex(TRAMPOLINE), native_builder=hex(PACKET),
                  area_fields=[dict(vector_index=i, type_offset=t, area_offset=a)
                               for i, t, a in AREA_FIELDS],
                  scope='FHD readout type 3 plus capture packet area 2 -> 0; shared state unchanged',
                  remaining_unmodeled=['sensor readout/timing and IRQ', 'ISP route and resize selection',
                                       'statistics selection remains movie-specific',
                                       'encoder and MOV/MP4 remain 1920x1080',
                                       'pixel delivery, real frame rate and hardware recording'])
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
