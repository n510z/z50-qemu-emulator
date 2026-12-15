"""Native S84+ parameter consumers, IMP rectangle and pyramid geometry contracts.

Actual selected EG bytes execute in Unicorn. Explicit fixture: 4K record state,
scratch descriptors, optional USB RAM parameter plan. No IRQ, pixels, codec or SD.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'tools/z50_usb')]
from z50_native import Context,RAM
from z50_params import parameter_set,plan,P
from blind_check_lab import load_c_models_lib
import pyramid_contract


def inspect(image,params=None):
    c=Context(image);c.map(P,0x1000);c.write(P,bytes(0x1000))
    c.map(0x20380000,0x80000)
    if params:
        for a,v in plan(params):c.map(a,4);c.word(a,v)
    state=RAM+0x4000;desc=RAM+0x8000;ctx=RAM+0xa000;parent=RAM+0xb000
    st=bytearray(0x4000);st[0]=1;st[0x491]=2;st[0x492]=2;c.write(state,st)
    t1=c.call(0x10100efa,(8,0));t2=c.call(0x10100f24,(8,0))
    width=struct.unpack('<H',c.u.mem_read(t1+0x170,2))[0]
    # T2 +0x1a (0x20069e7c) is what the buffer and the pyramid producer follow; T1 may be narrower (S93 split).
    t2_width=struct.unpack('<H',c.u.mem_read(t2+0x1a,2))[0]
    height=struct.unpack('<H',c.u.mem_read(t2+0x6c,2))[0]
    c.call(0x101244aa,(desc,state))
    stride,bw,bh=struct.unpack('<3H',c.u.mem_read(desc+2,6))
    c.call(0x10125aa4,(desc+0x100,state))
    qw,qh,qs=struct.unpack('<3H',c.u.mem_read(desc+0x102,6))
    c.word(desc+0x204,desc+0x300);c.word(desc+0x300,0x88000000)
    # Native memset and full 0x24 descriptor builder execute, no helper stub.
    c.call(0x10125dda,(desc+0x200,state))
    ew,eh,es=struct.unpack('<3H',c.u.mem_read(desc+0x232,6))
    c.word(ctx+0x28,parent);c.word(parent+0x138,state)
    unit=c.call(0x100bb344,(ctx,))
    unit_w=struct.unpack('<H',c.u.mem_read(unit+0x18,2))[0]
    # The 4K output rectangle comes from the actual selected ROM table.
    # Descriptor field order differs from table: y,h,x,w.
    w,h=struct.unpack('<HH',image[0x11369494-0x10020000:0x11369498-0x10020000])
    x,y=struct.unpack('<HH',image[0x113694a8-0x10020000:0x113694ac-0x10020000])
    c.write(desc+0x400,struct.pack('<4H',y,h,x,w));c.write(ctx+4,b'\0')
    c.call(0x10111910,(ctx,desc+0x400))
    ry=c.read_word(0x20380400);rx=c.read_word(0x2038040c)
    lib=load_c_models_lib();m=lib.z50_v6_alloc()
    try:
        for off,val in ((0x48,(bw<<16)|bh),(0x400,ry),(0x40c,rx)):
            lib.z50_v6_mmio_write(m,0x20380000+off,4,val)
        imp_error=lib.z50_v6_get_u32(m,b'imp_observed_error_flag')
    finally:lib.z50_v6_free(m)
    hazards=[]
    if imp_error:hazards.append('imp_output_rectangle_exceeds_input')
    if (bw,bh)!=(t2_width,height):hazards.append('resizer_imp_raster_mismatch')
    if unit_w!=bw:hazards.append('unit2020_input_width_mismatch')
    pyramid=pyramid_contract.check(t2_width,qw,ew)
    if pyramid['hazards']:hazards.append('pyramid_width_mismatch')
    if qs<((qw*36+7)//8) or es<ew*3:hazards.append('pyramid_stride_too_small')
    # T1 narrower than T2: buffer columns T1..T2 are never written (LCD band while recording); legal since S93.
    residuals=['unwritten_buffer_columns'] if width<t2_width else []
    return dict(sha256=hashlib.sha256(image).hexdigest(),
                fixture='4K type8 area0 state; scratch descriptors; output rectangle table row0 selected by harness',
                selected_t1=hex(t1),selected_t2=hex(t2),resizer=[width,height],t2_width=t2_width,
                pyramid=pyramid,residuals=residuals,
                buffer=[bw,bh,stride],imp_rect=[rx&65535,ry>>16,rx>>16,ry&65535],
                unit2020_width=unit_w,quarter=[qw,qh,qs],eighth=[ew,eh,es],
                hazards=hazards,prediction='configuration_conflict' if hazards else 'no_conflict_in_executed_stages',
                recording_verified=False,recording_outcome='unknown',
                unexecuted=['unit20203000 command execution','IMP pixels and IRQ','final scaler','encoder','mux/SD finalization'])


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--firmware',type=Path,required=True)
    p.add_argument('--from',dest='source',type=Path);p.add_argument('--width',type=int)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    ps=parameter_set(a.source,width=a.width) if a.source else None
    try:r=inspect(a.firmware.read_bytes(),ps)
    except Exception as exc:r=dict(prediction='emulation_error',error=repr(exc),recording_verified=False)
    a.output.write_text(json.dumps(r,indent=2)+'\n',encoding='utf8');print(json.dumps(r))
    return int(r['prediction']=='emulation_error')


if __name__=='__main__':raise SystemExit(main())
