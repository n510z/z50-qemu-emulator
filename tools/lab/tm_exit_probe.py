# SPDX-License-Identifier: GPL-3.0-or-later
"""QEMU: where does the T-Monitor service call (svc #4) go, and what does tm_exit(mode) execute?

Calls the stock wrapper from a live task and single-steps from the svc instruction, recording every pc.
Trace only: QEMU has no model of the reset/power hardware, so the end of the trace is where the model stops,
not what the camera does.

  tm_exit_probe.py --firmware EG.BIN --output report.json [--function 0x100521bc --arg -1 --steps 400]
"""
import argparse
import json
from pathlib import Path

from session_z50 import Session
import record_probe

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--function', type=lambda v: int(v, 0), default=0x100521a8)   # tm_putstring
    p.add_argument('--arg', type=lambda v: int(v, 0) & 0xffffffff, default=0x10038a9c)
    p.add_argument('--steps', type=int, default=120)
    a = p.parse_args()
    svc = a.function + 8                                   # stmdb; mov ip; svc
    trace = []

    def capture(r, regs):
        thread = None
        for _ in range(a.steps):
            packet = None
            r.send('s'); r.sock.settimeout(10)
            packet = r.receive()
            if 'thread:' in packet:
                thread = packet.split('thread:')[1].split(';')[0]
                r.command('Hg' + thread)
            now = r.registers()
            trace.append(dict(pc=now['r15'], r0=now['r0'], r1=now['r1'], r2=now['r2'], r3=now['r3'], ip=now['r12'],
                              lr=now['r14'], sp=now['r13'], cpsr=now.get('cpsr'), thread=thread))
        return dict(stage='svc')

    report = dict(firmware=str(a.firmware), function=hex(a.function), arg=hex(a.arg), trace=trace)
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img')
    try:
        s.run_to(0x100531bc)
        s.run_for(1)
        r0, _ = record_probe.call_on(s, '02', a.function, [a.arg], seconds=20, observe=(svc,), capture=capture)
        report['returned'] = hex(r0)
    except Exception as e:
        report['error'] = repr(e)
    finally:
        s.close()
    a.output.write_text(json.dumps(report, indent=1), encoding='utf8')
    print(json.dumps(dict(steps=len(trace), returned=report.get('returned'), error=report.get('error'))))


if __name__ == '__main__':
    main()
