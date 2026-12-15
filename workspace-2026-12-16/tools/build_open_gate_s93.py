"""S93: S92 plus a USB-armed substitute for the ISP stop interrupt.

Stock 4K stop: CaptureService msg 0x4180041, then one ISP interrupt with status 0x2240 releases FrontEnd
(0x4190008, 0x419000c) and the movie closes. At resizer width != 4000 neither that nor frame-end bit 6 arrives.
The capture callback hook is re-pointed to a stub: on msg 0x4180041, with PRM1 armed and P+0x7ec != 0, it calls
the native ISP dispatcher 0x101165e0(0x41082800, status[8]) with status[0] = P+0x7ec, counting P+0x7f4.
No register is written. Unarmed builds behave as S92. Diagnostic workaround, not a proof the ISP finished.
"""
import argparse
import binascii
import json
import struct
from pathlib import Path
import build_open_gate_s92 as s92

s91=s92.s91
s90=s91.s90
b=s91.b
s84=s91.s84
SOURCE=b.ROOT/'output/open-gate-s92/EG1630V0.BIN'
EXPECTED='1db43517ac13ebdb7ff3af218277ce1cd944e9e3b36b3a517a998fb62cbd1a86'
STOP_MSG=0x4180041
DISPATCH=0x101165e0
STATUS,STOP_HITS=0x7ec,0x7f4
LITERAL=0x10142348


def stub(at,old):
    return s90.assemble(f'''
        push {{r0,r1,r2,r3,r12,lr}};
        {s90.constant('r2',STOP_MSG)}cmp r0,r2;bne done;
        {s90.constant('r1',s84.P)}ldr r2,[r1];{s90.constant('r3',s84.P_MAGIC)}cmp r2,r3;bne done;
        ldr.w r2,[r1,#{STATUS}];cmp r2,#0;beq done;
        ldr.w r3,[r1,#{STOP_HITS}];adds r3,#1;str.w r3,[r1,#{STOP_HITS}];
        sub sp,#32;movs r3,#0;str r2,[sp];str r3,[sp,#4];str r3,[sp,#8];str r3,[sp,#12];
        str r3,[sp,#16];str r3,[sp,#20];str r3,[sp,#24];str r3,[sp,#28];
        {s90.constant('r0',s92.MESSAGE)}mov r1,sp;{s90.constant('r12',DISPATCH|1)}blx r12;
        add sp,#32;
        done:pop {{r0,r1,r2,r3,r12,lr}};{s90.constant('r12',old)}bx r12;''',at)


def build():
    src=SOURCE.read_bytes()
    if b.sha(src)!=EXPECTED or binascii.crc_hqx(src,0):raise ValueError('Exact S92 required')
    old=struct.unpack_from('<I',src,LITERAL-b.BASE)[0]
    manifest=json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    if old!=(int(manifest['frame_journal']['stubs']['msg'],16)|1):raise ValueError('Callback hook literal changed')
    body=len(src)-2;at=(b.BASE+body+3)&~3
    code=s90.dbg.pad4(stub(at,old))
    app=bytes(at-b.BASE-body)+code
    edit=b.Edit(LITERAL-b.BASE,src[LITERAL-b.BASE:LITERAL-b.BASE+4],struct.pack('<I',at|1),'callback hook -> stop stub')
    image,patch=b.apply_patch(src,[edit],app,expected_sha256=EXPECTED,base=b.BASE,capacity=body+len(app))
    changed=[hex(b.BASE+i) for i in range(body) if src[i]!=image[i]]
    report=dict(manifest);report.update(patch)
    report.update(step='S93',base='S92 EG1630V0',source_path=str(SOURCE),source_sha256=EXPECTED,sha256=b.sha(image),size=len(image),
                  camera_verified=False,open_gate_verified=False,changed_offsets=sorted(set(manifest['changed_offsets'])|set(changed)),
                  isp_stop=dict(stub=hex(at),status=hex(s84.P+STATUS),hits=hex(s84.P+STOP_HITS)))
    return image,report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()) or out.exists() or out.with_suffix('.json').exists():p.error('New workspace output required')
    image,report=build();out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('xb') as f:f.write(image)
    with out.with_suffix('.json').open('x',encoding='utf8') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(file=str(out),sha256=report['sha256'],bytes=len(image))))


if __name__=='__main__':main()
