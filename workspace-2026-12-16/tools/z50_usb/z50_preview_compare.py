"""S106: compare the 4K preview with the recording field of view through live view frames, with and without a preview T2 record.

Stages: three unarmed 1080p -> 4K changes (the glitch check), preview frame, frame during a short take, then preview with the
record for NUM/DEN. Prints T2 registers and the vertical scale of each preview frame against the record frame. RAM only.
"""
import argparse
import json
import struct
import sys
import time
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from z50_debug import DebugClient
from z50_firmware_identity import identify
from z50_ptp import WpdCamera
import z50_params
import build_open_gate_s106 as s106

P=z50_params.P
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'reports/preview-compare'
JPEG_AT=384


def size(camera,value):
    camera.write(0x1016,(0xd0a0,),bytes([value]));time.sleep(1)


def frame(camera,name):
    data,_=camera.read(0x9203);start=data.find(b'\xff\xd8',0,4096)
    path=OUT/f'{name}.jpg';path.write_bytes(data[start if start>=0 else JPEG_AT:]);return path


def regs(client):
    v=list(client.words(0x20069ed0))+list(client.words(0x20069ee0))
    return dict(out_h=v[1]&0xffff,step_reg=hex(v[6]),b_reg=hex(v[7]))


def scale(a,b):
    """Best vertical scale of preview a against reference b, both grey arrays, centre columns."""
    x=np.asarray(Image.open(a).convert('L').resize((640,360)),float);y=np.asarray(Image.open(b).convert('L').resize((640,360)),float)
    out=[]
    ref=y[40:320,120:520];ref=(ref-ref.mean())/ref.std()
    for s in np.arange(.70,1.31,.01):
        h=int(360*s);z=np.asarray(Image.fromarray(x.astype('uint8')).resize((640,h),Image.BILINEAR),float)
        for dy in range(-100,101,2):
            top=40+dy
            if top<0 or top+280>h:continue
            t=z[top:top+280,120:520];t=(t-t.mean())/max(t.std(),1e-6)
            out.append((float((t*ref).mean()),round(float(s),2),dy))
    return max(out)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--num',type=int,default=9);p.add_argument('--den',type=int,default=2);p.add_argument('--a',type=int,default=2);p.add_argument('--b',type=int,default=1195);p.add_argument('--no-filter',action='store_true')
    a=p.parse_args();OUT.mkdir(parents=True,exist_ok=True);result={}
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client=DebugClient(camera);client.ram_via_words=True;client.probe()
        identity=identify(client)
        if identity['matches']!=['S106']:raise SystemExit(f'S106 required: {identity["matches"]}')
        camera.send(0x9202);time.sleep(1)
        camera.write(0x1016,(0xd1f0,),bytes([1]));time.sleep(.5)
        for i in range(3):
            size(camera,7);size(camera,2);print('size change',i,camera.read(0x1015,[0xd0a0])[0].hex(),flush=True)
        print('start lv',camera.send(0x9201));time.sleep(3)
        result['stock_preview']=regs(client);a_path=frame(camera,'preview-stock');print(result['stock_preview'],flush=True)
        print('record',camera.send(0x920a));time.sleep(3)
        result['record']=regs(client);r_path=frame(camera,'record');print(result['record'],flush=True)
        time.sleep(1);print('stop',camera.send(0x920b));time.sleep(8)
        print('stock vs record ncc,scale,dy',scale(a_path,r_path),flush=True)
        camera.send(0x9202);time.sleep(1)
        if not a.no_filter:
            for off in (0x4,0xbe0,0xbe4,0xa00,0xa04,0xa10,0x900,0xbe8,0xbec,0xbf0,0xbf4,0xbf8,0xbfc):z50_params.fee5(client,P+off,0)
            old=Path(s106.SOURCE).read_bytes()[s106.T2_PREVIEW-s106.b.BASE:s106.T2_PREVIEW-s106.b.BASE+0x94]
            record=s106.preview_record(old,a.num,a.den,a=a.a,b_value=a.b)
            for i in range(0,0x94,4):z50_params.fee5(client,P+s106.COPY+i,struct.unpack_from('<I',record.ljust(0x94,b'\0'),i)[0])
            z50_params.fee5(client,P+s106.HITS,0);z50_params.fee5(client,P+s106.ENABLE,1);z50_params.fee5(client,P,z50_params.P_MAGIC)
            size(camera,7);size(camera,2)
            print('start lv',camera.send(0x9201));time.sleep(3)
            result['filter_preview']=regs(client);f_path=frame(camera,f'preview-{a.num}-{a.den}');print(result['filter_preview'],flush=True)
            print('hits',struct.unpack('<I',client.ram(P+s106.HITS,16)[:4])[0])
            print('filter vs record ncc,scale,dy',scale(f_path,r_path),flush=True)
            camera.send(0x9202);time.sleep(1)
            z50_params.fee5(client,P+s106.ENABLE,0);z50_params.fee5(client,P,0)
            size(camera,7);size(camera,2)
        camera.write(0x1016,(0xd1f0,),bytes([0]))
    (OUT/'result.json').write_text(json.dumps(result,indent=1),encoding='utf8')


if __name__=='__main__':main()
