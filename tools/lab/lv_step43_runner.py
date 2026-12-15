# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 43 (S111 Ф2-продолжение): step-42 recipe + a TEST-ONLY injection that
completes the DisSvD00 data phase.

Step-42 proved the block IRQ delivery (152 real dispatcher/ISR hits) but the
transfer engine FUN_10251520 still fails: after the sibling submit it waits
for event 2 on flag object 0xc1d53788 (TMO 1000) and checks DAT_c1809004==1
(struct at 0xc1808fec: +0 callback, +0x18 status, +0x20 ctx). Statically
NOBODY in EG sets that flag bit / status directly (the message-pump callback
FUN_1005980e case 0x12 is itself registered indirectly; the 1036-module
notification callback 0x1036bf28 only posts a message).

This runner injects the completion ONCE, exactly like the ptp_virtual_session
transport stub (gdb into the RUNNING image; firmware file untouched):
    ramwrite 0xc1809004 = 1            (word, r4+0x18)
    call 0x10173180(0xc1d53788, 2)     (firmware tk_set_flg wrapper)
[ГИПОТЕЗА]/[СИНТЕТИКА]: this scaffolding lives ONLY in this runner; the QEMU
default and Z50_2016_MODEL runs without it are unchanged (step-42 control).

Success signal: breakpoint 0x102515b6 (FUN_1026a2dc copies 0x80 ring bytes)
starts hitting; then we observe what the service does with the (zero) ring
data and where the boot chain moves next.

Outputs: reports/lv-step43-inject.json (model + injection).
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
# --- test-only data-phase completion injection [ГИПОТЕЗА][СИНТЕТИКА] ---
FIXTURES.append(('wait:3', '00'))
FIXTURES.append(('ramwrite:0xc1809004:01000000', '00'))
FIXTURES.append(('0x10173180:0xc1d53788,2@01', '00'))
FIXTURES.append(('wait:6', '00'))
FIXTURES.append(('ramwrite:0xc1809004:01000000', '00'))
FIXTURES.append(('0x10173180:0xc1d53788,2@01', '00'))
FIXTURES.append(('wait:20', '00'))

LABELS = {'0x10143628': 'fe-op', '0x10140f0c': 'slot10-cont', '0x101fb53c': 'mode-exec',
          '0x101fb350': 'transition', '0x1026931e': 'codec-poll',
          '0x10268fd2': 'int132-dispatch', '0x10268efc': 'int132-isr',
          '0x10268eaa': 'sibling-submit', '0x102515b6': 'xfer-copy0x80'}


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
            '--point', '0x10268fd2', '--point', '0x10268efc', '--point', '0x10268eaa',
            '--point', '0x102515b6',
            '--dump', '0xc1801500:0x20', '--dump', '0xc1808fec:0x40',
            '--dump', '0xc1d36c40:0x90', '--dump', '0xc1d53788:0x10',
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
    for want in ('0x10268fd2', '0x10268efc', '0x10268eaa', '0x102515b6'):
        if want not in hits_by_pc:
            print(LABELS[want], want, 'hits 0')
    for inj in report.get('debugger_fixtures', []):
        if inj.get('call', '').startswith('ramwrite:0xc1809004') or \
           inj.get('call', '').startswith('0x10173180'):
            print('inject:', inj.get('call'), '->', inj.get('result'), 'readback', str(inj.get('readback'))[:16])
    exc = report.get('guest_faults', {}).get('exceptions', [])
    print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
    print('emulation_error:', str(report.get('emulation_error'))[:200])
    return report


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'both'
    if which in ('both', 'model'):
        run('lv-step43-inject', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132'])
    if which in ('both', 'control'):
        run('lv-step43-control', [])
