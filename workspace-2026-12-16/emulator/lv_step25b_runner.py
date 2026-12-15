# SPDX-License-Identifier: GPL-2.0-or-later
"""Step 25b: pool-table writes from RESET (watch armed before any execution)."""
from pathlib import Path
import argparse
import json
import socket
import time
from session_z50 import Session


def watch(session, addresses, seconds, limit=300):
    r = session.remote
    hits = []
    for a, n in addresses:
        assert r.command(f'Z2,{a:x},{n:x}') == 'OK', hex(a)
    deadline = time.monotonic() + seconds
    try:
        while time.monotonic() < deadline and len(hits) < limit:
            r.send('c')
            r.sock.settimeout(max(.01, deadline - time.monotonic()))
            try:
                packet = r.receive()
            except socket.timeout:
                r.sock.sendall(b'\x03')
                r.sock.settimeout(5)
                r.receive()
                break
            if 'watch:' not in packet or 'thread:' not in packet:
                continue
            address = int(packet.split('watch:')[1].split(';')[0], 16)
            thread = packet.split('thread:')[1].split(';')[0]
            assert r.command('Hg' + thread) == 'OK'
            regs = r.registers()
            hits.append({'address': hex(address), 'pc': regs['r15'], 'lr': regs['r14'],
                         'thread': thread, 'r0': regs['r0'], 'r1': regs['r1'],
                         'value': r.memory(address & ~3, 8).hex()})
            a, n = next((w for w in addresses if w[0] <= address < w[0] + w[1]), addresses[0])
            assert r.command(f'z2,{a:x},{n:x}') == 'OK'
            assert r.command('Hc' + thread) == 'OK'
            r.send('s'); r.sock.settimeout(5); r.receive()
            assert r.command('Hc-1') == 'OK'
            assert r.command(f'Z2,{a:x},{n:x}') == 'OK'
    finally:
        for a, n in addresses:
            r.command(f'z2,{a:x},{n:x}')
    session.packet = 'T02'
    return hits


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path)
    p.add_argument('--watch', action='append', default=[], required=True,
                   type=lambda v: tuple(int(x, 0) for x in (v.split(':') + ['4'])[:2]))
    p.add_argument('--seconds', type=float, default=30)
    p.add_argument('--prefix', default='watch-reset')
    p.add_argument('--output', type=Path)
    p.add_argument('--device-env', action='append', default=[])
    args = p.parse_args()
    env = dict(v.split('=', 1) for v in args.device_env)
    s = Session(args.prefix, firmware=args.firmware, device_env=env)
    report = {'watch': [f'{a:#x}:{n:#x}' for a, n in args.watch], 'windows': []}
    try:
        # arm from reset: Session leaves the CPU at reset before run_to
        report['windows'].append({'phase': 'reset..checkpoint+run', 'hits': watch(s, args.watch, args.seconds)})
    except Exception as exc:
        report['emulation_error'] = repr(exc)
    finally:
        s.close()
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    w = report['windows'][0]
    seen = {}
    for h in w['hits']:
        key = (h['pc'], h['lr'])
        seen.setdefault(key, 0)
        seen[key] += 1
    print('hits:', len(w['hits']))
    for (pc, lr), n in sorted(seen.items(), key=lambda kv: -kv[1])[:25]:
        print(f'   pc {pc} lr {lr} x{n}')
    if 'emulation_error' in report:
        print('error', report['emulation_error'])
    return int('emulation_error' in report)


if __name__ == '__main__':
    raise SystemExit(main())
