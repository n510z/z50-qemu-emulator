"""S108: how the period 28 grid depends on the unused right band: T1 output width sweep with T2 4000, plus level dependence.

T1 7/5 from S54 keeps the filter fixed while the width and so the band change. Stops at the first take that does not close.
"""
import json
import subprocess
import sys
from pathlib import Path
import av
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
S54='output/open-gate-s54/EG1630TR.BIN'
OUT=ROOT/'reports/grid-sweep'


def amp(r,period):
    r=r-np.convolve(np.pad(r,40,mode='edge'),np.ones(81)/81,'valid');n=len(r);t=np.arange(n);w=np.hanning(n)
    return float(2*abs((r*w*np.exp(-2j*np.pi*t/period)).sum())/w.sum())


def measure(path):
    c=av.open(str(path));v=c.streams.video[0];a=None;k=0
    for f in c.decode(v):
        x=f.to_ndarray(format='gray').astype(float);a=x if a is None else a+x;k+=1
        if k==30:break
    a/=k;H,W=a.shape;rows=a[H//10:H*9//10]
    best=max((amp(rows[:,W//10:W*2//3].mean(axis=1),p),p) for p in np.arange(26.5,29.6,.1))
    # level dependence: the same grid in columns of different brightness
    cols=[(round(float(rows[:,x:x+300].mean())),round(amp(rows[:,x:x+300].mean(axis=1),best[1]),2)) for x in range(100,W*2//3-300,500)]
    return dict(width=W,p28=round(best[0],3),period=round(float(best[1]),2),right=round(float(a[:,-40:].mean())),by_level=cols)


def main():
    results={}
    for width in (4000,3968,3840,3700,3600,3446):
        label=f'grid-{width}'
        cmd=[sys.executable,'tools/z50_usb/z50_sequence_capture.py','--experiment-s96','--rom','S108','--rearm-mode','--from',S54,'--width',str(width),'--t2-width','4000','--buf-width','4000','--stride','6000','--keep-row5','--b','492','--stock-size','--label',label]
        subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=280)
        report=json.loads(sorted((ROOT/'reports/usb-captures').glob(f'*{label}/report.json'))[-1].read_text(encoding='utf8'))
        row=dict(outcome=report['outcome'],error=report.get('error'),restored=report.get('settings_restored'))
        added=[e for s in report['steps'] if s['step']=='events_after' for e in s.get('events',[]) if e['code']=='0x4002']
        if added:
            out=OUT/str(width)
            subprocess.run([sys.executable,'tools/z50_usb/z50_fetch_object.py',added[0]['param'],'--out-dir',str(out),'--header-only','100000000'],cwd=ROOT,capture_output=True,timeout=280)
            movie=next(out.glob('*.MOV'),None)
            if movie:row.update(measure(movie))
        results[width]=row;OUT.mkdir(parents=True,exist_ok=True);(OUT/'results.json').write_text(json.dumps(results,indent=1),encoding='utf8');print(width,row,flush=True)
        if not added or not row['restored']:print('Stopping');break


if __name__=='__main__':main()
