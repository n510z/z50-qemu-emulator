"""Link timestamped camera request inputs to native selectors without replaying BSS."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from recording_lab import Context,RAM,load_image
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_PC,UC_ARM_REG_LR

ROOT=Path(__file__).resolve().parents[1]
BASE=0x10020000


def block(folder,snapshot,name):
    meta=snapshot['blocks'][name]
    p=folder/f"{snapshot['stage']}-{name}.bin"
    data=p.read_bytes()
    if not meta.get('complete') or len(data)!=meta['length'] or hashlib.sha256(data).hexdigest()!=meta['sha256']:
        raise ValueError(f'Invalid capture block {p}')
    return data


def native_selection(image,request,blob2):
    c=Context(image)
    c.write(RAM,request+bytes(256-len(request)))
    column=c.call(0x1011b8e6,(RAM,))&65535
    if column>=24:raise ValueError(f'Unsupported native column {column}')
    modes=[image[0x119a9f2e-BASE+row*24+column] for row in range(3)]
    # Select calibration under a declared ready-state fixture. Stop at the
    # hardware consumer boundary; do not synthesize its completion.
    gate_base=struct.unpack_from('<I',image,0x1011b838-BASE)[0]-0xa8
    ctx=struct.unpack_from('<I',image,0x1011b818-BASE)[0]
    c.map(gate_base,0x40);c.word(gate_base+0x1c,1)
    c.map(ctx,0x20);c.word(ctx+0x18,blob2)
    calls=[]
    def boundary(u,address,size,data):
        calls.append(dict(pointer=u.reg_read(UC_ARM_REG_R0),length=u.reg_read(UC_ARM_REG_R1)))
        u.reg_write(UC_ARM_REG_R0,0)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
    h=c.u.hook_add(UC_HOOK_CODE,boundary,begin=0x10120ab6,end=0x10120ab6)
    try:c.call(0x1011b69a,(RAM,))
    finally:c.u.hook_del(h)
    return dict(request_id=request[0],column=column,mode_ids_by_row=modes,
                calibration_consumer_calls=calls,calibration_hardware_executed=False,
                fixtures=['request bytes only; remaining request structure zeroed',
                          'native initialized data and explicit ready flag; captured blob2 pointer',
                          '0x10120ab6 intercepted to observe arguments, not peripheral execution'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,required=True)
    p.add_argument('--capture',type=Path,nargs='+',required=True)
    p.add_argument('--calibration',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not a.output.resolve().is_relative_to(ROOT):p.error('Output outside workspace')
    image=load_image(a.firmware)
    cal=json.loads((a.calibration/'snapshot.json').read_text(encoding='utf8'))
    blocks={}
    for m in cal['measurements']:
        path=(a.calibration/m['file']).resolve()
        if not path.is_relative_to(a.calibration.resolve()):raise ValueError('Invalid calibration path')
        data=path.read_bytes()
        if not m['complete'] or len(data)!=m['length'] or hashlib.sha256(data).hexdigest()!=m['sha256']:
            raise ValueError('Invalid calibration bytes')
        blocks[m['name']]=(m,data)
    modes_raw=blocks['sensor_modes_24'][1]
    cases=[]
    for folder in a.capture:
        report=json.loads((folder/'report.json').read_text(encoding='utf8'))
        for snapshot in report['snapshots']:
            if snapshot.get('stage')=='irq-before-stop':continue
            req=block(folder,snapshot,'sensor_request');ctx=block(folder,snapshot,'sensor_context')
            tg=block(folder,snapshot,'tg');raw=block(folder,snapshot,'raw')
            selected=native_selection(image,req,struct.unpack_from('<I',ctx,0x18)[0])
            tg_width=struct.unpack_from('<I',tg,4)[0]>>16;tg_rows=struct.unpack_from('<I',tg,12)[0]&65535
            matching=[]
            for row,mode in enumerate(selected['mode_ids_by_row']):
                hw=struct.unpack_from('<40H',modes_raw,mode*80)
                if (hw[28],hw[12])==(tg_width,tg_rows):matching.append(dict(row=row,mode=mode))
            linked=[]
            for call in selected['calibration_consumer_calls']:
                linked.extend(dict(name=name,sha256=m['sha256']) for name,(m,data) in blocks.items()
                              if int(m['address'],0)==call['pointer'] and m['length']==call['length'])
            cases.append(dict(capture=str(folder),stage=snapshot['stage'],capture_outcome=report['outcome'],
                              selection=selected,tg_size=[tg_width,tg_rows],raw_size_word=hex(struct.unpack_from('<I',raw,12)[0]),
                              matching_mode_rows=matching,selected_calibration=linked,
                              mode_record_matches=bool(matching),calibration_pointer_matches=len(linked)==1,
                              input_intervals={n:{k:snapshot['blocks'][n].get(k) for k in ('started','finished')}
                                               for n in ('sensor_request','sensor_context','tg')}))
    result=dict(firmware=str(a.firmware),firmware_sha256=hashlib.sha256(image).hexdigest(),cases=cases,
                installed_firmware_identity_separate=True,autonomous_boot_verified=False,
                passed=bool(cases) and all(c['mode_record_matches'] and c['calibration_pointer_matches'] for c in cases))
    a.output.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(dict(passed=result['passed'],cases=len(cases),failed=[(c['stage'],c['tg_size']) for c in cases if not c['mode_record_matches'] or not c['calibration_pointer_matches']])))
    return int(not result['passed'])


if __name__=='__main__':raise SystemExit(main())
