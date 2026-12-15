# SPDX-License-Identifier: GPL-3.0-or-later
"""S36-diag in full QEMU: hook transparency and arm/record/dump path.

1. Equivalence: the same native call 0x101159d8(r0, r1, r2) (debugger-supplied
   structs, explicit fixture) on the reference EG (S35) and on S36 with the
   hook UNARMED must produce the same capture-register writes (Z50_CAPTURE_TRACE)
   and the same r0. The hook runs in photo mode too, so this is the safety test.
2. Armed: logger(preview state) arms, two hooked calls are recorded,
   logger(record state, size 2) cleans the scratch and writes A:\\WHK20.BIN to a
   disposable SD copy; the file is extracted and decoded.
Fixtures: r1/r2 contents and state blocks are synthetic; no sensor/ISP runs.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

from session_z50 import Session
import record_probe
import fat_list
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b
import read_diag_s36

HOOK = 0x101159d8
STATE_AT = 0xe1f00000
# The 0x20068xxx RAW block is logged by the generic MMIO model, not the capture-trace model.
W = re.compile(r'Z50_(?:CAPTURE_TRACE W|MMIO W) 0x([0-9a-f]+) (?:size=\d+ )?value=0x([0-9a-f]+)')


def struct_a(y0):
    a = bytearray(0x40)
    a[0] = 0x38
    a[2:4] = y0.to_bytes(2, 'little')
    a[4:12] = bytes.fromhex('e015660c00000000')
    return bytes(a)


def call_hook(s, y0):
    blob = struct_a(y0) + bytes.fromhex('00ba0100') + bytes(0x3c)
    r0, _ = record_probe.call_on(s, '02', HOOK, [0, ('scratch', 0), ('scratch', 0x40)], payload=blob, seconds=20)
    return r0


def writes(folder):
    log = (folder/'devices.log').read_text(encoding='utf-8', errors='replace')
    return [(m[1], m[2]) for m in W.finditer(log) if m[1].startswith('20068')]


def run_equivalence(firmware, prefix):
    s = Session(prefix, firmware=firmware, sd_image=ROOT/'emulator/.local/sd-lab.img',
                device_env={'Z50_CAPTURE_TRACE': '1'})
    try:
        s.run_to(0x100531bc)
        s.run_for(1)
        record_probe.write(s, 0xd0395e00, bytes(16))           # hook unarmed
        r0 = call_hook(s, 186)
        out = dict(r0=hex(r0), outcome='completed')
    except Exception as e:
        out = dict(outcome='emulation_error', error=str(e)[:300])
    finally:
        s.close()
    out['writes'] = writes(s.out)
    out['guest_faults'] = guest_fault_evidence(s.out)['exceptions']
    return out


def run_armed(firmware, manifest, prefix):
    logger = int(manifest['layout']['logger'], 16)
    sd_src = ROOT/'emulator/.local/sd-4g.img'
    with tempfile.NamedTemporaryFile(prefix=prefix+'-', suffix='.img', dir=ROOT/'emulator/.local', delete=False) as f:
        sd = Path(f.name)
    shutil.copyfile(sd_src, sd)
    s = Session(prefix, firmware=firmware, sd_image=sd, sd_writable=True,
                device_env={'Z50_EXMCU_TEST_DEVICE': '1', 'Z50_EXMCU_SYSTEM': '1', 'Z50_CAPTURE_TRACE': '1'})
    out = {}
    try:
        s.run_to(0x100531bc)
        s.run_for(6)
        record_probe.write(s, 0xd0395e00, bytes(16))
        state = bytearray(0x500)
        state[0], state[4], state[0x491] = 1, 1, 2               # movie, preview branch, 4K
        for i in range(0, 0x500, 256):
            record_probe.write(s, STATE_AT+i, bytes(state[i:i+256]))
        record_probe.call_on(s, '02', logger, [('scratch', 0), STATE_AT, 0x1b, 0], payload=bytes(0x80), seconds=20)
        out['armed_word'] = s.remote.memory(0xd0395e00, 4).hex()
        out['hook_r0'] = [hex(call_hook(s, y)) for y in (186, 190)]
        state[4] = 0                                             # record branch (stop)
        record_probe.write(s, STATE_AT, bytes(state[:256]))
        record_probe.call_on(s, '02', logger, [('scratch', 0), STATE_AT, 0x1b, 0], payload=bytes(0x80), seconds=30)
        record_probe.observe(s, 5)
        out['armed_after_dump'] = s.remote.memory(0xd0395e00, 4).hex()
        out['outcome'] = 'completed'
    except Exception as e:
        out.update(outcome='emulation_error', error=str(e)[:300])
    finally:
        s.close()
    out['guest_faults'] = guest_fault_evidence(s.out)['exceptions']
    out['files'] = []
    for e in fat_list.entries(sd):
        if e['path'].startswith('/WHK') and not e['directory']:
            data = fat_list.read_file(sd, e['path'])
            dest = s.out/Path(e['path']).name
            dest.write_bytes(data)
            out['files'].append(read_diag_s36.decode(dest, manifest['hook']))
    sd.unlink()
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--reference', type=Path, required=True, help='Same build without the hook (S35)')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    manifest = json.loads(a.firmware.with_suffix('.json').read_text(encoding='utf-8'))
    ref = run_equivalence(a.reference, a.output.stem+'-ref')
    hooked = run_equivalence(a.firmware, a.output.stem+'-hooked')
    armed = run_armed(a.firmware, manifest, a.output.stem+'-armed')
    files = armed.get('files', [])
    report = dict(firmware=b.sha(a.firmware.read_bytes()), reference=b.sha(a.reference.read_bytes()),
                  equivalence=dict(reference=ref, hooked=hooked,
                                   identical=ref['outcome'] == hooked['outcome'] == 'completed'
                                   and len(ref['writes']) >= 4
                                   and ref['writes'] == hooked['writes'] and ref['r0'] == hooked['r0']
                                   and not ref['guest_faults'] and not hooked['guest_faults']),
                  armed=armed,
                  armed_passed=armed.get('outcome') == 'completed' and not armed['guest_faults']
                  and len(files) == 1 and files[0]['count'] == 2
                  and [e['raw_start_y'] for e in files[0]['entries']] == [186, 190]
                  and armed.get('armed_after_dump') == '00000000',
                  fixtures='debugger-supplied r1/r2 structs and state blocks; no capture pipeline')
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(dict(equivalence=report['equivalence']['identical'], writes=len(ref['writes']),
                          armed_passed=report['armed_passed'], files=[(f['file'], f['count']) for f in files],
                          armed_word=armed.get('armed_word'), errors=[ref.get('error'), hooked.get('error'), armed.get('error')])))
    return 0 if report['equivalence']['identical'] and report['armed_passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
