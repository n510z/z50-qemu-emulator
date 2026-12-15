"""One baseline recording plus read-only descriptor capture; never arm RAM overrides.

Restores the original movie-size and application-mode properties after a clean stop.
No register writes, firmware writes, debug enable or synthetic completion.
"""
import argparse
from datetime import datetime
import json
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools/z50_usb')]
from z50_ptp import WpdCamera
from z50_debug import DebugClient
from z122_session import events,fetch,lv,rom_ok
import z50_params as prm

def main():
    p=argparse.ArgumentParser();p.add_argument('--label',default='baseline');p.add_argument('--size',type=int,default=0,choices=(0,1,2,7));p.add_argument('--seconds',type=float,default=6)
    a=p.parse_args()
    folder=ROOT/'reports/s125-research/camera'/f'{datetime.now():%Y%m%d-%H%M%S}-{a.label}'
    folder.mkdir(parents=True,exist_ok=False)
    report={'label':a.label,'ram_writes':False,'firmware_writes':False,'steps':[]}
    def log(key,value):
        report['steps'].append([time.time(),key,value]);(folder/'report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
        print(key,json.dumps(value),flush=True)
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam:
        cl=DebugClient(cam);cl.ram_via_words=True
        log('probe',cl.probe());log('rom_ranges',rom_ok(cl))
        if cl.property(0xd1a6)!=1:raise RuntimeError('Camera must already be in movie mode')
        head=prm.read(cl);log('prm',head)
        if int(head['magic'],16)==prm.P_MAGIC:raise RuntimeError('Armed overrides: baseline refused')
        original={p:cl.property(p) for p in (0xd0a0,0xd1f0)};log('original_properties',{hex(k):v for k,v in original.items()})
        def prop(code,value):
            result=cam.write(0x1016,(code,),bytes([value]))
            log('property_write',{'code':hex(code),'value':value,'response':hex(result[0])})
            if result[0]!=0x2001:raise RuntimeError('Property write refused')
        recording=False;live=False;clean_stop=False;handle=None
        try:
            if original[0xd1f0]!=1:prop(0xd1f0,1)
            if original[0xd0a0]!=a.size:prop(0xd0a0,a.size);time.sleep(1)
            log('events_before',events(cam))
            response=cam.send(0x9201);log('start_liveview',hex(response[0]))
            if response[0]!=0x2001:raise RuntimeError('LiveView refused')
            live=True;time.sleep(1)
            log('preview_jpeg',lv(cam,folder/'preview.jpg'))
            log('D0A4_before',cl.property(0xd0a4))
            response=cam.send(0x920a);log('start_record',hex(response[0]))
            if response[0]!=0x2001:raise RuntimeError('Recording refused')
            recording=True;t0=time.monotonic();time.sleep(2)
            log('record_jpeg',lv(cam,folder/'record.jpg'))
            blocks={}
            for address,length in ((0xc2364900,0x500),(0xc18b6600,0x100),(0xc1f1dbe4,0x1450),(0xc180afc0,0x60)):
                t=time.monotonic();data=cl.ram(address,length);name=f'ram-{address:08x}.bin';(folder/name).write_bytes(data)
                blocks[hex(address)]={'bytes':len(data),'file':name,'elapsed_s':time.monotonic()-t}
            log('ram_blocks_sequential_not_atomic',blocks)
            log('registers',{hex(addr):cl.words(addr).hex() for addr in (0x20069540,0x20069e70,0x20069ed0,0x20380040,0x2038040c,0x203c040c,0x20068210)})
            time.sleep(max(0,a.seconds-(time.monotonic()-t0)))
            response=cam.send(0x920b);recording=False;log('stop_record',hex(response[0]));clean_stop=response[0]==0x2001
            for _ in range(10):
                time.sleep(1);ev=events(cam);log('events_after',ev)
                if isinstance(ev,list):
                    added=[int(v,16) for k,v in ev if k=='0x4002']
                    if added:handle=added[-1];break
            if not handle:raise RuntimeError('No new closed object; do not proceed to another test')
            log('end_liveview',hex(cam.send(0x9202)[0]));live=False
            log('fetch',fetch(cam,handle,folder))
        finally:
            if recording:
                response=cam.send(0x920b);log('emergency_stop',hex(response[0]));clean_stop=response[0]==0x2001
            if live:log('end_liveview_finally',hex(cam.send(0x9202)[0]))
            if clean_stop:
                for code,value in original.items():
                    if cl.property(code)!=value:prop(code,value)
                log('restored_original_properties',True)
            report['audit']=cl.audit
            log('folder',str(folder))

if __name__=='__main__':main()
