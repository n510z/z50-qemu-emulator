"""S96: record one short 4K clip per sensor setting, fetch it and count line rows, stopping when the camera stops answering.

Each variant is {name: [(reg, halfword index, value), ...]}. Results append to the output JSON after every clip, so an
interrupted sweep keeps what it measured. Metric: rows whose chroma differs from a 9-row median by more than 1.5 levels.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
import av
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

ROOT=Path(__file__).resolve().parents[2]
FIELD=13


def window(start,rows):
    return [(0,FIELD,start&255),(0,FIELD+1,start>>8),(0,FIELD+2,rows&255),(0,FIELD+3,rows>>8)]


VARIANTS={'chain-s50':[],'w32-3728':window(32,3728),'w31-3728':window(31,3728),'w28-3728':window(28,3728),'w36-3720':window(36,3720),
          'w40-3712':window(40,3712),'w48-3696':window(48,3696),'w96-3600':window(96,3600),'w308-3174':window(308,3174),
          'w30-3728':window(30,3728),'w26-3728':window(26,3728),'w34-3724':window(34,3724),'w38-3720':window(38,3720),
          'w42-3712':window(42,3712),'w22-3728':window(22,3728),'stock-resizer':window(308,3174),
          'a26':window(26,3728),'a32':window(32,3728),'b26':window(26,3728),'b32':window(32,3728)}


def line_rows(path):
    c=av.open(str(path));v=c.streams.video[0];out=[]
    for i,f in enumerate(c.decode(v)):
        if i in (20,40,60):
            a=f.to_ndarray(format='rgb24').astype(float);m=a.mean(axis=2)>50
            r=(((a[:,:,0]+a[:,:,1])/2-a[:,:,2])*m).sum(axis=1)/m.sum(axis=1).clip(1)
            e=np.abs(r-np.median(sliding_window_view(np.pad(r,4,mode='edge'),9),axis=1))
            out.append(int((e>1.5).sum()))
        if i>60:break
    return dict(width=v.width,height=v.height,line_rows=out,brightness=round(float(a.mean()),1))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--only',nargs='*');p.add_argument('--from',dest='source',default='output/open-gate-s54/EG1630TR.BIN')
    a=p.parse_args();results=json.loads(a.output.read_text(encoding='utf8')) if a.output.exists() else {}
    for name,patch in VARIANTS.items():
        if name in results or (a.only and name not in a.only):continue
        label=f'sw-{name}'
        cmd=[sys.executable,'tools/z50_usb/z50_sequence_capture.py','--experiment-s96','--rearm-mode','--from',a.source,'--b','492','--stock-size','--keep-row5','--label',label]
        for e in patch:cmd+=['--sensor-patch',':'.join(hex(x) for x in e)]
        subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=240)
        report=json.loads(sorted((ROOT/'reports/usb-captures').glob(f'*{label}/report.json'))[-1].read_text(encoding='utf8'))
        row=dict(outcome=report['outcome'],error=report.get('error'),restored=report.get('settings_restored'))
        added=[e for s in report['steps'] if s['step']=='events_after' for e in s.get('events',[]) if e['code']=='0x4002']
        if added:
            out=ROOT/'reports/sensor-sweep'/name
            subprocess.run([sys.executable,'tools/z50_usb/z50_fetch_object.py',added[0]['param'],'--out-dir',str(out)],cwd=ROOT,capture_output=True,timeout=240)
            movie=next(out.glob('*.MOV'),None)
            if movie:row.update(line_rows(movie))
        results[name]=row;a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(results,indent=1),encoding='utf8');print(name,row,flush=True)
        if not report.get('settings_restored'):print('Camera needs a restart; stopping');break


if __name__=='__main__':main()
