"""Decode S90/S90-r1 RAM boundaries; does not infer deadlock from one sample."""
import argparse
import json
import struct
from pathlib import Path
from build_open_gate_s90 import MAGIC, STAGES
from build_open_gate_s90r1 import STAGES as DRAIN_STAGES

LABELS={**STAGES,**DRAIN_STAGES}


def decode(data):
    out=dict(kind='finish_trace',atomic_snapshot=False,recording_verified=False,
             scope='Last observed instrumentation boundary, not an unwound stack or proof of a deadlock')
    if len(data)<16:return dict(out,outcome='truncated',bytes=len(data))
    magic,last,reserved,active=struct.unpack_from('<4I',data)
    if magic!=MAGIC:return dict(out,outcome='not_started',magic=hex(magic))
    entries=[]
    for stage,label in sorted(LABELS.items()):
        offset=0x20+16*stage
        if offset+16>len(data):continue
        r0,sp,lr,tag=struct.unpack_from('<4I',data,offset)
        if tag==stage:entries.append(dict(stage=stage,label=label,r0=hex(r0),sp=hex(sp),lr=hex(lr)))
    fresh={e['stage'] for e in entries}
    valid=last in LABELS and last in fresh and active in (0,1)
    return dict(out,outcome='observed' if valid else 'incomplete_or_inconsistent',
                last_stage=last,last_label=LABELS.get(last,'unknown'),active=active,entries=entries,
                finish_return_observed=(valid and last==12 and active==0))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('file',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args();out=decode(a.file.read_bytes());text=json.dumps(out,indent=2)
    if a.output:a.output.write_text(text+'\n',encoding='utf8')
    print(text)


if __name__=='__main__':main()
