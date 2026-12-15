# SPDX-License-Identifier: GPL-2.0-or-later
"""Who reads given addresses: gdbstub read watchpoints (Z3) after boot.

Property calls (--set ID:VALUE) are debugger fixtures between watch windows,
recorded in the report. A hit is evidence of a read, not of what the reader does.
"""
from pathlib import Path
import argparse
import json
import socket
import time
from session_z50 import Session
import record_probe

SETTER = 0x1041e100    # property set(id, value) -> 0x101ec96e


def watch(session, addresses, seconds, limit=200):
    r = session.remote
    hits = []
    for a, n in addresses:
        assert r.command(f'Z3,{a:x},{n:x}') == 'OK', hex(a)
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
            hits.append({'address': hex(address), 'pc': regs['r15'], 'lr': regs['r14'], 'thread': thread,
                         'r0': regs['r0'], 'r1': regs['r1'], 'r2': regs['r2']})
            # step the reader past the access with this watchpoint removed
            a, n = next((w for w in addresses if w[0] <= address < w[0] + w[1]), addresses[0])
            assert r.command(f'z3,{a:x},{n:x}') == 'OK'
            assert r.command('Hc' + thread) == 'OK'
            r.send('s'); r.sock.settimeout(5); r.receive()
            assert r.command('Hc-1') == 'OK'
            assert r.command(f'Z3,{a:x},{n:x}') == 'OK'
    finally:
        for a, n in addresses:
            r.command(f'z3,{a:x},{n:x}')
    session.packet = 'T02'
    return hits


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path)
    p.add_argument('--sd-image', type=Path)
    p.add_argument('--watch', action='append', default=[], required=True, help='ADDR[:LEN] (LEN default 4)',
                   type=lambda v: tuple(int(x, 0) for x in (v.split(':') + ['4'])[:2]))
    p.add_argument('--set', action='append', default=[], help='ID:VALUE property set via 0x1041e100 before a window')
    p.add_argument('--seconds', type=float, default=8, help='host seconds per watch window')
    p.add_argument('--from-start', action='store_true', help='arm the watchpoints from reset (window = 6 x --seconds)')
    p.add_argument('--device-env', action='append', default=[])
    p.add_argument('--prefix', default='watch-probe')
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    env = dict(v.split('=', 1) for v in args.device_env)
    s = Session(args.prefix, firmware=args.firmware, sd_image=args.sd_image, device_env=env)
    report = {'firmware_sha256': s.audit[0]['firmware_sha256'], 'watch': [f'{a:#x}:{n:#x}' for a, n in args.watch],
              'device_env': env, 'windows': []}
    try:
        if args.from_start:
            report['windows'].append({'phase': 'reset..', 'hits': watch(s, args.watch, args.seconds * 6)})
        s.run_to(0x100531bc)
        report['windows'].append({'phase': 'boot', 'hits': watch(s, args.watch, args.seconds)})
        for text in args.set:
            prop, value = (int(v, 0) for v in text.split(':'))
            result, _ = record_probe.call_on(s, '02', SETTER, [prop, value], seconds=20)
            report['windows'].append({'phase': f'set {prop:#x}={value}', 'fixture': 'debugger property set',
                                      'result': hex(result), 'hits': watch(s, args.watch, args.seconds)})
    except Exception as exc:
        report['emulation_error'] = repr(exc)
    finally:
        s.close()
    output = args.output or s.out / 'watch.json'
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    for w in report['windows']:
        readers = sorted({(h['address'], h['pc'], h['lr']) for h in w['hits']})
        print(w['phase'], len(w['hits']), readers[:30])
    if 'emulation_error' in report:
        print('error', report['emulation_error'])
    return int('emulation_error' in report)


if __name__ == '__main__':
    raise SystemExit(main())
