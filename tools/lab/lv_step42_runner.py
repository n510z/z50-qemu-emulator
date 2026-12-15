# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 42 (S111 Ф1/Ф2): step-39 recipe + the T10 IRQ-delivery hypothesis.

S110 ended at FUN_102696b6 sending sibling command 0x11 (write 0x2017f850)
and timing out in tk_wai_flg 0x101731ca (~25 rounds). Static evidence found
in the Ghidra export (read in place, E:\\new\\reports):

  FUN_102690b8 (module init):
      tk_def_int(INTID 0x84 -> dispatcher 0x10268fd2)
      tk_def_int(INTID 0x85 -> 0x10268e78)
      tk_cre_flg object 0xc1d36c40
  dispatcher 0x10268fd2: reads word 0x201605c0, bit 2 -> ISR 0x10268efc
  ISR 0x10268efc: reads byte 0x20160414, bit 2 -> tk_set_flg(0xc1d36c40, 1)
  waiter FUN_102696b6 wakes and reads bytes 0x2017f8c0/f8c4
      (success-path loads at 0x102696f6 / 0x102696fe, capstone-verified)

step-40 dumps show the kernel enables INTID 132/133 itself (ISER4=
0x7fffc03e) and nothing ever pends them (ISPR empty) -> raising line 132
with Z50_2016_IRQ=132 should vector to the REAL firmware dispatcher with
everything downstream being real firmware code. Cause/sub latches and the
response bytes are [ГИПОТЕЗА]/[СИНТЕТИКА] (block unsafe on camera, S86).

Breakpoints: 0x10268fd2 (dispatcher), 0x10268efc (ISR), 0x102696f6 (waiter
woke = decisive), 0x1026931e (old frontier poll).

Outputs: reports/lv-step42-2016.json (Z50_2016_MODEL=1 Z50_2016_IRQ=132)
and reports/lv-step42-control.json (no flags; must stay at the old
frontier: many codec-poll hits, zero dispatcher/ISR/wake hits).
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
          '0x101fb350': 'transition', '0x1026931e': 'codec-poll',
          '0x10268fd2': 'int132-dispatch', '0x10268efc': 'int132-isr',
          '0x102696f6': 'resp-read', '0x102515b6': 'xfer-copy0x80'}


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
            '--point', '0x10268fd2', '--point', '0x10268efc', '--point', '0x102696f6',
            '--point', '0x102515b6',
            '--dump', '0xc1801500:0x20', '--dump', '0xc1d36c40:0x90',
            '--seconds', '3', '--call-wait', '1',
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
    for pc, hits in sorted(hits_by_pc.items()):
        print(LABELS[pc], pc, 'hits', len(hits), 'last', {k: hits[-1].get(k) for k in ('r0', 'r1', 'lr') if hits[-1].get(k)})
    for want in ('0x10268fd2', '0x10268efc', '0x102696f6', '0x102515b6'):
        if want not in hits_by_pc:
            print(LABELS[want], want, 'hits 0')
    exc = report.get('guest_faults', {}).get('exceptions', [])
    print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
    print('emulation_error:', str(report.get('emulation_error'))[:200])
    return report


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'both'
    if which in ('both', 'model'):
        run('lv-step42-2016', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132'])
    if which in ('both', 'control'):
        run('lv-step42-control', [])
