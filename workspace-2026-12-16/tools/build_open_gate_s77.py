# SPDX-License-Identifier: GPL-3.0-or-later
"""S77: S76 + log of the IMP interrupt callbacks (group, status) while the override is armed.

S76 camera snapshot (reports/usb-captures/s76-4k30-b738-r2): the dual IMP job is released from the
error branch of 0x100e1718 (block 0x100e17e4, r5 = 2) after event bit 0x100. That bit is set by the
IMP callbacks 0x100e167e (IMP0) / 0x100e159e, 0x100e15fc (IMP1) for an interrupt of group 1 without
the done bits 0x14a0000; the status word itself is only acknowledged, never stored. Both IMPs had
processed one tile column (0x...360 = 2268 lines << 16 | tile width) when it happened.
The callbacks are registered by 0x100e1718 from three literal words, and nothing else loads them
(exhaustive pc-relative scan 0x100e0800..0x100e1820): 0x100e1818 = 0x100e15fd (IMP1 single),
0x100e181c = 0x100e159f (IMP1 dual), 0x100e1820 = 0x100e167f (IMP0). S77 points them at wrappers
that, only while OVR+0 == 'OVRT', append {tag<<24 | group, status, IMP0 +0x360, IMP1 +0x360}
(16 bytes) to LOG = 0xd0396b00 (count at OVR+0x34, entry n at LOG + 16*n, at most 40), then jump to
the original callback with r0/r1 unchanged. No code bytes change. Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s73 as s73
from video_profiles_lab import assemble, constant

S76 = (b.ROOT/'output/open-gate-s76/EG1630UI.BIN',
       '2004daaf0957be375753898e630272c26477ad6bd7d01f0cd6ce8405b149cb2a')
LITERALS = {0x100e1818: (0x100e15fd, 1), 0x100e181c: (0x100e159f, 2), 0x100e1820: (0x100e167f, 0)}
LOG, LOG_MAX = 0xd0396b00, 40
# The count lives in the FEE3-writable override area (patch slot 9, unused with <= 9 patches),
# because LOG itself holds the boot fill pattern and FEE3 cannot reset it.
COUNT_OFFSET = 0x34


def wrapper_code(at, original, tag):
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        {constant('r3', s73.OVR)}
        ldr r2,[r3];{constant('r12', s73.OVR_MAGIC)}cmp r2,r12;bne done;
        ldr r2,[r3,#{COUNT_OFFSET}];cmp r2,#{LOG_MAX};bhs done;
        adds r2,#1;str r2,[r3,#{COUNT_OFFSET}];
        {constant('r3', LOG - 0x10)}
        add r12,r3,r2,lsl #4;
        orr r0,r0,#{tag << 24};str r0,[r12];
        str r1,[r12,#4];
        {constant('r1', 0x20380360)}ldr r1,[r1];str r1,[r12,#8];
        {constant('r1', 0x203c0360)}ldr r1,[r1];str r1,[r12,#0xc];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        {constant('r12', original)}bx r12;''', at)


def build():
    path, expected = S76
    source = path.read_bytes()
    if b.sha(source) != expected or binascii.crc_hqx(source, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    for address, (value, _) in LITERALS.items():
        if struct.unpack_from('<I', source, address - b.BASE)[0] != value:
            raise ValueError(f'Unexpected literal at {address:#x}')
    body = source[:-2]
    append_at = (b.BASE + len(body) + 3) & ~3
    blobs, layout = [], {}
    for address, (value, tag) in LITERALS.items():
        at = append_at + sum(map(len, blobs))
        layout[address] = at
        blobs.append(dbg.pad4(wrapper_code(at, value, tag)))
    append = bytes(append_at - b.BASE - len(body)) + b''.join(blobs)
    edits = [b.Edit(address - b.BASE, struct.pack('<I', value), struct.pack('<I', layout[address] | 1),
                    f'IMP callback literal {value:#x} -> logging wrapper (tag {tag})')
             for address, (value, tag) in LITERALS.items()]
    image, report = b.apply_patch(source, edits, append, expected_sha256=expected, base=b.BASE,
                                  capacity=len(body) + len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = {e.offset + i for e in edits for i in range(4)}
    changed = [i for i, (x, y) in enumerate(zip(body, image[:len(body)])) if x != y]
    if not set(changed) <= allowed:
        raise ValueError('Unexpected body difference')
    base_manifest = json.loads(path.with_suffix('.json').read_text(encoding='utf-8'))
    report.update({k: base_manifest[k] for k in ('word_ranges', 'ram_ranges', 'gate_setting', 'magic',
                                                 'override', 'snapshot', 'source_path', 'source_sha256')})
    report['debug_layout'] = dict(base_manifest['debug_layout'],
                                  **{f's77_wrapper_{a:#x}': hex(v) for a, v in layout.items()})
    report.update(step='S77', artifact_type='standalone decoded EG module', base='S76 EG1630UI',
                  base_sha256=expected, sha256=b.sha(image), size=len(image),
                  changed_offsets=sorted(set(base_manifest['changed_offsets']) | {hex(i + b.BASE) for i in changed}),
                  irq_log=dict(address=hex(LOG), count=hex(s73.OVR + COUNT_OFFSET), max_entries=LOG_MAX, entry='tag<<24|group, status, imp0+0x360, imp1+0x360',
                               tags={'0': 'IMP0 0x100e167f', '1': 'IMP1 single 0x100e15fd', '2': 'IMP1 dual 0x100e159f'}),
                  camera_verified=False)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite a saved artifact or manifest')
    image, report = build()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open('xb') as f: f.write(image)
    with a.output.with_suffix('.json').open('x', encoding='utf-8') as f: json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image)}))


if __name__ == '__main__':
    main()
