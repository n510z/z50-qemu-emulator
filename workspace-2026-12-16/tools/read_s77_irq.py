# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode a bounded S77 IRQ capture. Reads files only; never arms or contacts a camera."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
TAGS = {0:'IMP0 callback 0x100e167e',1:'IMP1 single 0x100e15fc',2:'IMP1 dual 0x100e159e'}


def decode(override_before, log, override_after):
    if len(override_before)!=64 or len(override_after)!=64 or len(log)!=640:
        raise ValueError('Expected 64-byte OVR snapshots and 640-byte IRQ ring')
    before = struct.unpack('<16I',override_before)
    after = struct.unpack('<16I',override_after)
    if before[0]!=0x5452564f or after[0]!=before[0]:
        raise ValueError('S73/S77 override magic absent: cannot attribute uninitialized RAM to an IRQ log')
    if before[13]>40 or after[13]>40 or after[13]<before[13]:
        raise ValueError('Invalid/reset IRQ count')
    entries=[]
    # S77 increments count BEFORE storing the record. A stable count does not
    # prove publication, and concurrent callbacks are not serialized. Preserve
    # this limitation instead of reporting the final entry as atomic evidence.
    for index in range(before[13]):
        tag_group,status,p0,p1=struct.unpack_from('<4I',log,index*16)
        tag,group=tag_group>>24,tag_group&0xffffff
        if tag not in TAGS and index < before[13]-1:
            raise ValueError(f'Unknown callback tag {tag}, entry {index}')
        entries.append(dict(index=index,callback=TAGS.get(tag,'unknown/unpublished'),group=group,status=hex(status),
                            potentially_partial=index==before[13]-1,
                            done_mask_bits=hex(status&0x014a0000),
                            imp0=dict(lines=p0>>16,tile_width=p0&65535),
                            imp1=dict(lines=p1>>16,tile_width=p1&65535)))
    return dict(kind='decoded_hardware_input',entries=entries,count_before=before[13],
                count_after=after[13],stable_count=before[13]==after[13],
                logger_count_is_reservation_not_commit=True,capture_atomic=False,
                capacity_reached=after[13]==40,reset_or_rearm_during_capture_not_excluded=True,
                hardware_fault_cause='unknown',model_validation=False,
                scope='S77 append-log interpretation; IRQ words do not by themselves prove root cause')


def load_capture(folder):
    folder=Path(folder).resolve()
    if not (folder/'snapshot.json').exists():
        return load_sequence_capture(folder)
    report=json.loads((folder/'snapshot.json').read_text(encoding='utf-8'))
    if report.get('outcome')!='captured' or report.get('profile')!='irq' or not report.get('mode_stable'):
        raise ValueError('Require a completed video-mode IRQ capture')
    blocks={m['name']:m for m in report['measurements']}
    data=[]
    for name in ('override_before','irq_log','override_after'):
        m=blocks[name];path=(folder/m['file']).resolve()
        if not path.is_relative_to(folder):raise ValueError('Capture file escapes folder')
        value=path.read_bytes()
        if not m.get('complete') or len(value)!=m['length'] or hashlib.sha256(value).hexdigest()!=m['sha256']:
            raise ValueError(f'Capture integrity failure: {name}')
        data.append(value)
    return decode(*data)


def load_sequence_capture(folder):
    """Accept completed IRQ evidence even when subsequent camera stop failed."""
    folder=Path(folder).resolve()
    report=json.loads((folder/'report.json').read_text(encoding='utf8'))
    identity=report.get('firmware_identity',{}).get('matches')
    if identity not in (['S77'],['S78'],['S79'],['S80'],['S81']):
        raise ValueError('Require S77-S80 ROM fingerprint for sequence IRQ interpretation')
    snapshots=[s for s in report.get('snapshots',[]) if s.get('stage')=='irq-before-stop']
    if len(snapshots)!=1 or not snapshots[0].get('mode_stable'):
        raise ValueError('Require completed video-mode IRQ snapshot')
    snap=snapshots[0];data=[]
    for name in ('override_before','irq_log','override_after'):
        block=snap['blocks'][name]
        value=(folder/f'irq-before-stop-{name}.bin').read_bytes()
        if not block.get('complete') or len(value)!=block['length'] or hashlib.sha256(value).hexdigest()!=block['sha256']:
            raise ValueError(f'Capture integrity failure: {name}')
        data.append(value)
    result=decode(*data)
    if identity in (['S79'],['S80'],['S81']):  # S80 keeps the S79 prestart layout
        block=snap['blocks'].get('prestart',{})
        if block.get('complete'):
            value=(folder/'irq-before-stop-prestart.bin').read_bytes()
            if len(value)!=64 or hashlib.sha256(value).hexdigest()!=block.get('sha256'):
                raise ValueError('Capture integrity failure: prestart')
            words=struct.unpack('<16I',value)
            offsets=(0x20,0x24,0x28,0x218,0x21c,0x220,0x224)
            ready=words[0]==0x31524550 and struct.unpack_from('<I',data[0],0x30)[0]==1
            result['prestart']=dict(available=ready,caller_lr=hex(words[1]),atomic=False,
                units=[{hex(off):hex(words[2+unit*7+n]) for n,off in enumerate(offsets)} for unit in (0,1)] if ready else [])
        else:result['prestart']=dict(available=False)
    result.update(sequence_outcome=report.get('outcome'),
                  firmware_match=identity[0],
                  stop_acknowledged=report.get('stop_acknowledged',any(s.get('step')=='EndMovieRecord' and s.get('response')=='0x2001' for s in report.get('steps',[]))),
                  snapshot_started=snap['started'],snapshot_finished=snap['finished'])
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not a.output.resolve().is_relative_to(ROOT):p.error('Output must remain inside emulator workspace')
    result=load_capture(a.capture)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(entries=len(result['entries']),stable=result['stable_count'])))


if __name__=='__main__':main()
