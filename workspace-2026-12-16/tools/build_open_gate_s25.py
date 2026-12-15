# SPDX-License-Identifier: GPL-3.0-or-later
"""S25: S24 plus photo-LV geometry for frame buffers 0x22 and 0x24.

Hardware 2026-10-31 (S24, DSC_0035.MOV): even frames are the full 3:2 sensor
area, odd frames are mis-laid-out data that still changes over time. A sweep
of every buffer builder reached through the getter 0x100e4dcc on S24 leaves
two builders whose output still depends on the movie branch: 0x10125b50
(buffer 0x22, geometry helper 0x10125aa4) and 0x10125dda (buffer 0x24, two
planes of 36 and 24 bits per pixel). Both select their rows by state
[0]/[1]/[4]/[0x490..0x492] like the S19 builders, so with readout type 3 they
still describe the movie-band geometry. Two planes per pixel and a per-frame
alternation fit a temporal noise-reduction reference pair; that is a
hypothesis, not established.

As S19: run the native builder unchanged, then only under the shared S19
condition overwrite the geometry fields with the native photo-LV (mode 0,
area 0) result computed at build time. Base addresses stay native. No shared
state is written. The wrappers are appended to the module (S20-S22 showed the
camera loads and executes appended bytes). Unverified on hardware.
"""
import argparse
import binascii
import json
from pathlib import Path
import struct
import sys

import build_z50 as b
import build_open_gate_s19 as s19
from video_profiles_lab import assemble, constant
from z30_extensions.assembly import jump

sys.path.insert(0, str(b.ROOT/'emulator'))
from recording_lab import Context, RAM, load_image  # noqa: E402
from readout_geometry_lab import selector_state  # noqa: E402

SOURCE = b.ROOT/'output/open-gate-s24/EG1630SS.BIN'
SOURCE_SHA = '568bd592ed03e9cded386dc5e8fc4756fd88190cc6577d961016b10a6515dbfa'
BUILDERS = {  # buffer id: (entry, displaced prologue, descriptor field windows)
    0x22: (0x10125b50, bytes.fromhex('2de9f04100250446'), ((0x18, 0x10),)),
    0x24: (0x10125dda, bytes.fromhex('2de9f04704464ff0000a'), ((0x1c, 0x10), (0x30, 0x10))),
}


def photo_fields(image):
    out = {}
    for bid, (entry, _, windows) in BUILDERS.items():
        c = Context(image)
        state, obj, holder = RAM + 0x10000, RAM + 0x8000, RAM + 0x7000
        c.write(state, selector_state(mode=0))  # photo LV, area 0
        c.write(obj, bytes(0x80))
        c.write(holder, struct.pack('<I', 0x40000000))
        c.word(obj + 4, holder)
        c.call(entry, (obj, state, bid))
        d = bytes(c.u.mem_read(obj, 0x80))
        out[bid] = [(at, d[at:at+n]) for at, n in windows]
    return out


def code(append_at, photo):
    blocks, layout, at = b'', {}, append_at
    for bid, (entry, prefix, windows) in BUILDERS.items():
        tramp_at = at
        tramp = prefix + jump(tramp_at + len(prefix), entry + len(prefix),
                              8 if (tramp_at + len(prefix)) % 4 == 0 else 10)
        consts_at = tramp_at + ((len(tramp) + 3) & ~3)
        consts = b''.join(blob for _, blob in photo[bid])
        wrap_at = consts_at + len(consts)
        copies, offset = '', 0
        for field, blob in photo[bid]:
            copies += (f"{constant('r0', consts_at + offset)}add.w r1,r4,#{field};"
                       'ldm r0!,{r2,r3,r12,lr};stm r1!,{r2,r3,r12,lr};')
            offset += len(blob)
        wrap = assemble(f'''
            push {{r4,r5,r6,lr}};mov r4,r0;mov r5,r1;
            {constant('r12', tramp_at | 1)}blx r12;
            mov r0,r5;bl #{s19.COND[0]};cbz r0,done;
            {copies}
            done:pop {{r4,r5,r6,pc}};''', wrap_at)
        block = tramp.ljust(consts_at - tramp_at, b'\0') + consts + wrap
        block = block.ljust((len(block) + 3) & ~3, b'\0')
        layout[hex(bid)] = dict(entry=hex(entry), trampoline=hex(tramp_at), constants=hex(consts_at),
                                wrapper=hex(wrap_at), fields={hex(f): blob.hex() for f, blob in photo[bid]})
        blocks += block
        at += len(block)
    return blocks, layout


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S24 decoded EG')
    for entry, prefix, _ in BUILDERS.values():
        if source[entry-b.BASE:entry-b.BASE+len(prefix)] != prefix:
            raise ValueError(f'Builder prologue changed at {entry:#x}')
    photo = photo_fields(load_image(SOURCE))
    append_at = b.BASE + len(source) - 2
    append, layout = code(append_at, photo)
    edits = [b.Edit(entry-b.BASE, prefix, jump(entry, int(layout[hex(bid)]['wrapper'], 16), len(prefix)),
                    f'Buffer {bid:#x} builder -> photo-LV geometry wrapper')
             for bid, (entry, prefix, _) in BUILDERS.items()]
    image, report = b.apply_patch(source, edits, append, expected_sha256=SOURCE_SHA,
                                 base=b.BASE, capacity=len(source)-2+len(append))
    if len(image) != len(source) + len(append) or binascii.crc_hqx(image, 0):
        raise ValueError('Size or CRC failed')
    allowed = {i for e in edits for i in range(e.offset, e.offset+len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:len(source)-2]))):
        raise ValueError('Unexpected binary difference inside the original module')
    report.update(step='S25', artifact_type='standalone decoded EG module',
                  source_sha256=SOURCE_SHA, sha256=b.sha(image), size=len(image),
                  appended_bytes=len(append), layout=layout,
                  inherited='S24: request type 8 -> sensor mode 19, readout type 3 in preview and record, S15-S19 hooks',
                  hardware_basis='S24 DSC_0035: even frames correct 3:2, odd frames mis-laid-out',
                  camera_verified=False, open_gate_verified=False)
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
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image),
                      'fields': {k: v['fields'] for k, v in layout_of(report).items()}}))


def layout_of(report):
    return report['layout']


if __name__ == '__main__':
    main()
