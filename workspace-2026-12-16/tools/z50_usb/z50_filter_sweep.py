"""S96: one clip per resizer filter at sensor window start 26, scored by fixed row ripple on a flat wall.

Hold the camera still on a flat wall. Each variant takes T1 and T2 from a synthetic image: S82 T1 (13/8) with the T2 of a
chosen build, or S54 for T1 7/5. Ripple is the rms of row means of the 30-frame average, moving average 81 removed, and its
strongest periods. Results append after every clip.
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
import z50_params
import z50_sensor_sweep as sweep

S82='output/open-gate-s82/EG1630UO.BIN';S54='output/open-gate-s54/EG1630TR.BIN'
SOURCES=ROOT/'output/filter-sources'
T2_FROM={'t2-138':S54,'t2-75-nikon':'output/open-gate-s40/EG1630TD.BIN','t2-32-z6':'output/open-gate-s50/EG1630TN.BIN'}
B={'t2-138':492,'t2-75-nikon':492,'t2-32-z6':280}
OPEN=['--width','3446','--t2-width','4000','--buf-width','4000','--stride','6000','--keep-row5','--stock-size']


def source(name):
    SOURCES.mkdir(parents=True,exist_ok=True);out=SOURCES/f'{name}.BIN'
    if not out.exists():
        image=bytearray((ROOT/S82).read_bytes());t2=(ROOT/T2_FROM[name]).read_bytes()
        at=z50_params.T2_STOCK-0x10020000
        image[at:at+z50_params.T2_LEN]=t2[at:at+z50_params.T2_LEN];out.write_bytes(image)
    return out


def ripple(path):
    c=av.open(str(path));v=c.streams.video[0];a=None;k=0
    for f in c.decode(v):
        x=f.to_ndarray(format='gray').astype(float);a=x if a is None else a+x;k+=1
        if k==30:break
    a/=k;H,W=a.shape;r=a[H//10:H*9//10,W//10:W*3//4].mean(axis=1)
    r=r-np.convolve(np.pad(r,40,mode='edge'),np.ones(81)/81,'valid')
    F=np.abs(np.fft.rfft(r*np.hanning(len(r))))/len(r)*4;per=len(r)/np.arange(1,len(F)).clip(1);F=F[1:];top=[]
    for i in np.argsort(F*((per>2.2)&(per<60)))[::-1]:
        if all(abs(per[i]-q)/q>.03 for q,_ in top):top.append((round(float(per[i]),2),round(float(F[i]),3)))
        if len(top)==5:break
    return dict(width=v.width,height=v.height,rms=round(float(r.std()),3),periods=top,brightness=round(float(a.mean()),1))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--only',nargs='*')
    a=p.parse_args();results=json.loads(a.output.read_text(encoding='utf8')) if a.output.exists() else {}
    plan={n:(str(source(n)),B[n],OPEN) for n in T2_FROM}
    plan['t1-75']=(S54,492,['--stock-size','--keep-row5'])
    plan['t1-75-w3446']=(S54,492,OPEN)
    plan['nikon-both']=('output/open-gate-s40/EG1630TD.BIN',492,['--stock-size','--keep-row5'])
    plan['stock-308']=('output/install-safe/EG1630SD.BIN',492,['--stock-size','--keep-row5'],(308,3174))
    for start,rows in ((38,3720),(50,3704),(14,3728)):
        plan[f'start-{start}']=(S54,492,['--stock-size','--keep-row5'],(start,rows))
    plan['imp-3446']=(str(source('t2-138')),492,['--width','3446','--t2-width','4000','--buf-width','3446','--stride','6000','--keep-row5','--stock-size'])
    for name,(src,b,extra,*win) in plan.items():
        if name in results or (a.only and name not in a.only):continue
        label=f'fs-{name}'
        cmd=[sys.executable,'tools/z50_usb/z50_sequence_capture.py','--experiment-s96','--rearm-mode','--from',src,'--b',str(b),'--label',label,*extra]
        for e in sweep.window(*(win[0] if win else (26,3728))):cmd+=['--sensor-patch',':'.join(hex(x) for x in e)]
        subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=280)
        report=json.loads(sorted((ROOT/'reports/usb-captures').glob(f'*{label}/report.json'))[-1].read_text(encoding='utf8'))
        row=dict(outcome=report['outcome'],error=report.get('error'),restored=report.get('settings_restored'))
        added=[e for s in report['steps'] if s['step']=='events_after' for e in s.get('events',[]) if e['code']=='0x4002']
        if added:
            out=ROOT/'reports/filter-sweep'/name
            subprocess.run([sys.executable,'tools/z50_usb/z50_fetch_object.py',added[0]['param'],'--out-dir',str(out)],cwd=ROOT,capture_output=True,timeout=280)
            movie=next(out.glob('*.MOV'),None)
            if movie:row.update(ripple(movie))
        results[name]=row;a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(results,indent=1),encoding='utf8');print(name,row,flush=True)
        if not report.get('settings_restored'):print('Camera needs a restart; stopping');break


if __name__=='__main__':main()
