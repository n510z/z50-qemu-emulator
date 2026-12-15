# SPDX-License-Identifier: GPL-2.0-or-later
"""S166: does the stock EG boot run the PixelMapping generator, and who writes 0x2006B3E0?

PC breakpoints (Z1) from reset on the generator chain (docs/29 par. 10) plus a write watchpoint (Z2) on
0x2006B3E0. Each hit records pc/lr/r0..r3; the breakpoint is stepped over and re-armed (max --per hits).
Read-only on the guest; a hit is evidence the code ran in QEMU, not a proof for the camera.
"""
from pathlib import Path
import argparse
import json
import socket
import time
from session_z50 import Session

TARGETS = {0x1025BEC0: 'generator', 0x101487D8: 'init_B(0x32/0x0C/0x23)', 0x10148618: 'init_A(0x38/0x37/0x0B)',
           0x1020474C: 'reinit_locked', 0x101469CA: 'item_store(0x0C?)', 0x101DB4E4: 'item_set_buffer',
           0x10348F5C: 'ptp_F038', 0x1025B6FC: 'group_rect', 0x101DB166: 'item_get'}
WATCH = 0x2006B3E0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seconds', type=float, default=600, help='host seconds from reset')
    p.add_argument('--per', type=int, default=6)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    s = Session('pdaf-gen-probe')
    r = s.remote
    hits, count, rep = [], {}, {'targets': {hex(k): v for k, v in TARGETS.items()}}
    armed = set(TARGETS)
    for t in armed:
        assert r.command(f'Z1,{t:x},2') == 'OK', hex(t)
    assert r.command(f'Z2,{WATCH:x},4') == 'OK'
    deadline = time.monotonic() + a.seconds
    try:
        while time.monotonic() < deadline:
            r.send('c')
            r.sock.settimeout(max(.01, deadline - time.monotonic()))
            try:
                pkt = r.receive()
            except socket.timeout:
                r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
                break
            if 'thread:' not in pkt:
                continue
            th = pkt.split('thread:')[1].split(';')[0]
            assert r.command('Hg' + th) == 'OK'
            regs = r.registers()
            pc = int(regs['r15'], 16)
            if 'watch:' in pkt:
                key, kind = WATCH, 'write_B3E0'
            else:
                key, kind = pc, TARGETS.get(pc, 'stop')
            hits.append(dict(kind=kind, t=round(a.seconds - (deadline - time.monotonic()), 1), pc=regs['r15'],
                             lr=regs['r14'], thread=th, **{k: regs[k] for k in ('r0', 'r1', 'r2', 'r3')}))
            print(hits[-1], flush=True)
            count[key] = count.get(key, 0) + 1
            zt = f'z2,{WATCH:x},4' if key == WATCH else f'z1,{key:x},2'
            if key in TARGETS or key == WATCH:
                assert r.command(zt) == 'OK'
                assert r.command('Hc' + th) == 'OK'
                r.send('s'); r.sock.settimeout(5); r.receive()
                assert r.command('Hc-1') == 'OK'
                if count[key] < a.per:
                    assert r.command('Z' + zt[1:]) == 'OK'
        for name, addr, n in (('group_table', 0xC18E8898, 0x40), ('item_desc_0c', 0xC1889338 + 0xC * 28, 28),
                              ('media_bank_0c', 0xC1888EE0 + 0xC + 0xC * 44, 44)):
            try:
                rep[name] = r.memory(addr, n).hex()
            except Exception as e:  # noqa: BLE001
                rep[name] = repr(e)
    except Exception as e:  # noqa: BLE001
        rep['emulation_error'] = repr(e)
    finally:
        s.close()
    rep['hits'] = hits
    a.output.write_text(json.dumps(rep, indent=1), encoding='utf-8')
    print({k: rep[k] for k in rep if k not in ('hits', 'targets')})


if __name__ == '__main__':
    main()
