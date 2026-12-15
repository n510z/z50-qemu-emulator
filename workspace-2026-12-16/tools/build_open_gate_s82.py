"""S82 / S82c: wide IMP IRQ journal (all groups, IMP state registers per event).

S78-S81: at width 3446 the IMP reports status 0x2000 without done bits at frame end (dual or single);
at the error the configuration equals the working 4K except size/tiles/stride, while status registers
differ: +0x18 7 -> 1, +0xa4 0 -> 2, IMP0 +0x7c 0 -> 1. The S78/S81 journal kept group 1 only, and the
working S80 control logged nothing, so the normal per-frame sequence is unknown. S82 replaces the three
IMP callback wrappers with one that, while OVR+0 == 'OVRT', appends a 64-byte entry for EVERY callback
(any group) to LOG2 = 0xd0388000 (unused pool 0x1f RAM, used by S48 on camera), at most 256 entries,
count at OVR+0x24 (patch slot 5, unused with one patch). Entry words:
  0 tag<<24|group  1 status  2 [0xc1801ce0] IMP0/1 state bytes  3 [0xc180afec] dual
  4..8 IMP0 +0x18 +0x28 +0x7c +0xa4 +0x360   9..13 IMP1 same   14 [0xc180afd8]   15 resizer lines 0x20069548
Count is reserved before the store (last entry may be partial); reads are not atomic across cores.
S82 = S81 (3446, b override, optional SING single IMP); S82c = S80 (working width 4000, control).
Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s73 as s73
import build_open_gate_s77 as s77
from video_profiles_lab import assemble, constant

VARIANTS = {
    's82': (b.ROOT/'output/open-gate-s81/EG1630UN.BIN',
            'edea37af1e1efd0c7409cb32c0706c7c13225f7751d5be283a03ce54b3c1f862', 's81_wrapper', 'S81 EG1630UN'),
    's82c': (b.ROOT/'output/open-gate-s80/EG1630UM.BIN',
             'c40ae267794c1915593145983636dcafafdf95e73c04cde21753931df54722bd', 's78_wrapper', 'S80 EG1630UM'),
}
LOG2, ENTRY, LOG2_MAX = 0xd0388000, 64, 256
COUNT2_OFFSET = 0x24
IMP_REGS = (0x18, 0x28, 0x7c, 0xa4, 0x360)
STATE, DUAL, SVC_STARTED, RESIZER_LINES = 0xc1801ce0, 0xc180afec, 0xc180afd8, 0x20069548


def wrapper_code(at, original, tag):
    regs = ''
    for unit in (0, 1):
        regs += constant('r1', 0x20380000 + unit*0x40000)
        for n, off in enumerate(IMP_REGS):
            regs += f'ldr r2,[r1,#{off}];str r2,[r12,#{16+unit*20+n*4}];'
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        {constant('r3', s73.OVR)}
        ldr r2,[r3];{constant('r12', s73.OVR_MAGIC)}cmp r2,r12;bne done;
        ldr r2,[r3,#{COUNT2_OFFSET}];cmp.w r2,#{LOG2_MAX};bhs done;
        adds r2,#1;str r2,[r3,#{COUNT2_OFFSET}];
        {constant('r3', LOG2-ENTRY)}add r12,r3,r2,lsl #6;
        orr r0,r0,#{tag << 24};str r0,[r12];str r1,[r12,#4];
        {constant('r1', STATE)}ldr r2,[r1];str r2,[r12,#8];
        {constant('r1', DUAL)}ldr r2,[r1];str r2,[r12,#12];
        {regs}
        {constant('r1', SVC_STARTED)}ldr r2,[r1];str r2,[r12,#56];
        {constant('r1', RESIZER_LINES)}ldr r2,[r1];str r2,[r12,#60];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        {constant('r12', original)}bx r12;''', at)


def build(variant='s82'):
    path, expected, key, base_name = VARIANTS[variant]
    source = path.read_bytes()
    if b.sha(source) != expected or binascii.crc_hqx(source, 0):
        raise ValueError(f'Require exact {base_name}')
    previous = json.loads(path.with_suffix('.json').read_text(encoding='utf8'))
    body = source[:-2]; start = (b.BASE+len(body)+3) & ~3
    blobs, edits, layout = [], [], {}
    for literal, (original, tag) in s77.LITERALS.items():
        old = int(previous['debug_layout'][f'{key}_{literal:#x}'], 0) | 1
        if struct.unpack_from('<I', source, literal-b.BASE)[0] != old:
            raise ValueError('Unexpected callback literal')
        at = start+sum(map(len, blobs)); layout[f's82_wrapper_{literal:#x}'] = hex(at)
        blobs.append(dbg.pad4(wrapper_code(at, original, tag)))
        edits.append(b.Edit(literal-b.BASE, struct.pack('<I', old), struct.pack('<I', at | 1),
                            'Wide IMP IRQ journal wrapper'))
    append = bytes(start-b.BASE-len(body))+b''.join(blobs)
    image, patch = b.apply_patch(source, edits, append, expected_sha256=expected, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(4)}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report = dict(previous); report.update(patch)
    report.update(step='S82' if variant == 's82' else 'S82c', base=base_name, source_path=str(path),
                  source_sha256=expected, base_sha256=expected, sha256=b.sha(image), size=len(image),
                  camera_verified=False, open_gate_verified=False,
                  debug_layout=dict(previous['debug_layout'], **layout),
                  changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE+i) for i in changed}),
                  irq_log2=dict(address=hex(LOG2), entry_bytes=ENTRY, max_entries=LOG2_MAX,
                                count=hex(s73.OVR+COUNT2_OFFSET), gate="OVR+0 == 'OVRT', any group",
                                words=['tag<<24|group', 'status', 'state 0xc1801ce0', 'dual 0xc180afec']
                                + [f'imp{u}+{o:#x}' for u in (0, 1) for o in IMP_REGS]
                                + ['svc 0xc180afd8', 'resizer lines 0x20069548'],
                                tags={'0': 'IMP0 0x100e167f', '1': 'IMP1 single 0x100e15fd', '2': 'IMP1 dual 0x100e159f'},
                                atomic=False, reservation_before_store=True))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant', choices=sorted(VARIANTS), default='s82')
    p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()): p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists(): p.error('Refusing overwrite')
    image, report = build(a.variant); out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f: f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f: json.dump(report, f, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image))))


if __name__ == '__main__': main()
