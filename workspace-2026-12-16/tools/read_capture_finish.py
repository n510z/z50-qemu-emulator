"""Decode the CaptureService/BACKEND state saved by z50_sequence_capture (S90-r1).

Addresses come from the selected EG (0x1013c876, 0x10142342, 0x1020cc66, 0x101491b4). Values are read
non-atomically; a value here is an observation, not a proof of the failing call. The job result word
is not cleared between runs, so it means nothing until the mask has reached 0x1f.
"""
import argparse
import json
from pathlib import Path


def words(block):
    return {int(k,16):int(v,16) for k,v in block['words'].items()}


def byte(w,address):
    return (w.get(address&~3,0)>>(8*(address&3)))&0xff


def decode(snapshot):
    b=snapshot['blocks'];state=words(b['capture_state']);box=words(b['backend_mailbox'])
    out=dict(stage=snapshot['stage'],state=byte(state,0xc18c05f9),stage_0x11=byte(state,0xc18c0609),
             frames_in_flight=state.get(0xc18c0650),completion_mask=hex(state.get(0xc18c0654,0)),
             backend_state=byte(box,0xc1890931),backend_type=byte(box,0xc1890932))
    if 'backend_queues' in b:
        q=words(b['backend_queues'])
        out['stage_queue_counts']={hex(a):q.get(a+8) for a in (0xc233f2a0,0xc233f2c0,0xc233f2e0)}
    if 'fe_lists' in b:
        f=words(b['fe_lists'])
        out['fe_list_counts']={hex(a):f.get(a+8) for a in (0xc261ddac,0xc261ddcc,0xc261ddec,0xc261de0c)}
        out['fe_active_count']=words(b['fe_active']).get(0xc25590fc)
        out['fe_pending_events']=hex(words(b['fe_counters']).get(0xc18db5c8,0))
        i=words(b['isp_irq']);out['isp']={hex(a):hex(i.get(a,0)) for a in (0x20068200,0x20068210,0x20068220,0x20068230)}
    if 'capture_job' in b:
        job=words(b['capture_job']);lst=words(b['frame_list'])
        out.update(pending_job=hex(box.get(0xc1890988,0)),job_result_stale_possible=hex(job.get(0xc2380dd8,0)),
                   frame_list_count=lst.get(0xc233f314),movie_state=hex(words(b['movie_app']).get(0xc18e70b0,0)))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);a=p.parse_args()
    report=json.loads(a.report.read_text(encoding='utf8'))
    for snapshot in report.get('snapshots',[]):
        if 'capture_state' in snapshot.get('blocks',{}):
            print(json.dumps(decode(snapshot)))


if __name__=='__main__':main()
