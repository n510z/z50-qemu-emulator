# SPDX-License-Identifier: GPL-3.0-or-later
"""Z50 C2.60 video research build; NOT an installable update.

Unlock the existing two quality choices for 4K, optionally extend ordinary
movie timing to 60 minutes. The requested three-choice UI is NOT implemented
by these three native gate edits. Its independent ARM prototype is tested by
verify_video_v2.py. Never confuse either artifact with camera qualification.
"""
import argparse
import binascii
import json
import struct
import build_z50 as b

TIME_TABLE = 0x11382fb4
GATES = (
    (0x1014cdfa, '05d1', '05e0', '4K quality value coercion'),
    (0x1014ce8e, '05d1', '05e0', '4K quality menu disabled state'),
    (0x102556f0, '2073', '00bf', '4K recorder forced-high quality'),
)
# Physical mode identifiers from the native recorder, not menu numbering.
LONG_MODES = [(0,f) for f in (2,3,4)] + [(1,f) for f in range(5)]

def build(source, minutes=0):
    if len(source)!=31404090 or b.sha(source)!=b.EG_SHA:
        raise ValueError('Requires exact stock Z50 C2.60 EG')
    if minutes not in (0,60):
        raise ValueError('Only stock duration or the bounded 60-minute experiment is supported')
    if struct.unpack_from('<2I',source,0x11311d40-b.BASE)!=(0x1014cdb7,0x1014ce4f):
        raise ValueError('Quality callback binding changed')
    if struct.unpack_from('<I',source,0x1026f000-b.BASE)[0]!=TIME_TABLE:
        raise ValueError('Duration table binding changed')
    edits=[b.Edit(a-b.BASE,bytes.fromhex(old),bytes.fromhex(new),label)
           for a,old,new,label in GATES]
    if minutes:
        for resolution,fps in LONG_MODES:
            for quality in (0,1):
                address=TIME_TABLE+(resolution*7+fps)*8+quality*4
                edits.append(b.Edit(address-b.BASE,struct.pack('<I',1799000),
                                    struct.pack('<I',minutes*60000),
                                    f'Duration res={resolution} fps={fps} quality={quality}'))
    output,report=b.apply_patch(source,edits,b'',expected_sha256=b.EG_SHA,
                                base=b.BASE,capacity=len(source)-2)
    restored=bytearray(output)
    allowed=set(range(len(source)-2,len(source)))
    for edit in edits:
        restored[edit.offset:edit.offset+len(edit.expected)]=edit.expected
        allowed.update(range(edit.offset,edit.offset+len(edit.expected)))
    restored[-2:]=binascii.crc_hqx(restored[:-2],0).to_bytes(2,'big')
    assert restored==source
    changed={i for i,(x,y) in enumerate(zip(source,output)) if x!=y}
    assert changed and changed<=allowed and len(output)==len(source)
    assert binascii.crc_hqx(output,0)==0
    report.update(model='Nikon Z50 first generation',firmware='C2.60',
                  artifact_type='research-only decoded EG',camera_verified=False,
                  installability_verified=False,full_update_container=False,
                  sensor_emulated=False,encoder_emulated=False,sd_emulated=False,
                  full_menu_rendered=False,three_choice_menu_implemented=False,
                  quality_options={'normal':{'average_mbps':60,'maximum_mbps':72},
                                   'high':{'average_mbps':120,'maximum_mbps':144}},
                  duration_minutes=minutes or 'stock',unlimited_recording=False,
                  changed_byte_count=len(changed),reverse_patch_verified=True,
                  caveat='Native logic experiment only; not a flash-qualified firmware.')
    return output,report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--minutes',type=int,choices=(0,60),default=0)
    p.add_argument('--output',type=b.Path,required=True)
    args=p.parse_args()
    paths=(args.output,args.output.with_suffix('.json'))
    if any(path.exists() for path in paths):raise ValueError('Refusing to overwrite output')
    source=(b.ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()
    image,report=build(source,args.minutes)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with paths[0].open('xb') as f:f.write(image)
    with paths[1].open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps({'research_artifact':str(paths[0]),'sha256':b.sha(image)}))

if __name__=='__main__':main()
