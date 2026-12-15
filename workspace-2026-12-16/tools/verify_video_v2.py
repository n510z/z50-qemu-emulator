# SPDX-License-Identifier: GPL-3.0-or-later
"""Native logic regressions, with service substitutions explicitly reported."""
import binascii
import itertools
import json
import math
import struct
import build_z50 as b
import build_video_v2 as v
import video_profiles_lab as profiles
from verify_z50 import MODES, native_records
from z50_native import *
from unicorn import UC_HOOK_CODE

def duration(c, resolution=0, fps=2, quality=0, free=128*10**9,
             slow=0, special=0, media_valid=1, config_valid=1, slots=10000):
    c.write(RAM,bytes(0x1000))
    for offset,value in ((4,RAM+0x100),(8,RAM+0x200),(12,RAM+0x300),(16,1),
                         (0x100,config_valid),(0x108,slow),(0x110,special),
                         (0x200,media_valid),(0x218,32768),(0x220,slots),
                         (0x300,40),(0x304,16*1024*1024)):
        c.word(RAM+offset,value)
    c.write(RAM+0x104,bytes([resolution,fps,fps,0]))
    c.write(RAM+0x10c,bytes([quality,0,0,0]))
    c.write(RAM+0x208,b'\x05')
    c.write(RAM+0x210,struct.pack('<Q',free))
    c.write(RAM+0x21c,b'\x01')
    c.call(0x1026ee8e,(RAM,))
    return c.read_word(RAM+0x14)

def check_duration(c,extended):
    out=[]
    for resolution,fps in v.LONG_MODES+[(1,5),(1,6)]:
        for quality in (0,1):
            expected=3600000 if extended and (resolution,fps) in v.LONG_MODES else 1799000
            actual=duration(c,resolution,fps,quality)
            assert actual==expected,(resolution,fps,quality,actual,expected)
            out.append({'mode':[resolution,fps,quality],'limit_ms':actual})
    for kwargs in ({'slow':1},{'special':1}):
        assert duration(c,1,2,**kwargs)==180000
    for kwargs in ({'media_valid':0},{'config_valid':0},{'slots':0},{'free':0}):
        assert duration(c,**kwargs)==0
    # The real capacity estimator and 64-bit division must still reduce duration
    # for a small volume; it is never replaced by an always-large mock value.
    small=duration(c,free=1024**3)
    assert 0<small<120000,small
    return {'modes':out,'slow_and_special_unchanged':True,
            'invalid_media_and_no_space_return_zero':True,'one_gib_duration_ms':small,
            'native_helpers_mocked':False,'cases':27}

def check_quality(c,patched):
    captured=[]
    def sink(u,address,size,user):
        if address==0x10149ef0:
            key=c.read_word(u.reg_read(UC_ARM_REG_R1))
            value=c.read_word(u.reg_read(UC_ARM_REG_R2))
            captured.append(('property',key,value))
        else:
            arg=u.reg_read(UC_ARM_REG_R0)
            captured.append(('disabled',c.read_word(arg),u.mem_read(arg+4,1)[0]))
        u.reg_write(UC_ARM_REG_R0,1)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    hooks=[c.u.hook_add(UC_HOOK_CODE,sink,begin=a,end=a) for a in (0x10149ef0,0x10207c54)]
    # Native disabled-state cache and event payload. The two sinks above only
    # capture outgoing events; all mode/quality decisions execute original code.
    c.map(0xc237d000,0x2000)
    out=[]
    try:
        for resolution,fps,flags,slow in itertools.product((1,2),range(7),(0,0x10,0x20),(0,1)):
            forbidden=(resolution==1 and fps in (0,1)) or flags!=0 or slow!=0
            if not patched and resolution==2 and fps in (4,5,6):forbidden=True
            for requested in (0,1):
                c.write(RAM,bytes(0x400))
                # Dependency tuple order is bound by 0x1130931c / 0x113092f4.
                words=(0,requested,1-requested,resolution,fps,flags,slow,0,0,0)
                c.write(RAM+0x100,struct.pack('<10I',*words))
                captured.clear()
                c.call(0x1014cdb6,(RAM,RAM+0x100,RAM+0x200))
                assert captured==[('property',0x151c,1 if forbidden else requested)],captured
                c.word(RAM,0xb04);c.word(RAM+12,0x1130d0c0)
                captured.clear()
                c.call(0x1014ce4e,(RAM,RAM+0x100))
                assert captured==[('disabled',0xb04,int(forbidden))],(words,captured,forbidden)
                out.append({'resolution':resolution,'fps':fps,'flags':flags,'slow':slow,
                            'requested':requested,'forced_high':forbidden})
    finally:
        for h in hooks:c.u.hook_del(h)
    return {'cases':len(out)*2,'decisions':out,
            'substitutions':['0x10149ef0 property event sink','0x10207c54 UI event sink'],
            'graphics_rendered':False}

