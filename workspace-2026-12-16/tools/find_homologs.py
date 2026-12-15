from pathlib import Path
from collections import Counter
import sys, json, struct
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'python-libs'),str(ROOT/'tools')]
from inspect_code import disasm
BASE=0x10020000
z30=(ROOT/'firmware/extracted/z30-eg-stock.bin').read_bytes()
z50=(ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()

targets={
 'slow_length':(0x10290398,0x70),
 'slow_files':(0x10290226,0x54),
 'record_config':(0x102a1f56,0x100),
 'mtp_builder':(0x1059e1b8,0x120),
 'video_orientation':(0x1021b5f6,0x50),
 'video_configure':(0x102ef402,0x50),
 'zebra_derive':(0x101776fe,0x14c),
 'liveview_gate':(0x1044ff70,0x50),
}
out={}
for name,(addr,size) in targets.items():
    source=z30[addr-BASE:addr-BASE+size]
    votes=Counter()
    for j in range(0,len(source)-12,2):
        needle=source[j:j+12]
        first=z50.find(needle)
        if first>=0 and z50.find(needle,first+1)<0:
            votes[first-j+BASE]+=1
    out[name]=[{'address':hex(a),'votes':v} for a,v in votes.most_common(8)]
    print(name, out[name])
    if votes:
        a,v=votes.most_common(1)[0]
        disasm(z50,a,min(size,0xa0))
(ROOT/'reports/homology-candidates.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
