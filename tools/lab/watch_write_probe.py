# SPDX-License-Identifier: GPL-2.0-or-later
"""Who WRITES given addresses: gdbstub write watchpoints (Z2) after boot.

Same discipline as watch_probe.py: a hit is evidence of a write, not of intent.
"""
from pathlib import Path
import argparse
import json
import socket
import time
from session_z50 import Session

SETTER = 0x1041e100


def watch(session, addresses, seconds, limit=200):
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
            value = session.remote.memory(address & ~3, 8)
            hits.append({'address': hex(address), 'pc': regs['r15'], 'lr': regs['r14'],
                         'thread': thread, 'r0': regs['r0'], 'r1': regs['r1'], 'r2': regs['r2'],
                         'value_nearby': value.hex()})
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
    p.add_argument('--sd-image', type=Path)
    p.add_argument('--watch', action='append', default=[], required=True,
                   help='ADDR[:LEN] (LEN default 4)',
                   type=lambda v: tuple(int(x, 0) for x in (v.split(':') + ['4'])[:2]))
    p.add_argument('--seconds', type=float, default=8, help='host seconds per watch window')
    p.add_argument('--device-env', action='append', default=[])
    p.add_argument('--prefix', default='watch-write')
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    env = dict(v.split('=', 1) for v in args.device_env)
    s = Session(args.prefix, firmware=args.firmware, sd_image=args.sd_image, device_env=env)
    report = {'firmware_sha256': s.audit[0]['firmware_sha256'],
              'watch': [f'{a:#x}:{n:#x}' for a, n in args.watch],
              'device_env': env, 'windows': []}
    try:
        s.run_to(0x100531bc)
        report['windows'].append({'phase': 'boot..checkpoint', 'hits': watch(s, args.watch, 4)})
        report['windows'].append({'phase': 'after checkpoint', 'hits': watch(s, args.watch, args.seconds)})
    except Exception as exc:
        report['emulation_error'] = repr(exc)
    finally:
        s.close()
    output = args.output or s.out / 'watch-write.json'
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    for w in report['windows']:
        writers = sorted({(h['address'], h['pc'], h['lr']) for h in w['hits']})
        print(w['phase'], len(w['hits']), writers[:30])
    if 'emulation_error' in report:
        print('error', report['emulation_error'])
    return int('emulation_error' in report)


if __name__ == '__main__':
    raise SystemExit(main())
