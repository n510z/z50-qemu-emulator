"""S106: preview T2 variants one by one with a strict liveness check, stopping at the first stall.

A variant counts only if three consecutive live view frames differ and the T2 block reads real values, not the 0x0e900000 stall
signature. Results go to reports/preview-compare/strict.json. A stall needs a camera power cycle. RAM only.
"""
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import z50_preview_compare as base
import z50_preview_sweep as sweep

P=base.P
s106=base.s106
z50_params=base.z50_params
STALL=0x0e900000
# Flat kernels: a width that is a multiple of the 12-row sensor pattern takes the same share of its rows in every window.
BOX12=[11]*8+[10]*4
BOX6=[22,21,21,21,21,22]
BOX9=[14,14,14,15,14,15,14,14,14]
PLAN=[('box9',BOX9),('box6',BOX6)]


def flat(record,kernel):
    r=bytearray(record);n=len(kernel)
    for at in (0x1c,0x24,0x44,0x4c):r[at:at+8]=bytes([n]).ljust(8,b'\0')
    r[0x2c:0x3c]=bytes(kernel).ljust(16,b'\0');r[0x54:0x6c]=bytes(kernel).ljust(24,b'\0')
    return r


def t2(client):
    a=struct.unpack('<4I',client.words(0x20069ed0));b=struct.unpack('<4I',client.words(0x20069ee0))
    return a[1],b[2],b[3]


def check(camera,client,name):
    regs=t2(client);frames=[base.frame(camera,f'{name}-{i}') for i in range(1)]
    for i in (1,2):
        time.sleep(1);frames.append(base.frame(camera,f'{name}-{i}'))
    hashes=[hashlib.md5(f.read_bytes()).hexdigest()[:8] for f in frames]
    return dict(name=name,out_h=regs[0]&0xffff,step=hex(regs[1]),b_reg=hex(regs[2]),frames=hashes,live=len(set(hashes))==3 and regs[0]!=STALL,lines=sweep.lines(frames[0]),scale=base.scale(frames[0],base.OUT/'record.jpg')[:3]),frames


def main():
    results=[]
    with base.WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client=base.DebugClient(camera);client.ram_via_words=True;client.probe()
        if base.identify(client)['matches']!=['S106']:raise SystemExit('S106 required')
        camera.send(0x9202);time.sleep(1);camera.write(0x1016,(0xd1f0,),bytes([1]));time.sleep(.5)
        base.size(camera,7);base.size(camera,2);camera.send(0x9201);time.sleep(3)
        row,_=check(camera,client,'strict-stock');results.append(row);print(row,flush=True);camera.send(0x9202);time.sleep(1)
        if not row['live']:raise SystemExit('Stock preview is not live: restart the camera first')
        camera.send(0x9201);time.sleep(2);print('record',camera.send(0x920a));time.sleep(3);base.frame(camera,'record');print('stop',camera.send(0x920b));time.sleep(8);camera.send(0x9202);time.sleep(1)
        for off in (0x4,0xbe0,0xbe4,0xa00,0xa04,0xa10,0x900,0xbe8,0xbec,0xbf0,0xbf4,0xbf8,0xbfc):z50_params.fee5(client,P+off,0)
        old=Path(s106.SOURCE).read_bytes()[s106.T2_PREVIEW-s106.b.BASE:s106.T2_PREVIEW-s106.b.BASE+0x94]
        z50_params.fee5(client,P,z50_params.P_MAGIC)
        for name,kernel in PLAN:
            r=flat(s106.preview_record(old,9,2,.25),kernel)
            z50_params.fee5(client,P+s106.ENABLE,0)
            for i in range(0,0x94,4):z50_params.fee5(client,P+s106.COPY+i,struct.unpack_from('<I',bytes(r).ljust(0x94,b'\0'),i)[0])
            z50_params.fee5(client,P+s106.ENABLE,1);base.size(camera,7);base.size(camera,2)
            camera.send(0x9201);time.sleep(3)
            row,_=check(camera,client,f'strict-{name}');results.append(row);print(row,flush=True);camera.send(0x9202);time.sleep(1)
            if not row['live']:print('Stall: stopping');break
        z50_params.fee5(client,P+s106.ENABLE,0);z50_params.fee5(client,P,0)
        if results[-1]['live']:
            base.size(camera,7);base.size(camera,2)
        camera.write(0x1016,(0xd1f0,),bytes([0]))
    (base.OUT/'strict.json').write_text(json.dumps(results,indent=1),encoding='utf8')


if __name__=='__main__':main()