def check_recorder(c,patched):
    # OS mutex operations have no RTOS in this fixture; these are the ONLY
    # substituted calls. Native memcpy, all mapping and quality branches run.
    def mutex(u,address,size,data):
        u.reg_write(UC_ARM_REG_R0,1)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    hooks=[c.u.hook_add(UC_HOOK_CODE,mutex,begin=a,end=a) for a in (0x10172f44,0x10172f3e)]
    c.map(0xc288fe10,0x54)
    out=[]
    try:
        for resolution,fps,quality in itertools.product((1,2),(2,3,4,5,6),(0,1)):
            config=bytearray(0x54)
            config[0]=resolution;config[1]=fps;config[2]=fps;config[5]=quality;config[0x50]=1
            c.write(0xc288fe10,config)
            c.write(RAM,b'\xa5'*16+b'\xcc'*24+b'\xa5'*16)
            c.call(0x10255532,(0,RAM+16))
            result=bytes(c.u.mem_read(RAM,56))
            expected=(1-quality) if patched or resolution!=2 else 0
            assert result[:16]==b'\xa5'*16 and result[-16:]==b'\xa5'*16
            assert result[16+12]==expected,(resolution,fps,quality,result.hex())
            out.append({'resolution':resolution,'fps':fps,'quality_property':quality,
                        'native_quality':result[28]})
    finally:
        for h in hooks:c.u.hook_del(h)
    return {'cases':len(out),'results':out,'substitutions':['OS mutex acquire/release']}

def check_profiles(c):
    image,manifest=profiles.build()
    c.map(profiles.BASE,len(image));c.write(profiles.BASE,image)
    cases=0
    labels=[]
    for p in (0,1,2,3,255,0xffffffff):
        selected=p if p<=2 else 1
        ptr=c.call(profiles.LABEL,(p,))
        raw=bytes(c.u.mem_read(ptr,50))
        label=raw.decode('utf-16-le').split('\0',1)[0]
        assert label==profiles.PROFILES[selected][0]
        labels.append({'input':p,'label':label})
        for index,(resolution,fps) in enumerate(MODES):
            for quality in (0,1):
                c.write(RAM,bytes([resolution,fps,quality,0]))
                c.write(RAM+0x100,b'\xa5'*16+b'\xcc'*28+b'\xa5'*16)
                c.call(profiles.COPY,(RAM,RAM+0x110,p))
                actual=bytes(c.u.mem_read(RAM+0x100,60))
                expected=bytearray(c.u.mem_read(b.TABLE+(index*2+quality)*28,28))
                if resolution==0 and fps in (2,3,4):
                    _,maximum,average=profiles.PROFILES[selected]
                    struct.pack_into('<2I',expected,20,maximum*1000000,average*1000000)
                assert actual[:16]==b'\xa5'*16 and actual[-16:]==b'\xa5'*16
                assert actual[16:44]==expected
                cases+=1
    return {'cases':cases,'labels':labels,**manifest},image,manifest

