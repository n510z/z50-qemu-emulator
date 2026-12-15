"""S101: automatic takes on a flat wall: control, struct overrides, then rising 4K bitrate, stopping at the first failure.

Struct variants test the registers that differ live between stock and the full-height chain. Bitrate variants read the real
file rate, frame count and duplicate frames, so the card limit shows as a closed file with dropped frames or as no file.
Keep at most the first 300 MB of each clip; results append after every take.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
import av
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/z50_usb'))
import z50_sensor_sweep as sweep

WALL=[('b370',[(0x1a,2,600)]),('b374',[(0x1c,4,0x42),(0x20,4,0x42),(0x24,4,0x42)]),('b398',[(0x44,2,0),(0x46,2,0)]),
      ('all',[(0x1a,2,600),(0x1c,4,0x42),(0x20,4,0x42),(0x24,4,0x42),(0x44,2,0),(0x46,2,0)])]
MBPS=(150,180,200,240,280,320,360,400)


def rows(path):
    c=av.open(str(path));v=c.streams.video[0];a=None;k=0;n=0;dup=0;prev=None;bytes_seen=0
    for pk in c.demux(v):
        bytes_seen+=pk.size
        for f in pk.decode():
            n+=1;g=f.to_ndarray(format='gray')
            s=g[::8,::8].astype(int)
            if prev is not None and np.abs(s-prev).mean()==0:dup+=1
            prev=s
            if k<30:
                a=g.astype(float) if a is None else a+g;k+=1
        if n>=120:break
    a/=k;H,W=a.shape;r=a[H//10:H*9//10,W//10:W*3//4].mean(axis=1)
    r=r-np.convolve(np.pad(r,40,mode='edge'),np.ones(81)/81,'valid')
    F=np.abs(np.fft.rfft(r*np.hanning(len(r))))/len(r)*4;per=len(r)/np.arange(1,len(F)+1);F=F[1:];per=per[:len(F)]
    return dict(width=W,height=H,decoded=n,dup=dup,mbps=round(bytes_seen*8*float(v.average_rate)/n/1e6,1),
                ripple=round(float(np.sqrt((F[(per>=2.5)&(per<20)]**2).sum()/2)),3),p7=round(float(F[np.argmin(abs(per-7.14))]),2),p8=round(float(F[np.argmin(abs(per-8.27))]),2))


def take(name,extra):
    label=f's101-{name}'
    cmd=[sys.executable,'tools/z50_usb/z50_sequence_capture.py','--experiment-s96','--rom','S101','--rearm-mode','--from','output/open-gate-s54/EG1630TR.BIN','--b','492','--stock-size','--keep-row5','--label',label,*extra]
    for e in sweep.window(26,3728):cmd+=['--sensor-patch',':'.join(hex(x) for x in e)]
    subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=280)
    report=json.loads(sorted((ROOT/'reports/usb-captures').glob(f'*{label}/report.json'))[-1].read_text(encoding='utf8'))
    row=dict(outcome=report['outcome'],error=report.get('error'),restored=report.get('settings_restored'))
    added=[e for s in report['steps'] if s['step']=='events_after' for e in s.get('events',[]) if e['code']=='0x4002']
    row['closed']=bool(added)
    if added:
        out=ROOT/'reports/s101'/name
        subprocess.run([sys.executable,'tools/z50_usb/z50_fetch_object.py',added[0]['param'],'--out-dir',str(out),'--header-only','300000000'],cwd=ROOT,capture_output=True,timeout=280)
        movie=next(out.glob('*.MOV'),None)
        if movie:row.update(rows(movie))
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--only',nargs='*')
    a=p.parse_args();results=json.loads(a.output.read_text(encoding='utf8')) if a.output.exists() else {}
    plan=[('ctl',[])]
    for n,fields in WALL:plan.append((n,[x for e in fields for x in ('--struct-patch',':'.join(hex(v) for v in e))]))
    # A harmless late poke holds the take for 30 s, past the camera buffer, so a slow card shows.
    for m in MBPS:plan.append((f'{m}mbps',['--bitrate',f'{int(m*1.2e6)}:{m*1000000}','--poke','30:0x200685ac:0']))
    for name,extra in plan:
        if name in results or (a.only and name not in a.only):continue
        row=take(name,extra);results[name]=row;a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(results,indent=1),encoding='utf8');print(name,row,flush=True)
        if not row.get('restored') or not row.get('closed'):print('Stopping: camera state or file failed');break


if __name__=='__main__':main()
