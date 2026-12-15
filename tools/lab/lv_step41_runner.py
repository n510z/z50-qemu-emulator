# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 40 (S110 addendum): step-39 recipe + GICD enable/pending snapshots.

The 0x2016 block's IRQ number is the last unknown of the ЭМ-1 frontier.
The firmware enables its IRQs in the GIC distributor during bring-up, so
the ISER words dumped at the end of the run (model vs control) isolate the
IRQs enabled by the capture/audio path that advanced past the 0x2016c010
poll. GICD is at 0x2c000000 (A15MPCORE): ISER0..9 at +0x1100, ISPR at
+0x200 (pending snapshot at the stuck event wait).
Step 39 (S110 ЭМ-1): step-38 sequence + the T10 0x2016 input-block model.

Step 38 reached capture-service mode 2, op-4/op-0x13, slot 10, TG class
config and ch8 sensor exposure commands, then idled polling byte
0x2016c010 bit 1 (pc 0x1026931e, caller 0x10268e77). The firmware never
writes that byte (verified statically); bit 1 is hardware-only, so this
runner arms the explicit hypothesis model (Z50_2016_MODEL=1) to see whether
the capture service advances past the poll. Control run (same recipe, no
flag) must reproduce the step-38 frontier unchanged.

Outputs: reports/lv-step39-2016.json (model on) and
reports/lv-step39-control.json (model off).
"""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
RECV = (0x101fcd41).to_bytes(4, 'little').hex()

FIXTURES = [
    ('0x101acbbc:S@01', '00' * 64),
    ('0x10058e04:0x03040002,S@01', '000000000200000000000000010000000000000002000000000000000000000000000000'),
    ('0x101acb5a:S@01', '00020000' + '00' * 44),
    ('0x10173018:0xc18fbee4,0x80@01', '00'),
    ('0x101c3cfc:0x3dc,1@01', '00'),
    ('0x101c3cfc:0x3dd,1@01', '00'),
    ('0x101c3cdc:0x29e@01', '00'),
    ('0x101c3cfc:0x29e,1@01', '00'),
    ('0x101e500e:0x03020008,0@01', '00'),
    ('0x1005da10:0xc181b090,0x05040016,0@01', '00'),
    ('0x1041e100:0x1a0c,1@01', '00'),
    ('0x101209b8:0@01', '00'),
    ('ramwrite:0xc18faf48:0xe0014:0230@01', '00'),
    ('ramwrite:0xc261ee60:0008048a', '00'),
    ('0x100e4c88:0x1136a49c,0x29@01', '00'),
    ('ramwrite:0xc23879b1:01', '00'),
    ('0x1005d136:0xc181b090,0@01', '00'),
]
SLOTS = [10, 0x1f, 0x23, 4, 5, 6, 7, 8, 9]
for i, slot in enumerate(SLOTS):
    FIXTURES.append(('wait:3', '00'))
    FIXTURES.append(('ramwrite:%s:%s' % (hex(0xc23874fc + slot * 4), RECV), '00'))
FIXTURES.append(('wait:20', '00'))

LABELS = {'0x10143628': 'fe-op', '0x10140f0c': 'slot10-cont', '0x101fb53c': 'mode-exec',
          '0x101fb350': 'transition', '0x1026931e': 'codec-poll'}


def run(out_name, extra_env):
    out = ROOT / ('reports/%s.json' % out_name)
    if out.exists():
        raise SystemExit('output exists: %s' % out)
    cmd = [sys.executable, str(ROOT / 'emulator/lv_step26_probe.py'),
           '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
           '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
           '--device-env', 'Z50_NOR_FLASH=1',
           '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1',
           '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
           '--device-env', 'Z50_CAPTURE_TRACE=1',
           '--device-env', 'Z50_V6_ALL_MODELS=1',
           '--device-env', 'Z50_IMP_COMPLETION_BRIDGE=1',
           '--device-env', 'Z50_FRAME_PERIOD_NS=33333333']
    for kv in extra_env:
        cmd += ['--device-env', kv]
    cmd += ['--prefix', out_name,
            '--point', '0x10143628', '--point', '0x10140f0c', '--point', '0x101fb53c',
            '--point', '0x101fb350', '--point', '0x1026931e',
            '--seconds', '3', '--call-wait', '1',
            '--dump', '0x2c001100:0x28', '--dump', '0x2c001200:0x28',
            '--dump', '0xc1800000:0x20000',
            '--output', str(out)]
    for call, payload in FIXTURES:
        cmd += ['--call-with', call, '--call-payload', payload]
    code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
    report = json.loads(out.read_text(encoding='utf8'))
    print('==', out_name, 'exit', code)
    hits_by_pc = {}
    for f in report.get('debugger_fixtures', []):
        for h in f.get('hits', []) + f.get('hits_after', []):
            pc = h.get('pc')
            if pc in LABELS:
                hits_by_pc.setdefault(pc, []).append(h)
    for pc, hits in hits_by_pc.items():
        print(LABELS[pc], pc, 'hits', len(hits), 'last', {k: hits[-1].get(k) for k in ('r0', 'r1', 'lr') if hits[-1].get(k)})
    exc = report.get('guest_faults', {}).get('exceptions', [])
    print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
    print('emulation_error:', str(report.get('emulation_error'))[:200])
    return report


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'both'
    if which in ('both', 'model'):
        run('lv-step41-vec', ['Z50_2016_MODEL=1'])
    if which in ('both', 'control'):
        pass