def check_4k60(c):
    result=[]
    for fps in (0,1):
        c.write(RAM,bytes([0,fps,0,0]))
        c.call(b.COPY,(RAM,RAM+0x100))
        record=bytes(c.u.mem_read(RAM+0x100,28))
        width,height=struct.unpack_from('<2H',record)
        assert (width,height)==(1920,1080)
        result.append({'requested_resolution':0,'fps_id':fps,'actual_record_dimensions':[width,height]})
    return {'supported':False,'scope':'Native table selector only; not a hardware impossibility proof',
            'fallbacks':result}

def check_mux_layout(c):
    address=0x51000000
    c.map(address,0x800000)
    out=[]
    for initializer in (0x102c50a2,0x102c573a):
        for wide in (0,1):
            # AAPCS fifth argument selects co64; R2 is an opaque caller value.
            assert c.call(initializer,(RAM,address,0,0x728,wide))==0
            assert c.read_word(address+4)==wide
            pointers={offset:c.read_word(address+offset) for offset in (0x204,0x218,0x230,0x244,0x258,0x26c,0x280)}
            # Native stsz serialization references +0x230; co64/stco at +0x258/+0x244.
            chunk=pointers[0x258 if wide else 0x244]
            sample_capacity=(chunk-pointers[0x230])//4
            chunk_capacity=(pointers[0x26c]-chunk)//(8 if wide else 4)
            assert sample_capacity==216000 and chunk_capacity==36000,(hex(initializer),wide,sample_capacity,chunk_capacity,pointers)
            out.append({'initializer':hex(initializer),'wide_offsets':bool(wide),
                        'sample_size_entries':sample_capacity,'chunk_offset_entries':chunk_capacity,
                        'pointers':{hex(k):hex(val) for k,val in pointers.items()}})
    return {'layouts':out,'native_helpers_mocked':False,
            'conclusion':'Capacity of these two tables accommodates <=60 fps for 60 min. '
                         'Not a complete mux/output-file validation; other tables and audio still require testing.',
            'full_video_written':False}

def main():
    source=(b.ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()
    assert b.sha(source)==b.EG_SHA
    report={'camera_verified':False,'full_emulator':False,'profiles':{}}
    for name,minutes in (('stock',None),('quality-unlock',0),('quality-unlock-60min',60)):
        image=source if minutes is None else v.build(source,minutes)[0]
        c=Context(image)
        result={'sha256':b.sha(image),'duration':check_duration(c,minutes==60),
                'quality':check_quality(c,minutes is not None),
                'recorder':check_recorder(c,minutes is not None),
                'records':native_records(image,name),'4k60':check_4k60(c)}
        if minutes is None:
            result['mux']=check_mux_layout(c)
            result['three_profiles'],component,manifest=check_profiles(c)
            output=b.ROOT/'output/video-v2'
            output.mkdir(parents=True,exist_ok=True)
            (output/'three-profiles.arm-lab.bin').write_bytes(component)
            (output/'three-profiles.arm-lab.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        else:
            duplicate,_=v.build(source,minutes)
            assert duplicate==image
            artifact=b.ROOT/f'output/video-v2/{name}.experimental.eg.bin'
            assert artifact.read_bytes()==image
        report['profiles'][name]=result
        print('PASS',name,flush=True)
    report['source_guards']={}
    for label,data in (('truncated',source[:-1]),('changed',b'\xff'+source[1:]),
                       ('wrong-model',(b.ROOT/'firmware/extracted/z30-eg-stock.bin').read_bytes())):
        try:v.build(data)
        except ValueError:report['source_guards'][label]='rejected'
        else:raise AssertionError('Source guard failed')
    report['passed']=True
    (b.ROOT/'reports/video-v2-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS all video-v2 bounded native logic checks; camera recording and UI rendering NOT tested.')

if __name__=='__main__':main()
