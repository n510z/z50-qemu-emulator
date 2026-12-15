"""Reproduce offline hardware evidence from completed, hashed capture blocks."""
import hashlib
import argparse
import json
from pathlib import Path
import struct
from read_s77_irq import load_sequence_capture

ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/'reports/usb-captures/20261103-083558-v11-s77-b738'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture',type=Path,default=FOLDER)
    p.add_argument('--output',type=Path,default=ROOT/'reports/v11-s77-b738-analysis.json')
    p.add_argument('--operator-observation',default='not yet reported')
    a=p.parse_args();folder=a.capture.resolve()
    if not a.output.resolve().is_relative_to(ROOT):p.error('Output outside workspace')
    r=json.loads((folder/'report.json').read_text(encoding='utf8'))
    snapshots={s['stage']:s for s in r['snapshots']}
    def data(stage,name):
        meta=snapshots[stage]['blocks'][name]
        value=(folder/f'{stage}-{name}.bin').read_bytes()
        if not meta['complete'] or len(value)!=meta['length'] or hashlib.sha256(value).hexdigest()!=meta['sha256']:
            raise ValueError('Capture integrity failure')
        return value
    snap=data('irq-before-stop','release_snapshot')
    word=lambda off:struct.unpack_from('<I',snap,off)[0]
    irq=load_sequence_capture(folder)
    error_candidates=[e for e in irq['entries'] if e['group']==1 and int(e['status'],0)&0x014a0000==0]
    result=dict(source=str(folder),firmware=r['firmware_identity']['matches'],
                snapshot_atomic=False,root_cause='unknown',open_gate_recording_verified=False,
                operator_observation=a.operator_observation,
                stop_command_acknowledged=irq['stop_acknowledged'],settings_restored=r.get('settings_restored',False),
                override_hits=struct.unpack_from('<I',data('record-0','filter_override'),60)[0],
                resizer_lines=struct.unpack_from('<I',data('record-0','line_count'),8)[0],
                vertical_b=struct.unpack_from('<I',data('record-0','vertical'),28)[0]>>16,
                irq=dict(count=irq['count_before'],capacity_reached=irq['capacity_reached'],
                         groups=sorted(set(e['group'] for e in irq['entries'])),
                         group1_error_candidates=error_candidates,
                         first_error_proven=False,
                         limitation='Count reserves before publication; group/status alone cannot establish root cause or global IRQ ordering'),
                release=dict(caller_lr=hex(word(0)),dual=word(12),
                             imp0_progress=hex(word(0x1a0+0x360)),imp1_progress=hex(word(0x5a0+0x360)),
                             imp0_size=hex(word(0x1a0+0x48)),imp1_size=hex(word(0x5a0+0x48)),
                             imp0_status=hex(word(0x1a0+8)),imp1_status=hex(word(0x5a0+8))))
    a.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result))


if __name__=='__main__':main()
