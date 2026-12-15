# SPDX-License-Identifier: GPL-3.0-or-later
"""S73: S72 + live override of the 4K vertical-filter record over USB (no reflash per try).

Every 4K width != 4000 build (S63..S72) stalls the resizer at ~8 lines. All kept the T2
vertical-filter parameter b = 492 of the 4000-wide record, while Nikon tables change b with
output width (Z6/Z7 4/1: b = C - 4*W). The rule for 3-tap filters is unknown, so S73 lets the
PC try values live instead of one flash per guess.

1. FEE3 on 0x94FD (S70R service dispatch, 5 PTP params): write ONE word into the 64-byte
   override area OVR (0xd0396000, inside the 0xd0395e00.. scratch S36/S47 used on camera),
   offset param2 (< 0x40, word-aligned), value param3. Gated on setting 0x158e == 1 (movie,
   S70R camera evidence). Nothing else is writable. The response returns offset + read-back.
   A new dispatcher handles only FEE3 and falls back to the S70R dispatcher for all else.
2. Hook at the entry of the vertical resizer writer 0x10115704 (ldr.w pc,[pc] + literal over
   push.w / ldr.w sl, relocated in the trampoline). If OVR+0 == 'OVRT', [r2+0x64] == OVR+4 and
   [r2+0x68] == OVR+8 (record identity a/num and b/den, compared by content), and count OVR+0xc
   <= 11: copy 0x80 bytes of the record to BUF (0xd0396040), apply count halfword patches
   {u16 offset (even, <= 0x7e), u16 value} from OVR+0x10, pass BUF as r2, increment OVR+0x3c.
   Otherwise stock behaviour. RAM is volatile: a power cycle clears the override.
Offsets in the record struct (r2): +0x58 out H, +0x64 a (byte), +0x66 num, +0x68 b, +0x6a den.
Unverified on hardware.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_z50 as b
import build_usb_debug_s69 as dbg
from build_diag_s20 import call
from build_usb_debug_s70r import dispatch_code, GATE_SETTING
from video_profiles_lab import assemble, constant

S72 = (b.ROOT/'output/open-gate-s72/EG1630UE.BIN',
       '3b349a0c45edf6d869aad83b95c1296f8bd73c24aac2be0b860aa96de5333964')
OP_FD_BEGIN = 0x11387ff0            # 94FD begin slot, holds S70R dispatch_fd|1
S70R_DISPATCH_FD = 0x11e13d20
HOOK_AT = 0x10115704
HOOK_OLD = bytes.fromhex('2de9f84fdff8e4a1')   # push.w {r3-fp,lr}; ldr.w sl,[pc,#0x1e4]
RESUME = 0x1011570c
SL_VALUE = 0x20069e70                          # literal loaded by the relocated ldr.w sl
OVR, BUF = 0xd0396000, 0xd0396040
OVR_LEN, MAX_PATCHES = 0x40, 11
OVR_MAGIC = 0x5452564f                         # 'OVRT'
CODE_WRITE = 0xFEE3
RECORD_4K = 0x1136e0dc                         # T2 type 8 record + 0x14 (static, for the PC client)


def write_code(at):
    """FEE3: OVR[param2] = param3; gated, offset < 0x40 and word-aligned."""
    return assemble(f'''
        push {{r4,r5,r6,lr}};sub sp,#0x20;mov r4,r1;ldr r5,[r4,#0x10];ldr r6,[r4,#0x14];
        movs r0,#0;str r0,[sp,#8];str r0,[sp,#0xc];str r0,[sp,#0x10];
        str r0,[sp,#0x14];str r0,[sp,#0x18];
        {dbg.gate_code(setting=GATE_SETTING)}cmp r0,#1;bne gatefail;
        cmp r5,#{OVR_LEN};bhs parmfail;
        ands r0,r5,#3;cmp r0,#0;bne parmfail;
        {constant('r0', OVR)}str r6,[r0,r5];ldr r1,[r0,r5];
        str r5,[sp,#0xc];str r1,[sp,#0x10];
        {constant('r0', dbg.OK)}str r0,[sp,#8];b send;
        gatefail:str r0,[sp,#0xc];{constant('r0', dbg.ERR_GATE)}str r0,[sp,#8];b send;
        parmfail:{constant('r0', dbg.ERR_PARAM)}str r0,[sp,#8];str r5,[sp,#0xc];
        send:mov r0,r4;{constant('r1', dbg.OK)}movs r2,#5;add r3,sp,#8;movs r6,#0;str r6,[sp];
        {call(dbg.SEND_RESP)}
        movs r0,#0;add sp,#0x20;pop {{r4,r5,r6,pc}};''', at)


def hook_code(at):
    return assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        {constant('r3', OVR)}
        ldr r0,[r3];{constant('r1', OVR_MAGIC)}cmp r0,r1;bne done;
        ldr r0,[r3,#4];ldr r1,[r2,#0x64];cmp r0,r1;bne done;
        ldr r0,[r3,#8];ldr r1,[r2,#0x68];cmp r0,r1;bne done;
        ldr r0,[r3,#0xc];cmp r0,#{MAX_PATCHES};bhi done;
        {constant('r1', BUF)}movs r0,#0;
        copy:ldr lr,[r2,r0];str lr,[r1,r0];adds r0,#4;cmp r0,#0x80;blo copy;
        ldr r0,[r3,#0xc];adds r3,#0x10;
        patch:cmp r0,#0;beq applied;
        ldrh r2,[r3];ldrh lr,[r3,#2];
        tst r2,#1;bne skip;cmp r2,#0x7e;bhi skip;
        strh lr,[r1,r2];
        skip:adds r3,#4;subs r0,#1;b patch;
        applied:str r1,[sp,#8];
        {constant('r3', OVR)}ldr r0,[r3,#0x3c];adds r0,#1;str r0,[r3,#0x3c];
        done:pop {{r0,r1,r2,r3,r12,lr}};
        push.w {{r3,r4,r5,r6,r7,r8,r9,r10,r11,lr}};
        {constant('r10', SL_VALUE)}
        {constant('r12', RESUME | 1)}bx r12;''', at)


def load():
    path, expected = S72
    data = path.read_bytes()
    if b.sha(data) != expected or binascii.crc_hqx(data, 0):
        raise ValueError(f'Requires exact saved {path.name}')
    return data


def build():
    source = load()
    if source[HOOK_AT-b.BASE:HOOK_AT-b.BASE+8] != HOOK_OLD:
        raise ValueError('Unexpected resizer writer prologue')
    if struct.unpack_from('<I', source, OP_FD_BEGIN-b.BASE)[0] != S70R_DISPATCH_FD | 1:
        raise ValueError('94FD begin slot does not hold the S70R dispatcher')
    if struct.unpack_from('<I', source, HOOK_AT+8+0x1e4-b.BASE)[0] != SL_VALUE:   # pc-relative literal
        raise ValueError('Relocated literal mismatch')
    body = source[:-2]
    append_at = (b.BASE + len(body) + 3) & ~3
    blobs, layout = [], {}

    def emit(name, factory):
        address = append_at + sum(map(len, blobs))
        layout[name] = address
        blobs.append(dbg.pad4(factory(address)))
    emit('write', write_code)
    emit('dispatch_fd', lambda at: dispatch_code(at, [(CODE_WRITE, layout['write'])], S70R_DISPATCH_FD | 1))
    emit('hook', hook_code)
    append = bytes(append_at - b.BASE - len(body)) + b''.join(blobs)
    edits = [b.Edit(OP_FD_BEGIN-b.BASE, struct.pack('<I', S70R_DISPATCH_FD | 1),
                    struct.pack('<I', layout['dispatch_fd'] | 1), '94FD begin -> FEE3 dispatcher'),
             b.Edit(HOOK_AT-b.BASE, HOOK_OLD,
                    bytes.fromhex('dff800f0') + struct.pack('<I', layout['hook'] | 1),
                    'vertical resizer writer entry -> override hook')]
    image, report = b.apply_patch(source, edits, append, expected_sha256=b.sha(source), base=b.BASE,
                                  capacity=len(body) + len(append))
    if binascii.crc_hqx(image, 0):
        raise ValueError('CRC failed')
    allowed = {e.offset + i for e in edits for i in range(len(e.expected))}
    changed = [i for i, (x, y) in enumerate(zip(body, image[:len(body)])) if x != y]
    if not set(changed) <= allowed:
        raise ValueError('Unexpected body difference')
    base_manifest = json.loads(S72[0].with_suffix('.json').read_text(encoding='utf-8'))
    debug_layout = dict(base_manifest['debug_layout'])
    debug_layout.update({f's73_{k}': hex(v) for k, v in layout.items()})
    report.update(step='S73', artifact_type='standalone decoded EG module',
                  source_path=str(S72[0].resolve()), base='S72 EG1630UE', base_sha256=b.sha(source),
                  sha256=b.sha(image), size=len(image), appended_bytes=len(append),
                  changed_offsets=[hex(i + b.BASE) for i in changed],
                  debug_layout=debug_layout, word_ranges=base_manifest['word_ranges'],
                  ram_ranges=base_manifest['ram_ranges'], gate_setting=base_manifest['gate_setting'],
                  magic=base_manifest['magic'],
                  override=dict(area=hex(OVR), length=OVR_LEN, buffer=hex(BUF), magic=hex(OVR_MAGIC),
                                write_subcommand=hex(CODE_WRITE), max_patches=MAX_PATCHES,
                                record_4k=hex(RECORD_4K), hit_counter=hex(OVR + 0x3c)),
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
    print(json.dumps({'artifact': str(a.output), 'sha256': b.sha(image), 'layout': report['debug_layout']}))


if __name__ == '__main__':
    main()
