# SPDX-License-Identifier: GPL-2.0-or-later
"""Capture-path MMIO trace with PC/LR and busy-wait detection (parametrized step 37).

Runs the step-37 scripted live-view stage sequence (lv_step26_probe.py with the
same fixtures) on any EG and summarizes the QEMU device log:
  Z50_CAPTURE_TRACE W <addr> value pc lr   every capture-block register write
  Z50_CAPTURE_POLL addr pc lr              a read repeated >= 1000x from one PC
Writes are grouped by register block and by (pc, lr) call site. A POLL line is
a busy-wait the model does not satisfy: the next device behaviour to model.
Fixtures are debugger inputs, not sensor/ISP emulation.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys
import hashlib
from run_evidence import identity
from mmio_evidence import summarize_observations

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
for slot in (10, 0x1f, 0x23, 4, 5, 6, 7, 8, 9):
    FIXTURES += [('wait:3', '00'), (f'ramwrite:{0xc23874fc + slot*4:#x}:{RECV}', '00')]
FIXTURES.append(('wait:10', '00'))

W = re.compile(r'Z50_CAPTURE_TRACE W 0x([0-9a-f]+) value=0x([0-9a-f]+) pc=0x([0-9a-f]+)(?: lr=0x([0-9a-f]+))?')
P = re.compile(r'Z50_CAPTURE_POLL addr=0x([0-9a-f]+) pc=0x([0-9a-f]+) lr=0x([0-9a-f]+)')


def summarize(log):
    writes, polls = [], []
    for line in log.splitlines():
        m = W.match(line)
        if m:
            writes.append(dict(addr=int(m[1], 16), value=int(m[2], 16), pc=int(m[3], 16), lr=int(m[4] or '0', 16)))
        m = P.match(line)
        if m:
            polls.append(dict(addr=hex(int(m[1], 16)), pc=hex(int(m[2], 16)), lr=hex(int(m[3], 16))))
    blocks = Counter(f'{w["addr"] & ~0xfffff:#010x}' for w in writes)
    sites = Counter((hex(w['pc']), hex(w['lr'])) for w in writes)
    final = {}
    for w in writes:
        final[w['addr']] = w['value']
    return dict(write_count=len(writes), blocks=dict(sorted(blocks.items())),
                top_sites=[dict(pc=pc, lr=lr, writes=n) for (pc, lr), n in sites.most_common(25)],
                polls=polls, final_values={hex(k): hex(v) for k, v in sorted(final.items())})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--prefix', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--observe', action='store_true', help='Passive post-dispatch reads/writes; does not enable device models')
    p.add_argument('--device-env', action='append', default=[], metavar='Z50_KEY=VALUE')
    p.add_argument('--point', action='append', default=[], help='Additional native breakpoint for investigation')
    p.add_argument('--task-stacks', action='store_true')
    a = p.parse_args()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    provenance = identity(a.firmware)
    raw = a.output.with_name(a.output.stem + '-probe.json')
    raw.unlink(missing_ok=True)  # never reuse a stale successful child report
    cmd = [sys.executable, str(ROOT/'emulator/lv_step26_probe.py'), '--firmware', str(a.firmware),
           '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
           '--device-env', 'Z50_NOR_FLASH=1',
           '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
           '--device-env', 'Z50_EXMCU_SYSTEM_R8=echo', '--device-env', 'Z50_EXMCU_SERIAL_IDLE_TEST=1',
           '--device-env', 'Z50_CAPTURE_TRACE=1', '--prefix', a.prefix,
           '--seconds', '3', '--call-wait', '1', '--output', str(raw)]
    if a.observe:
        cmd += ['--device-env', 'Z50_CAPTURE_OBSERVE=1']
    for option in a.device_env:
        cmd += ['--device-env', option]
    for point in a.point:
        cmd += ['--point', point]
    if a.task_stacks:
        cmd.append('--task-stacks')
    for call, payload in FIXTURES:
        cmd += ['--call-with', call, '--call-payload', payload]
    provenance['probe_command'] = cmd
    code = subprocess.call(cmd, stdout=subprocess.DEVNULL)
    probe = json.loads(raw.read_text(encoding='utf-8')) if raw.exists() else {}
    folder = Path(probe.get('directory') or ROOT/'emulator/.local'/a.prefix)
    log = (folder/'devices.log').read_text(encoding='utf-8', errors='replace') if (folder/'devices.log').exists() else ''
    report = dict(firmware=str(a.firmware), provenance=probe.get('provenance', provenance), command=cmd,
                  probe_exit=code, probe_report=str(raw), devices_log=str(folder/'devices.log'),
                  emulation_error=str(probe.get('emulation_error'))[:300] if probe.get('emulation_error') else None,
                  guest_exceptions=probe.get('guest_faults', {}).get('exceptions', []),
                  fixtures='step-37 debugger stage sequence; no sensor/ISP model', **summarize(log))
    writes = [tuple(int(v or '0', 16) for v in m.groups()) for m in W.finditer(log)]
    report['ordered_writes_sha256'] = hashlib.sha256(json.dumps(writes).encode()).hexdigest()
    if (folder/'devices.log').exists():
        report['observations'] = summarize_observations(folder/'devices.log')
    report['passed'] = bool(probe) and code == 0 and not report['guest_exceptions'] and not report['emulation_error'] and bool(writes)
    report['outcome'] = 'completed' if report['passed'] else 'emulation_error'
    report['live_view_validated'] = False
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('probe_exit', 'write_count', 'blocks', 'polls', 'emulation_error')}, indent=1))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
