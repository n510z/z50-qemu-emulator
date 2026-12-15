"""S106: try preview T2 records live and score each frame: vertical scale against the record frame, and row line energy.

Each entry is num/den, kernel start c0, setup byte Q, a, b. Saved frames: reports/preview-compare/sweep-*.jpg. Needs record.jpg
from z50_preview_compare.py of the same scene. RAM only; ends with the filter off and D1F0 0.
"""
import json
import struct
import sys
import time
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import z50_preview_compare as base

P=base.P
s106=base.s106
z50_params=base.z50_params
PLAN=[(9,2,.25,4,2,1195),(9,2,.75,4,2,1195),(9,2,0.,4,2,1195),(9,2,.25,5,2,1195),(9,2,.25,4,4,1195),(9,2,.5,5,2,1195)]


def lines(path):
    g=np.asarray(Image.open(path).convert('L'),float)[20:340,100:540];r=g.mean(axis=1)
    return round(float(np.std(r-np.convolve(np.pad(r,5,mode='edge'),np.ones(11)/11,'valid'))),3)


def main():
    results=[];record=base.OUT/'record.jpg';stock=base.OUT/'preview-stock.jpg'
    print('reference lines record',lines(record),'stock preview',lines(stock),flush=True)
    with base.WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client=base.DebugClient(camera);client.ram_via_words=True;client.probe()
        if base.identify(client)['matches']!=['S106']:raise SystemExit('S106 required')
        camera.send(0x9202);time.sleep(1);camera.write(0x1016,(0xd1f0,),bytes([1]));time.sleep(.5)
        for off in (0x4,0xbe0,0xbe4,0xa00,0xa04,0xa10,0x900,0xbe8,0xbec,0xbf0,0xbf4,0xbf8,0xbfc):z50_params.fee5(client,P+off,0)
        old=Path(s106.SOURCE).read_bytes()[s106.T2_PREVIEW-s106.b.BASE:s106.T2_PREVIEW-s106.b.BASE+0x94]
        z50_params.fee5(client,P,z50_params.P_MAGIC)
        for num,den,c0,q,a,bv in PLAN:
            r=bytearray(s106.preview_record(old,num,den,c0,a,bv));r[7]=q
            for i in range(0,0x94,4):z50_params.fee5(client,P+s106.COPY+i,struct.unpack_from('<I',bytes(r).ljust(0x94,b'\0'),i)[0])
            z50_params.fee5(client,P+s106.ENABLE,1)
            base.size(camera,7);base.size(camera,2);camera.send(0x9201);time.sleep(3)
            name=f'sweep-{num}-{den}-c{int(c0*100)}-q{q}-a{a}';f=base.frame(camera,name);camera.send(0x9202);time.sleep(1)
            row=dict(name=name,taps=(r[0x1c],r[0x44]),lines=lines(f),scale=base.scale(f,record)[:3]);results.append(row);print(row,flush=True)
        z50_params.fee5(client,P+s106.ENABLE,0);z50_params.fee5(client,P,0);base.size(camera,7);base.size(camera,2)
        camera.write(0x1016,(0xd1f0,),bytes([0]))
    (base.OUT/'sweep.json').write_text(json.dumps(results,indent=1),encoding='utf8')


if __name__=='__main__':main()
