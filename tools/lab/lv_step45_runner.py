# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 45 (S113 A3): identify the error-5 producer that aborts StartLV op-0.

Recipe = step 44 (slot seeding + T10 0x2016 IRQ model + real StartLV call),
driven through emulator/lv_step45_probe.py which adds:
  - point 0x1005c8a8 = the APPCTL dispatcher ENTRY (all messages, including
    the 0x04xxxxxx async completion that reaches 0x1006bc86 with lr 0x1005cab1
    in lv-step44-control; the old point 0x1005ca8e is an interior switch arm
    that never ran);
  - Z2 write watchpoints on the completion request words (status +0x10,
    event +0x1c) so the writer of {op=0, err=5} is captured to the instruction.
Dropped vs step 44: the 0x101731ca wai-flg point (4093 hits of noise).
Outputs: reports/lv-step45-model.json (model env). Retry up to 3 attempts on
emulation_error (S112 intermittent early-boot stall, ~50%).
"""
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
RECV = (0x101fcd41).to_bytes(4, 'little').hex()

FIXTURES = [
    # S113: the op trampoline 0x1005f35a jumps to [0xc18c0e40]; in our boot it
    # holds the failure-reporter 0x1005e1ea (arm idx 0 = post {1,5}). Capture
    # the pointer (and the module-1025 guard flag DAT_c181d80c) right after
    # boot, before any fixture touches the service.
    ('dump:0xc18c0e40:0x10', '00'),
    ('dump:0xc181d80c:0x8', '00'),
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
# S113 camera evidence (reports/usb-captures/s113-conv-check): in movie preview
# the completion sink [APPCTL ctx+0x134] = 0xc181b96c (AppcStateLv object; its
# vtable+0x60 = 0x1006b17b maps {kind,phase} to LV state ops - phase 5 is NOT
# an error). Our boot leaves the still-capture sink 0xc181bc78 there, whose
# +0x60 = 0x1006bc86 aborts op-0 on {1,5}. Seed the camera's movie sink.
FIXTURES.append(('ramwrite:0xc181b1c4:6cb981c1', '00'))
# StartCameraLiveView guards (S113 statics): mode==2 -> early 0x1c (LV already
# up); mode==0 -> other branch; mode NOT in {0,2} -> submits op-3 via
# FUN_101f5e78(3) after query(0x28)==0. Camera preview shows mode=2 (LV
# RUNNING); the START moment is the transition state -> seed mode=1.
FIXTURES.append(('ramwrite:0xc18c0e1e:01', '00'))
FIXTURES.append(('dump:0xc18c0e1c:0x8', '00'))
FIXTURES.append(('wait:2', '00'))
FIXTURES.append(('0x10535f2c:S,3,S+0x10', '00' * 32))
FIXTURES.append(('wait:3', '00'))
# A1 "thunk" modes append (module main): pre-complete op-3 with a chosen code
# (thunk(op,code) = write [0xc18c0e1c]=code + set flag bit 1<<op), then call
# StartLV again. The wait clears its bit only AFTER returning, so a pre-set
# bit 8 makes FUN_101f5e78(3) skip the wait and read the shared code byte -
# verifying which code the real producer must write for an honest 0.

LABELS = {
    '0x1005c8a8': 'appctl-dispatch',
    '0x1005e1ea': 'driver-notify-forward',
    '0x101f706a': 'startlv-real-path',
    '0x101f7088': 'startlv-op3-submit',
    '0x101f70a2': 'startlv-mode0-branch',
    '0x1006bc86': 'abort-evt-handler',
    '0x1015ca86': 'thunk-op-complete',
    '0x100d99e2': 'sdes-mode-write',
    '0x1005da10': 'sensorsvc-msg',
    '0x1015cc0c': 'drv-stop-1',
    '0x1015c916': 'drv-stop-2',
    '0x101f7134': 'startlv-action',
    '0x101f7052': 'start-camera-lv',
    '0x101f5e78': 'op-submit-wait',
    '0x101f6920': 'frontend-ready-set',
    '0x101fc01e': 'frontend-evt-handler',
    '0x101fcd40': 'router-101f',
    '0x10204ef6': 'frontend-state-op',
    '0x10058c08': 'appctl-power-msg',
    '0x1005c7f4': 'sink-notify',
    '0x10099ec8': 'power-state-trans',
    '0x10143628': 'fe-op',
    '0x1006b17a': 'appcstatelv-evt',
    '0x1015c8a2': 'drv-query-op2',
    '0x1015c8a6': 'drv-op-evt',
    '0x1015c902': 'drv-reg-sink',
    '0x10289f52': 'drv-reg-sink-body',
    '0x10289de8': 'drv-lv-start',
    '0x102b02ee': 'drv-chan-enable',
    '0x10419cb4': 'evt-post',
    '0x10419d00': 'evt-wait',
    '0x101731ca': 'flg-wait-generic',
    '0x1005cfa4': 'movie-mode-reg',
    '0x101ac5e0': 'lv-session-init',
    '0x101935d0': 'transition-waiter',
    '0x10193712': 'transition-handler',
    '0x10193908': 'transition-complete',
    '0x10193966': 'transition-enqueue',
    '0x101b4038': 'transition-bridge',
    '0x10193600': 'transition-orchestrator',
    '0x101fb53c': 'mode-exec',
    '0x10117444': 'sdes-irq-init',
    '0x101173e1': 'int87-handler',
}
POINTS = list(LABELS)


def run(out_name, extra_env, attempts=3, call_wait=1, extra_fixtures=(), replace_startlv=False):
    out = ROOT / ('reports/%s.json' % out_name)
    if out.exists():
        raise SystemExit('output exists: %s' % out)
    cmd = [sys.executable, str(ROOT / 'emulator/lv_step45_probe.py'),
           '--firmware', str(ROOT / 'output/install-safe/EG1630SD.BIN'),
           '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
           '--device-env', 'Z50_NOR_FLASH=1',
           '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1',
           '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
           '--device-env', 'Z50_CAPTURE_TRACE=1',
           '--device-env', 'Z50_V6_ALL_MODELS=1',
           '--device-env', 'Z50_IMP_COMPLETION_BRIDGE=1',
           '--device-env', 'Z50_FRAME_PERIOD_NS=33333333']
    if out_name.endswith('-trace'):
        cmd += ['--trace-mmio']   # full MMIO log: unmodeled access list in report
    proc_env = None
    for kv in extra_env:
        if kv.startswith('Z50_'):
            cmd += ['--device-env', kv]
        else:                       # probe-private vars (e.g. Z45_WATCHES)
            proc_env = dict(__import__('os').environ)
            k, _, v = kv.partition('=')
            proc_env[k] = v
    cmd += ['--prefix', out_name]
    for p in POINTS:
        cmd += ['--point', p]
    for d in ('0xc23877a4:0x10',      # capture event flag word
              '0xc18c0e1c:0x30',      # state bytes incl 0xc18c0e22 result
              '0xc23879e8:0x10',      # frontend state
              '0xc23874fc:0x90',      # receiver slots
              '0xc181b090:0x300',     # APPCTL/sensorsvc ctx
              '0xc181bc78:0x60',      # sink object (vtable 0x11d292ec holder)
              '0xc1f99c88:0x60',      # completion request (event at +0x1c)
              '0xc1f99c40:0x80',      # request pool neighbourhood
              '0xc181b96c:0x70',      # camera movie sink (AppcStateLv) state
              '0xc181e508:0x40',      # LV driver globals (+0x28 completion sink)
              '0xc2011c40:0x10',      # LV driver channel-enable words (0x102b02ee)
              '0xc2188bd4:0x40',      # mode-transition work area (state/tag)
              '0xc188f320:0x20',      # transition globals (mode, ctx, notify)
              '0xc188f308:0x10'):     # transition-complete notify holder
        cmd += ['--dump', d]
    cmd += ['--seconds', '3', '--call-wait', str(call_wait), '--output', str(out)]
    # The base FIXTURES end with StartLV; mode2* recipes replace it with their
    # own ordered chain (registrar first, completion second, StartLV last).
    base = [f for f in FIXTURES
            if not (replace_startlv and f[0].startswith('0x10535f2c'))]
    for call, payload in list(base) + list(extra_fixtures):
        cmd += ['--call-with', call, '--call-payload', payload]
    # S112: intermittent early-boot guest stall ~50% - retry on failure.
    code = 1
    report = None
    for attempt in range(1, attempts + 1):
        code = subprocess.call(cmd, stdout=subprocess.DEVNULL, env=proc_env)
        try:
            report = json.loads(out.read_text(encoding='utf8'))
        except (OSError, ValueError):
            report = None
        if report is not None and not report.get('emulation_error'):
            break
        if attempt < attempts:
            print('retry %d after emulation_error: %s' % (attempt, str((report or {}).get('emulation_error'))[:120]))
            out.unlink(missing_ok=True)
    print('==', out_name, 'exit', code, 'attempt', attempt)
    if report is None:
        raise SystemExit('no report produced')
    watch_hits = []
    hits_by_pc = {}
    for f in report.get('debugger_fixtures', []):
        for h in f.get('hits', []) + f.get('hits_after', []):
            if h.get('kind') == 'watch':
                watch_hits.append(h)
                continue
            pc = h.get('pc')
            if pc in LABELS:
                hits_by_pc.setdefault(pc, []).append(h)
    for h in report.get('hits', []):
        if h.get('kind') == 'watch':
            watch_hits.append(h)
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
    print('-- watch hits: %d' % len(watch_hits))
    for h in watch_hits[:24]:
        regs = h.get('registers') or {}
        print('  watch %s pc %s lr %s r0 %s r1 %s r2 %s' %
              (h.get('watch'), h.get('pc'), h.get('lr'),
               regs.get('r0'), regs.get('r1'), regs.get('r2')))
    for addr, data in (report.get('dumps') or {}).items():
        print('dump', addr, str(data)[:96])
    exc = report.get('guest_faults', {}).get('exceptions', [])
    print('exceptions:', [(e.get('task'), e.get('pc')) for e in exc])
    print('emulation_error:', str(report.get('emulation_error'))[:200])
    return report


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'model'
    if which == 'model':
        run('lv-step45-model', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132'])
    elif which == 'sdes':
        run('lv-step45-sdes', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132',
                               'Z50_SDES_MODEL=1'])
    elif which == 'flag':
        # A1: who sets op-3's completion? Watch the event-flag word and the
        # shared result byte during the seeded StartLV; 12 s call window so
        # the firmware's own 0x2710-unit wait elapses inside it.
        run('lv-step45-flag', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132',
                               'Z50_SDES_MODEL=1',
                               'Z45_WATCHES=0xc23877a4,0xc18c0e1c'],
            call_wait=12)
    elif which == 'mode2':
        # A1/A2: real movie-mode registration instead of the raw sink seed.
        # 0x1005cfa4(ctx,2) constructs the LV session (0x101ac5e0: queue/
        # mutex init at ctx+0x160) and installs the state handlers incl.
        # the movie sink through the firmware's own table. The base StartLV
        # fixture is replaced so the registrar runs FIRST (the S115-era runs
        # never executed it: base StartLV blocked on 0xc2188860 before the
        # extra fixtures were reached - audit 2026-11-07).
        extra = [('0x1005cfa4:0xc181b090,2@01', '00'),
                 ('dump:0xc181b1c4:0x8', '00'),
                 ('wait:2', '00'),
                 ('0x10535f2c:S,3,S+0x10', '00' * 32),
                 ('wait:3', '00')]
        run('lv-step45-mode2', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132',
                                'Z50_SDES_MODEL=1'],
            extra_fixtures=extra, call_wait=13, replace_startlv=True)
    elif which == 'mode2ack':
        # A2 (S116 static map): the mode-transition flag 0xc2188860 is created
        # by module init 0x10241f3a -> 0x10193872 (address computed as work
        # 0xc2188bd4 - 0x374; waiter task 0x101935d0 loops on mask 7). The
        # completion bit 2 in real hardware is set by the step-result path
        # EXMCU-ack -> bridge 0x101b4038 -> 0x10193908(msg{[0]=tag}, ctx, r2=0).
        # Here the firmware's own setter 0x10193908 delivers completions
        # (r0=r1=stack msg with the tag at [0], state byte != 2) after
        # 0x1005cfa4(ctx,2) registered, BEFORE StartLV. Skips the
        # [0xc188f308+8] notify the bridge would fire: labeled hypothesis;
        # purpose = test whether the completion alone unblocks the movie-mode
        # StartLV.
        extra = [('0x1005cfa4:0xc181b090,2@01', '00'),
                 ('dump:0xc181b1c4:0x8', '00'),
                 ('wait:2', '00'),
                 ('0x10193908:S,S,0@01', '39002e04' + '00' * 28),
                 ('wait:1', '00'),
                 ('0x10193908:S,S,0@01', '10002e04' + '00' * 28),
                 ('wait:1', '00'),
                 ('0x10535f2c:S,3,S+0x10', '00' * 32),
                 ('wait:3', '00')]
        run('lv-step45-mode2ack', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132',
                                   'Z50_SDES_MODEL=1'],
            extra_fixtures=extra, call_wait=13, replace_startlv=True)
    elif which == 'mode2ack2':
        # mode2ack + write watches on the mode-transition work area to verify
        # the injected ack actually executes (points do not fire for
        # gdbstub-injected calls; memory watches do): work+0x74 = current
        # transition tag (0x10193908 stores it), work+0x78 = status byte,
        # and the flag-ID cell itself.
        extra = [('0x1005cfa4:0xc181b090,2@01', '00'),
                 ('dump:0xc181b1c4:0x8', '00'),
                 ('wait:2', '00'),
                 ('0x10193908:S,S,0@01', '39002e04' + '00' * 28),
                 ('wait:1', '00'),
                 ('0x10193908:S,S,0@01', '10002e04' + '00' * 28),
                 ('wait:1', '00'),
                 ('0x10535f2c:S,3,S+0x10', '00' * 32),
                 ('wait:3', '00')]
        run('lv-step45-mode2ack2', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132',
                                    'Z50_SDES_MODEL=1',
                                    'Z45_WATCHES=0xc2188c48,0xc2188c4c,0xc2188860'],
            extra_fixtures=extra, call_wait=12, replace_startlv=True)
    elif which == 'mode2pre':
        # A2 variant: pre-set the mode-transition completion bits (0-2) via
        # the firmware's own set_flg wrapper 0x10172e60 (struct 0xc2188840,
        # pattern 7) BEFORE the registrar, letting the waiter task 0x101935d0
        # process pattern 7 (bit0 dequeue+start, bit2 completion, bit1
        # advance) as if the EXMCU had acknowledged. Pure fixture hypothesis.
        extra = [('0x10172e60:0xc2188840,7@01', '00'),
                 ('wait:1', '00'),
                 ('0x1005cfa4:0xc181b090,2@01', '00'),
                 ('dump:0xc181b1c4:0x8', '00'),
                 ('wait:2', '00'),
                 ('0x10193908:S,S,0@01', '39002e04' + '00' * 28),
                 ('wait:1', '00'),
                 ('0x10535f2c:S,3,S+0x10', '00' * 32),
                 ('wait:3', '00')]
        run('lv-step45-mode2pre', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132',
                                   'Z50_SDES_MODEL=1'],
            extra_fixtures=extra, call_wait=13, replace_startlv=True)
    elif which.startswith('thunk'):
        # A1 semantics: pre-complete op-3 with a code, re-run StartLV.
        code = {'thunk0': '0', 'thunk1b': '0x1b', 'thunk5': '5'}[which]
        extra = [('0x1015ca86:3,%s' % code, '00'),
                 ('wait:1', '00'),
                 ('0x10535f2c:S,3,S+0x10', '00' * 32),
                 ('wait:3', '00')]
        run('lv-step45-%s' % which, ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132',
                                     'Z50_SDES_MODEL=1'],
            extra_fixtures=extra, call_wait=13)
    elif which == 'trace':
        run('lv-step45-model-trace', ['Z50_2016_MODEL=1', 'Z50_2016_IRQ=132'])
    elif which == 'control':
        run('lv-step45-control', [])
