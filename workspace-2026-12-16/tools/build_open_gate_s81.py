"""S81: S79 + RAM-gated single-IMP experiment for 4K record at width 3446.

S78-S80: at width 3446 both IMPs of the dual job report status 0x2000 (no done bits) after the first
tile column with correct input addresses; the working width 4000 (S80) never raises group-1 events.
The IMP driver treats any masked status without done bits 0x14a0000 as an error and never tests bit 13
separately (same driver constants in Z30/Z6/Z7), so the bit cannot be named from code. S81 asks
whether the fault needs the dual split: 0x100ac084 (dual decision -> cfg+0xcc) returns 0 (single IMP)
only while OVR+0 == 'OVRT' and OVR+0x28 == 'SING'; otherwise its original body runs. The three IMP
callback literals point at new wrappers that log group-1 events when dual OR forced single (S78 logged
dual only). S76 release and S79 prestart snapshots stay dual-only. Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s73 as s73
import build_open_gate_s77 as s77
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s79/EG1630UL.BIN'
EXPECTED = 'ef0446e1198bedafa087f8ec4043c904719f88dbf6d108e254eb24e9ba32ec28'
DECIDE = 0x100ac084                     # dual-IMP decision, 4-aligned: ldr.w pc,[pc] literal at +4
OLD = bytes.fromhex('417b02460020')    # ldrb r1,[r0,#13]; mov r2,r0; movs r0,#0 (+ cmp r1,#0x1a)
RESUME = DECIDE + 8                     # beq #0x100ac0bc, flags from the relocated cmp
SING_OFFSET, SING = 0x28, 0x474e4953    # 'SING' at OVR+0x28 (patch slot 6, unused with 1 patch)
DUAL = 0xc180afec


def decide_code(at):
    return assemble(f'''
        {constant('r1', s73.OVR)}ldr r2,[r1];
        {constant('r12', s73.OVR_MAGIC)}cmp r2,r12;bne orig;
        ldr r2,[r1,#{SING_OFFSET}];{constant('r12', SING)}cmp r2,r12;bne orig;
        movs r0,#0;bx lr;
        orig:ldrb r1,[r0,#13];mov r2,r0;movs r0,#0;
        {constant('r12', RESUME | 1)}cmp r1,#0x1a;bx r12;''', at)


def wrapper_code(at, original, tag):
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        cmp r0,#1;bne done;
        {constant('r3', s73.OVR)}
        ldr r2,[r3];{constant('r12', s73.OVR_MAGIC)}cmp r2,r12;bne done;
        {constant('r12', DUAL)}ldr r2,[r12];cmp r2,#0;bne log;
        ldr r2,[r3,#{SING_OFFSET}];{constant('r12', SING)}cmp r2,r12;bne done;
        log:ldr r2,[r3,#{s77.COUNT_OFFSET}];cmp r2,#{s77.LOG_MAX};bhs done;
        adds r2,#1;str r2,[r3,#{s77.COUNT_OFFSET}];
        {constant('r3', s77.LOG-16)}add r12,r3,r2,lsl #4;
        orr r0,r0,#{tag << 24};str r0,[r12];str r1,[r12,#4];
        {constant('r1', 0x20380360)}ldr r1,[r1];str r1,[r12,#8];
        {constant('r1', 0x203c0360)}ldr r1,[r1];str r1,[r12,#12];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        {constant('r12', original)}bx r12;''', at)


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S79')
    if source[DECIDE-b.BASE:DECIDE-b.BASE+8] != OLD + bytes.fromhex('1a29'):
        raise ValueError('Dual decision prologue mismatch')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    body = source[:-2]; start = (b.BASE+len(body)+3) & ~3
    blobs, edits, layout = [], [], {}
    at = start; code = dbg.pad4(decide_code(at)); blobs.append(code); layout['s81_decide_hook'] = hex(at)
    edits.append(b.Edit(DECIDE-b.BASE, source[DECIDE-b.BASE:DECIDE-b.BASE+8],
                        bytes.fromhex('dff800f0')+struct.pack('<I', at | 1), 'RAM-gated single-IMP decision'))
    for literal, (original, tag) in s77.LITERALS.items():
        old = int(previous['debug_layout'][f's78_wrapper_{literal:#x}'], 0) | 1
        if struct.unpack_from('<I', source, literal-b.BASE)[0] != old:
            raise ValueError('Unexpected S78 literal')
        at = start+sum(map(len, blobs)); layout[f's81_wrapper_{literal:#x}'] = hex(at)
        blobs.append(dbg.pad4(wrapper_code(at, original, tag)))
        edits.append(b.Edit(literal-b.BASE, struct.pack('<I', old), struct.pack('<I', at | 1),
                            'Group 1 IRQ wrapper, dual or forced single'))
    append = bytes(start-b.BASE-len(body))+b''.join(blobs)
    image, patch = b.apply_patch(source, edits, append, expected_sha256=EXPECTED, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report = dict(previous); report.update(patch)
    report.update(step='S81', base='S79 EG1630UL', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False,
                  debug_layout=dict(previous['debug_layout'], **layout),
                  changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE+i) for i in changed}),
                  single_imp=dict(hook=hex(DECIDE), gate=f"OVR 'OVRT' and OVR+{SING_OFFSET:#x} == 'SING'",
                                  effect='dual decision returns 0', disarm='OVR+0 = 0 or battery pull'))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()): p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists(): p.error('Refusing overwrite')
    image, report = build(); out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f: f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f: json.dump(report, f, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image))))


if __name__ == '__main__': main()
