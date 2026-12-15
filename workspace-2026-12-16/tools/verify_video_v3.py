# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute the integrated EG entry point, not a separately loaded ARM demo."""
import json
import struct
import build_z50 as b
import build_video_v3 as v3
import verify_video_v2 as v2
from verify_z50 import MODES
from video_profiles_lab import PROFILES
from z50_native import Context,RAM
from unicorn import UC_HOOK_CODE


def records(c,stock):
    output=[];seen=set()
    def trace(u,a,size,user):seen.add(a)
    hooks=[c.u.hook_add(UC_HOOK_CODE,trace,begin=a,end=a)
           for a in (b.COPY,v3.APPEND,b.INDEX,0x10172fb4,v3.GET_PROPERTY)]
    try:
        for profile in (0,1,2,3,255,0xffffffff):
            c.word(v3.PROPERTY_STORAGE,profile)  # Explicit diagnostic input.
            selected=profile if profile<=2 else 1
            for index,(resolution,fps) in enumerate(MODES):
                for quality in (0,1):
                    mode=bytes([resolution,fps,quality,0])
                    c.write(RAM,mode)
                    c.write(RAM+0x100,b'\xa5'*16+b'\xcc'*28+b'\xa5'*16)
                    c.call(b.COPY,(RAM,RAM+0x110))
                    actual=bytes(c.u.mem_read(RAM+0x100,60))
                    expected=bytearray(stock[b.TABLE-b.BASE+(index*2+quality)*28:
                                             b.TABLE-b.BASE+(index*2+quality+1)*28])
                    if resolution==0 and fps in (2,3,4):
                        _,maximum,average=PROFILES[selected]
                        struct.pack_into('<2I',expected,20,maximum*1000000,average*1000000)
                    assert actual[:16]==b'\xa5'*16 and actual[-16:]==b'\xa5'*16
                    assert actual[16:44]==expected,(profile,resolution,fps,quality)
                    assert bytes(c.u.mem_read(RAM,4))==mode
                    output.append(dict(profile_input=profile,mode=[resolution,fps,quality],
                                       maximum_average_bps=struct.unpack_from('<2I',expected,20)))
    finally:
        for hook in hooks:c.u.hook_del(hook)
    assert {b.COPY,v3.APPEND,b.INDEX,0x10172fb4,v3.GET_PROPERTY}<=seen
    return dict(cases=len(output),results=output,
                executed_entry_points=[hex(a) for a in sorted(seen)],
                native_helpers_mocked=False,profile_selection='diagnostic native-property memory fixture')


def main():
    stock=(b.ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()
    artifact=b.ROOT/'output/video-v3/z50-c260-video-v3.experimental.eg.bin'
    image,manifest=v3.build(stock)
    assert artifact.read_bytes()==image
    assert v3.build(stock)[0]==image
    c=Context(image);c.map(v3.PROPERTY_STORAGE,4)
    report=dict(artifact=str(artifact),sha256=b.sha(image),camera_verified=False,
                full_emulator=False,menu_rendered=False,menu_has_three_choices=False,
                records=records(c,stock),labels=[],duration_by_profile={})
    for value in (0,1,2,3,255,0xffffffff):
        address=c.call(v3.LABEL,(value,))
        raw=bytes(c.u.mem_read(address,50))
        label=raw.decode('utf-16-le').split('\0',1)[0]
        assert label==PROFILES[value if value<=2 else 1][0]
        report['labels'].append(dict(input=value,label=label))
    for profile in (0,1,2):
        c.word(v3.PROPERTY_STORAGE,profile)
        report['duration_by_profile'][str(profile)]=v2.check_duration(c,True)
    print('PASS integrated reader, labels, native property getter and duration',flush=True)
    report['quality_callbacks']=v2.check_quality(c,True)
    report['recorder_configuration']=v2.check_recorder(c,True)
    report['4k60']=v2.check_4k60(c)
    report['source_guards']={}
    for label,data in (('truncated',stock[:-1]),('changed',bytes([stock[0]^1])+stock[1:]),
                       ('wrong-model',(b.ROOT/'firmware/extracted/z30-eg-stock.bin').read_bytes())):
        try:v3.build(data)
        except ValueError:report['source_guards'][label]='rejected'
        else:raise AssertionError('Guard failed')
    report['passed']=True
    (b.ROOT/'reports/video-v3-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS video-v3 native-function emulation. Full camera/UI/recording not verified.',flush=True)

if __name__=='__main__':main()
