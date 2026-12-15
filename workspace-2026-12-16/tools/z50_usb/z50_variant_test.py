"""S105: record one clip per frame variant and report the real coded size, aspect box, frames and row ripple.

  python tools/z50_usb/z50_variant_test.py a b            built-in variants
  python tools/z50_usb/z50_variant_test.py --custom 3600:2400:3446   coded width, height and T1 output width
Variants: a 3840x2160 with pasp, b 3280x2160 real 3:2, c 3840x2560 trial (expected to fail: buffers stop at 2268 rows).
Stops at the first take that does not close or restore. A failed take may need a battery pull.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
import av

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/z50_usb'))
import z50_s101_sweep as sweep

S54='output/open-gate-s54/EG1630TR.BIN';S82='output/open-gate-s82/EG1630UO.BIN'
FULL=['--from',S54,'--b','492','--stock-size','--keep-row5']
NARROW=['--from',S82,'--width','3446','--t2-width','4000','--buf-width','4000','--stride','6000','--keep-row5','--b','492','--stock-size']
VARIANTS=dict(a=FULL,b=NARROW+['--encoder','3280:2160'],c=FULL+['--encoder','3840:2560'])


def take(name,extra):
    label=f's105-{name}'
    cmd=[sys.executable,'tools/z50_usb/z50_sequence_capture.py','--experiment-s96','--rom','S105','--rearm-mode','--label',label,*extra]
    subprocess.run(cmd,cwd=ROOT,capture_output=True,timeout=280)
    report=json.loads(sorted((ROOT/'reports/usb-captures').glob(f'*{label}/report.json'))[-1].read_text(encoding='utf8'))
    row=dict(outcome=report['outcome'],error=report.get('error'),restored=report.get('settings_restored'))
    added=[e for s in report['steps'] if s['step']=='events_after' for e in s.get('events',[]) if e['code']=='0x4002']
    row['closed']=bool(added)
    if added:
        out=ROOT/'reports/s105'/name
        subprocess.run([sys.executable,'tools/z50_usb/z50_fetch_object.py',added[0]['param'],'--out-dir',str(out),'--header-only','300000000'],cwd=ROOT,capture_output=True,timeout=280)
        movie=next(out.glob('*.MOV'),None)
        if movie:
            row.update(sweep.rows(movie));s=av.open(str(movie)).streams.video[0];row['sar']=str(s.sample_aspect_ratio)
    return row


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('names',nargs='*');p.add_argument('--custom');p.add_argument('--output',type=Path,default=ROOT/'reports/s105/results.json')
    a=p.parse_args();results=json.loads(a.output.read_text(encoding='utf8')) if a.output.exists() else {}
    plan=[(n,VARIANTS[n]) for n in a.names]
    if a.custom:
        w,h,t1=a.custom.split(':')
        base=['--from',S82,'--width',t1,'--t2-width','4000','--buf-width','4000','--stride','6000','--keep-row5','--b','492','--stock-size']
        plan.append((f'{w}x{h}-{t1}',base+['--encoder',f'{w}:{h}']))
    for name,extra in plan:
        row=take(name,extra);results[name]=row;a.output.parent.mkdir(parents=True,exist_ok=True)
        a.output.write_text(json.dumps(results,indent=1),encoding='utf8');print(name,row,flush=True)
        if not row.get('restored') or not row.get('closed'):print('Stopping: camera state or file failed');break


if __name__=='__main__':main()
