# SPDX-License-Identifier: GPL-3.0-or-later
"""S70R: read-only debugger with measured movie predicate and data-phase recheck.

Deliberately distinct from the proposed S70 write debugger. Built from the exact
S57 reference, preserving every stock service record and all video/photo code.
No write command, injected task, service entry, NVRAM operation or update hook.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path

import build_usb_debug_s69 as base
from build_diag_s20 import call
from video_profiles_lab import assemble, constant

GATE_SETTING = 0x158e
MAGIC = 0x53373052
OP_TABLE = 0x11387fe0
PATCH_POINTS = {OP_TABLE+0x10:0x1053d677,
                OP_TABLE+2*0x1c+0x10:0x1053d69f,
                OP_TABLE+2*0x1c+0x14:0x1053d6a5}


def read_data_code(at,chk_at,ranges_at,gate_setting):
    # Begin and data are separate PTP phases: the mode or request context may
    # have changed. Validate AGAIN before touching any requested source bytes.
    return assemble(f'''
        push {{r4,r5,r6,lr}};sub sp,#0x20;mov r4,r1;
        ldr r5,[r4,#0x10];ldr r6,[r4,#0x14];
        {base.gate_code(setting=gate_setting)}cmp r0,#1;bne gatefail;
        cmp r6,#0;beq parmfail;
        {constant('r0',base.MAX_LEN)}cmp r6,r0;bhi parmfail;
        mov r0,r5;mov r1,r6;{constant('r2',ranges_at)}{call(chk_at)}
        cmp r0,#0;beq parmfail;
        mov r0,r4;mov r1,r5;mov r2,r6;{constant('r3',5000)}{call(base.SEND_DATA)}
        mov r6,r0;cmp r0,#0;beq sendfail;
        {constant('r0',base.OK)}movs r2,#0;b response;
        sendfail:{constant('r0',base.ERR_SEND)}b failed;
        gatefail:{constant('r0',base.ERR_GATE)}b failed;
        parmfail:{constant('r0',base.ERR_PARAM)}
        failed:movs r6,#0;movs r2,#1;
        response:str r0,[sp,#8];str r2,[sp];movs r0,#0;
        str r0,[sp,#0xc];str r0,[sp,#0x10];str r0,[sp,#0x14];str r0,[sp,#0x18];
        mov r0,r4;{constant('r1',base.OK)}movs r2,#5;add r3,sp,#8;{call(base.SEND_RESP)}
        mov r0,r6;add sp,#0x20;pop {{r4,r5,r6,pc}};''',at)


def dispatch_code(at,targets,fallback):
    # Preserve all original arguments on fallback, including r2/r3. We only
    # recognize our exact subcommands; F001/F02E/unknown stay behind Nikon's
    # unmodified service precondition. r0=opaque, r1=request, code at request+c.
    checks=''.join(f"{constant('r3',code)}cmp r2,r3;beq own{i};" for i,(code,_) in enumerate(targets))
    branches=''.join(f"own{i}:pop {{r2,r3}};{constant('r12',target|1)}bx r12;" for i,(_,target) in enumerate(targets))
    # Own protocol always has five parameters (PTP length 12+5*4). Malformed
    # containers retain native validation instead of reading absent parameters.
    return assemble(f'push {{r2,r3}};ldr r2,[r1];cmp r2,#32;bne stock;'
                    f'ldrh r2,[r1,#0xc];{checks}'
                    f"stock:pop {{r2,r3}};{constant('r12',fallback)}bx r12;{branches}",at)


def build(source):
    if base.b.sha(source)!=base.SOURCE_SHA or binascii.crc_hqx(source,0):
        raise ValueError('Requires exact saved S57 decoded EG')
    for address,expected in PATCH_POINTS.items():
        if struct.unpack_from('<I',source,address-base.b.BASE)[0]!=expected:
            raise ValueError(f'Unexpected operation table at {address:#x}')
    stock,count=base.read_table(source)
    if count!=161 or any(r[0] in (base.CODE_READ,base.CODE_PROBE,base.CODE_WORDS) for r in stock):
        raise ValueError('Unexpected stock subcommand table')
    body=source[:-2]
    append_at=(base.b.BASE+len(body)+3)&~3
    word_ranges_at=append_at
    ram_ranges_at=word_ranges_at+len(base.ranges_bytes(base.WORD_RANGES))
    code_at=ram_ranges_at+len(base.ranges_bytes(base.RAM_RANGES))
    blobs=[]; layout={'table':base.TABLE,'word_ranges':word_ranges_at,'ram_ranges':ram_ranges_at}
    def emit(name,factory):
        address=code_at+sum(map(len,blobs))
        layout[name]=address
        blobs.append(base.pad4(factory(address)))
    emit('chk',base.chk_code)
    emit('probe',lambda at:base.probe_code(at,GATE_SETTING,MAGIC))
    emit('words',lambda at:base.words_code(at,layout['chk'],word_ranges_at,GATE_SETTING))
    emit('read_begin',lambda at:base.read_begin_code(at,layout['chk'],ram_ranges_at,GATE_SETTING))
    emit('read_data',lambda at:read_data_code(at,layout['chk'],ram_ranges_at,GATE_SETTING))
    emit('dispatch_fd',lambda at:dispatch_code(at,[(base.CODE_PROBE,layout['probe']),
                                                  (base.CODE_WORDS,layout['words'])],0x1053d677))
    emit('dispatch_ff_begin',lambda at:dispatch_code(at,[(base.CODE_READ,layout['read_begin'])],0x1053d69f))
    emit('dispatch_ff_data',lambda at:dispatch_code(at,[(base.CODE_READ,layout['read_data'])],0x1053d6a5))
    append=(bytes(append_at-base.b.BASE-len(body))+base.ranges_bytes(base.WORD_RANGES)
            +base.ranges_bytes(base.RAM_RANGES)+b''.join(blobs))
    edits=[base.b.Edit(address-base.b.BASE,expected.to_bytes(4,'little'),
                       (layout[name]|1).to_bytes(4,'little'),f'private read-only dispatch: {name}')
           for (address,expected),name in zip(PATCH_POINTS.items(),('dispatch_fd','dispatch_ff_begin','dispatch_ff_data'))]
    image,report=base.b.apply_patch(source,edits,append,expected_sha256=base.SOURCE_SHA,
                                  base=base.b.BASE,capacity=len(body)+len(append))
    allowed={address+i for address in PATCH_POINTS for i in range(4)}
    changed=[base.b.BASE+i for i,(a,b) in enumerate(zip(body,image)) if a!=b]
    if not set(changed)<=allowed or binascii.crc_hqx(image,0):
        raise ValueError('Unexpected body edits or CRC')
    report.update(step='S70R-read-only',source='S57',source_sha256=base.SOURCE_SHA,
                  sha256=base.b.sha(image),size=len(image),changed_offsets=[hex(x) for x in changed],
                  debug_layout={k:hex(v) for k,v in layout.items()},stock_records=count,
                  word_ranges=[[hex(a),hex(b)] for a,b in base.WORD_RANGES],
                  ram_ranges=[[hex(a),hex(b)] for a,b in base.RAM_RANGES],
                  gate_setting=hex(GATE_SETTING),magic=hex(MAGIC),
                  camera_verified=False,read_only=True,data_phase_revalidates=True,
                  gate_evidence='D1A6 photo=0/movie=1 on S69; native getter 1034ea6e -> setting 158e',
                  change='S57 + three operation-table wrappers for exact FEE0/FEE1/FEE2 only; stock subcommand table unchanged; movie predicate 158e; data-phase revalidation',
                  s69_defect='94FD uses begin/data slots +10/+14, not +c. Native 10347c1c rejects behind service precondition before custom lookup handlers execute.',
                  rollback='Stock firmware-update path and all 161 service records are unchanged. Hardware rollback not tested.')
    return image,report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,default=base.SOURCE)
    p.add_argument('--output',type=Path,required=True)
    a = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    if not a.output.resolve().is_relative_to(root):
        p.error('Artifact must stay inside the emulator workspace')
    if a.output.exists() or a.output.with_suffix('.json').exists():
        p.error('Refusing to overwrite an existing image or manifest')
    image,report = build(a.source.read_bytes())
    report['source_path'] = str(a.source.resolve())
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_bytes(image)
    a.output.with_suffix('.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(artifact=str(a.output),sha256=report['sha256'],bytes=len(image))))


if __name__=='__main__':
    main()
