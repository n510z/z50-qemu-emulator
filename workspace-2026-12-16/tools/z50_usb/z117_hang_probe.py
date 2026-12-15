# SPDX-License-Identifier: GPL-3.0-or-later
"""S117 hang probe: remote 4K record + read-only state DURING the freeze.

The user reports the S117 record button freezes the camera exactly like
S115/S116 (static frame, endless card writes). PTP stays alive during that
hang (S115/S116/S75 precedent), so this script starts a REMOTE record
(D1F0=1, 9201, 920A), waits for the freeze, then reads - before any stop:
  * the P4 ring 0xd0800000 twice (call rates / which hooks fire),
  * PRM1 0xd038c000 + OVR 0xd0396000 (still inside kernel pool 0x1f: does
    the record allocation stomp the s84-lineage override block?),
  * the kernel pool table (pool 0x1f in-use state during record),
  * resizer/IMP/IMP-service/encoder registers (words),
then 920B and a last snapshot if PTP survives.
Read-only except the record control commands; battery pull expected after.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera
from z50_debug import DebugClient, save_report

ROOT = Path(__file__).resolve().parents[2]

RING = 0xd0800000
RAM_BLOCKS = [('ring', RING, 0x4000), ('prm1', 0xd038c000, 0x410),
              ('ovr', 0xd0396000, 0x40), ('pools', 0xc1f1dbe4, 0x1450)]
WORD_BLOCKS = [('line', 0x20069530, 0x20), ('stage', 0x20069200, 0x20),
               ('isp_status', 0x20068200, 0x20),
               ('geom', 0x20069e60, 0x40), ('out_channel', 0x20069a00, 0x80),
               ('chan2', 0x20069300, 0x80),
               ('imp0', 0x20380000, 0x500), ('imp1', 0x203c0000, 0x500),
               ('imp_svc', 0xc180afc0, 0x60),
               ('enc_geom', 0x24070c80, 0x40), ('enc_base', 0x24070e00, 0x40)]


def read_ram(client, addr, n, folder, name):
    """FEE0 bulk first; fall back to FEE2 words if the data phase dies."""
    try:
        data = b''
        for off in range(0, n, 0x8000):
            data += client.ram(addr + off, min(0x8000, n - off))
        (folder / f'{name}.bin').write_bytes(data)
        return dict(address=hex(addr), length=n, access='FEE0',
                    sha256=hashlib.sha256(data).hexdigest())
    except Exception as exc:
        client.ram_via_words = True
        data = b''.join(client.words(a) for a in range(addr, addr + n, 16))
        (folder / f'{name}.bin').write_bytes(data)
        return dict(address=hex(addr), length=n, access='FEE2-fallback',
                    error=repr(exc), sha256=hashlib.sha256(data).hexdigest())


def read_words(client, addr, n, folder, name):
    data = b''.join(client.words(a) for a in range(addr, addr + n, 16))
    (folder / f'{name}.bin').write_bytes(data)
    return dict(address=hex(addr), length=n, access='FEE2',
                words={hex(addr + i): hex(int.from_bytes(data[i:i + 4], 'little'))
                       for i in range(0, min(n, 0x100), 4)})


def sweep(client, folder, stage, report):
    out = dict(stage=stage, utc=datetime.now(timezone.utc).isoformat(), blocks={})
    t0 = time.monotonic()
    for name, addr, n in RAM_BLOCKS:
        out['blocks'][name] = read_ram(client, addr, n, folder, f'{stage}-{name}')
    for name, addr, n in WORD_BLOCKS:
        try:
            out['blocks'][name] = read_words(client, addr, n, folder, f'{stage}-{name}')
        except Exception as exc:
            out['blocks'][name] = dict(address=hex(addr), error=repr(exc))
    out['seconds'] = round(time.monotonic() - t0, 3)
    report['sweeps'].append(out)
    save_report(folder / 'report.json', report)
    print(stage, out['seconds'], 's', flush=True)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--label', default='s117-4k30-hang')
    p.add_argument('--first', type=float, default=3.0, help='seconds to first sweep')
    p.add_argument('--second', type=float, default=10.0, help='seconds to second sweep')
    a = p.parse_args()
    folder = ROOT / 'reports/usb-captures' / f'{datetime.now():%Y%m%d-%H%M%S}-{a.label}'
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(schema=1, kind='s117_hang_probe', label=a.label, read_only_memory=True,
                  sweeps=[], steps=[], outcome='in_progress')

    def step(name, value):
        report['steps'].append(dict(utc=datetime.now(timezone.utc).isoformat(),
                                    step=name, value=value))
        save_report(folder / 'report.json', report)
        print(name, value, flush=True)

    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client = DebugClient(camera)
        step('identify', client.probe())
        step('D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
        step('D0A4_before', hex(client.property(0xd0a4)))
        step('StartLiveView', hex(camera.send(0x9201)[0]))
        time.sleep(0.5)
        code, params = camera.send(0x920a)
        t0 = time.monotonic()
        step('StartMovieRecord', [hex(code), list(params)])
        if code != 0x2001:
            report['outcome'] = 'record_refused'
        else:
            try:
                time.sleep(max(0, a.first - (time.monotonic() - t0)))
                sweep(client, folder, 'hang1', report)
                time.sleep(max(0, a.second - (time.monotonic() - t0)))
                sweep(client, folder, 'hang2', report)
            finally:
                try:
                    code, params = camera.send(0x920b)
                    step('EndMovieRecord', [hex(code), list(params),
                                            round(time.monotonic() - t0, 2)])
                    time.sleep(2)
                    sweep(client, folder, 'after-stop', report)
                except Exception as exc:
                    step('EndMovieRecord', repr(exc))
                    report['ptp_died_after_stop'] = True
        try:
            step('props_after', {hex(c): client.property(c)
                                 for c in (0xd1a6, 0xd0a4, 0xd0a0)})
        except Exception as exc:
            step('props_after', repr(exc))
        report['outcome'] = report.get('outcome', 'done')
    save_report(folder / 'report.json', report)
    print(json.dumps(dict(outcome=report['outcome'], folder=str(folder))))


if __name__ == '__main__':
    raise SystemExit(main())
