# SPDX-License-Identifier: GPL-3.0-or-later
"""S57: S54 + 'pasp' box in the MOV video sample entry (correct proportions in players).

S54 (camera-verified 2026-11-01) squeezes the 3:2 sensor into 3840x2160: the
horizontal step is 7/5 (5600 -> 4000), the vertical 13/8 (3686 -> 2268), so each
coded pixel is 56/65 as wide as it is tall. Players need a pixel aspect ratio
to show the right shape. The H.264 SPS has no aspect_ratio_info, and the SPS
bytes are not in EG, but the MOV muxer builds the avc1 sample entry in EG code:

  0x102c23c4 / 0x102c2506  avc1 entry writers: 0x56-byte template, then the box
                           stored at ctx+0x4a0/0x4a4 with tag 'colr' (0x102c2700),
                           then the box at ctx+0x4a8/0x4ac with tag 'gama'
                           (0x102c2708), then avcC; sizes are computed from the
                           stored lengths (limit 0x2710).
  0x102c237c               setter(ctx, colr, colr_len <= 0x40, gama, gama_len <= 0x10)
  0x10294216, 0x102947c6   MOV callers take the 'gama' data from veneer 0x102ce68e
                           -> 0x102ce52e, which returns (NULL, 0): no box written.
                           MP4 passes 0 directly, so MP4 is unchanged.

Patch (sizes and every other byte unchanged):
  0x102c2708  tag 'gama' -> 'pasp' (adr-only, used by the writer alone)
  0x102ce692  veneer b.w 0x102ce522 -> 2-byte b 0x102ce522, freeing the aligned
              word 0x102ce694 for a pointer to appended code
  0x102ce52e  getter -> ldr.w pc,[pc,#0x164] (=0x102ce694); nop; nop
  appended    code: if RAW size register 0x2006850c == 0x0e9015e0 (5600x3728,
              open-gate 4K; camera-read by S37-diag at record stop) return
              (pasp data, 8), else (NULL, 0) like stock (1080p: 5600x1058);
              data hSpacing 56, vSpacing 65 (big-endian)
emulator/s57_pasp_probe.py runs the stock and patched writers natively and
compares the stock entry with the S54 camera file. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
from video_profiles_lab import assemble, constant

RAW_SIZE_REG, OPEN_GATE_RAW = 0x2006850c, 0x0e9015e0
SOURCE = b.ROOT/'output/open-gate-s54/EG1630TR.BIN'
SOURCE_SHA = '94465eae2da600b552236786bc3db934721fe7b702d6d0752af9c71df04631cc'
H_SPACING, V_SPACING = 56, 65
TAG = 0x102c2708
VENEER, FREE_WORD = 0x102ce692, 0x102ce694
GETTER, TAIL, G3 = 0x102ce52e, 0x102ce51c, 0x102ce522
OLD = {TAG: b'gama',
       VENEER: bytes.fromhex('fff746bf'),
       GETTER: bytes.fromhex('002202600a607047'),
       TAIL: bytes.fromhex('03600a607047')}


def build(source):
    if b.sha(source) != SOURCE_SHA or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S54 decoded EG')
    for at, old in OLD.items():
        if source[at-b.BASE:at-b.BASE+len(old)] != old:
            raise ValueError(f'Unexpected bytes at {at:#x}')
    code_at = (b.BASE + len(source) - 2 + 3) & ~3

    def code(data_at):
        return assemble(f'''
            {constant('r2', RAW_SIZE_REG)}ldr r2,[r2];{constant('r3', OPEN_GATE_RAW)}cmp r2,r3;bne none;
            {constant('r3', data_at)}movs r2,#8;str r3,[r0];str r2,[r1];bx lr;
            none:movs r2,#0;str r2,[r0];str r2,[r1];bx lr;''', code_at)
    data_at = (code_at + len(code(code_at + 0x100)) + 3) & ~3
    body = code(data_at)
    append = (bytes(code_at - (b.BASE + len(source) - 2)) + body.ljust(data_at - code_at, b'\0')
              + struct.pack('>II', H_SPACING, V_SPACING))
    veneer = assemble(f'b {G3:#x}', VENEER) + struct.pack('<I', code_at | 1)
    getter = assemble(f'ldr.w pc,[pc,#{FREE_WORD-((GETTER+4)&~3):#x}];nop;nop', GETTER)
    if len(veneer) != 6 or len(getter) != 8:
        raise ValueError('Assembler layout changed')
    edits = [b.Edit(TAG-b.BASE, b'gama', b'pasp', "second sample-entry box tag 'gama' -> 'pasp'"),
             b.Edit(VENEER-b.BASE, source[VENEER-b.BASE:VENEER-b.BASE+6], veneer,
                    'nclx veneer as 2-byte b; aligned word 0x102ce694 = pointer to pasp data'),
             b.Edit(GETTER-b.BASE, OLD[GETTER], getter, 'MOV second-box getter returns (pasp data, 8)')]
    image, report = b.apply_patch(source, edits, append, expected_sha256=SOURCE_SHA, base=b.BASE,
                                  capacity=len(source)-2+len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    if any(x != y and i not in allowed for i, (x, y) in enumerate(zip(source[:-2], image[:len(source)-2]))):
        raise ValueError('Unexpected binary difference')
    report.update(step='S57', artifact_type='standalone decoded EG module', source='S54', source_sha256=SOURCE_SHA,
                  sha256=b.sha(image), size=len(image), appended_bytes=len(append), pasp_code=hex(code_at),
                  pasp_data=hex(data_at), condition=f'[{RAW_SIZE_REG:#x}] == {OPEN_GATE_RAW:#x}',
                  pasp=[H_SPACING, V_SPACING], display_width=round(3840*H_SPACING/V_SPACING),
                  changed_offsets=sorted(hex(i+b.BASE) for i in allowed
                                         if source[i] != image[i]),
                  change="MOV avc1 entry gets pasp 56:65 via the stock second-box ('gama') path; MP4 unchanged",
                  camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build(a.source.read_bytes()); report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
