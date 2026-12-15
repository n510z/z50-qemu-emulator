# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 44 (S112 A2): runtime confirmation of the module-101f StartLV wait map
(docs/reports/a1-101f-wait-map-s112.json, decoded statically this session).

Chain under test (all real firmware code, no injections in this runner):
  StartLV action FUN_101f7134
    -> FUN_101f5e78(4)  submit op-4 + wait flag 0xc23877a4 bit 0x10
       (completion set by thunk 0x1015ca86(op,state), module 1015)
    -> FUN_101731ca(0xc23877a4, 0x40000)  wait frontend-ready
       (set by FUN_101f6920(result) <- FUN_101fc01e <- router FUN_101fcd40
        on message 0x4150018; also mirrored by router FUN_10200b5c in 1020)
Recipe = step-42 (slot seeding + T10 0x2016 IRQ model); the step-43 HDMI
injection is intentionally NOT here.

Breakpoints log r0/r1 per hit, so the report shows:
  - which ops complete (thunk hits, r0=op r1=state),
  - which message ids actually reach both routers (r0=msg),
  - whether 0x4150018 / FUN_101fc01e / FUN_101f6920 ever run,
  - frontend state byte 0xc23879e8 and transition table 0xc18c10b4 at stop.

Outputs: reports/lv-step44-101f.json (model) + lv-step44-control.json.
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
# real StartLV call, same homolog as lv_assist_probe honest mode (UI caller
# 0x10521d84 context; 0x10535f2c -> 0x101f7052 StartCameraLiveView)
FIXTURES.append(('wait:2', '00'))
FIXTURES.append(('0x10535f2c:S,0,S+0x10', '00' * 32))
FIXTURES.append(('wait:3', '00'))

LABELS = {
    '0x101f7134': 'startlv-action',
    '0x101f7052': 'start-camera-lv',
    '0x101f5e78': 'op-submit-wait',
    '0x1015ca86': 'thunk-op-complete',
    '0x101f6920': 'frontend-ready-set',
    '0x101fc01e': 'frontend-evt-handler',
    '0x101fcd40': 'router-101f',
    '0x10200b5c': 'router-1020',
    '0x10204ef6': 'frontend-state-op',
    '0x101fd1ce': 'capture-init',
    '0x1006bc86': 'abort-evt-handler',
    '0x1005c7f4': 'sink-notify',
    '0x1005da10': 'sensorsvc-msg',
    '0x10058c08': 'appctl-power-msg',
    '0x1015cc0c': 'drv-stop-1',
    '0x1015c916': 'drv-stop-2',
    '0x100d99e2': 'sdes-mode-write',
    '0x10117444': 'sdes-irq-init',
    '0x101173e1': 'int87-handler',
    '0x1011740b': 'int86-handler',
    '0x1005ca8e': 'async-completion-dispatch',
    '0x10143628': 'fe-op',
    '0x101fb53c': 'mode-exec',
    '0x101731ca': 'wai-flg',
    '0x10268fd2': 'int132-dispatch',
}
POINTS = list(LABELS)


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
    cmd += ['--prefix', out_name]
    for p in POINTS:
        cmd += ['--point', p]
    for d in ('0xc23877a4:0x10',      # the capture event flag word
              '0xc18c0e1c:0x30',      # state bytes incl 0xc18c0e22 result
              '0xc23879e8:0x10',      # frontend state
              '0xc18c10b4:0x40',      # 7x7 transition table
              '0xc23874fc:0x90',      # receiver slots
              '0xc181b090:0x300',     # sensor-service ctx incl sink +0x2d8..0x2f0
              '0xc1f99c88:0x40',     # inner sink object (event at +0x1c)
              '0xc1800440:0x40',     # kernel int-table entries for 0x56-0x58 region
              '0xc1901e70:0x40'):    # intno->message table (282 = 0x41090c02)
        cmd += ['--dump', d]
    cmd += ['--seconds', '3', '--call-wait', '1', '--output', str(out)]
    for call, payload in FIXTURES:
        cmd += ['--call-with', call, '--call-payload', payload]
    # S112: intermittent host/guest flakes (gdb connect 0.2 s timeout, cold
    # binary; guest boot stall at ~637 traces) - retry once on failure.
    for attempt in (1, 2):
        code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
        try:
            report = json.loads(out.read_text(encoding='utf8'))
        except (OSError, ValueError):
            report = None
        if report is not None and not report.get('emulation_error') and attempt == 1:
            break
        if report is not None and attempt == 1:
            print('retrying after emulation_error:', report.get('emulation_error'))
            out.unlink()
        if code == 0 and report is not None:
            break
    print('==', out_name, 'exit', code, 'attempt', attempt)
    hits_by_pc = {}
    for f in report.get('debugger_fixtures', []):
        for h in f.get('hits', []) + f.get('hits_after', []):
            pc = h.get('pc')
            if pc in LABELS:
                hits_by_pc.setdefault(pc, []).append(h)
    for pc, hits in sorted(hits_by_pc.items()):
        args = [(h.get('r0'), h.get('r1')) for h in hits]
        uniq = []
        for a in args:
            if a not in uniq:
                uniq.append(a)
        print('%-20s %s hits %d  r0/r1 seen: %s' % (LABELS[pc], pc, len(hits), uniq[:12]))
    for pc in LABELS:
        if pc not in hits_by_pc:
            print('%-20s %s hits 0' % (LABELS[pc], pc))
    for addr, data in (report.get('dumps') or {}).items():
        print('dump', addr, str(data)[:96])
    exc = report.get('guest_faults', {}).get('exceptions', [])
    print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
    print('emulation_error:', str(report.get('emulation_error'))[:200])
    return report


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'both'
    if which in ('both', 'model'):
        run('lv-step44-101f', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132'])
    if which == 'sdes':
        run('lv-step44-sdes', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132', 'Z50_SDES_MODEL=1'])
    if which in ('both', 'control'):
        run('lv-step44-control', [])
