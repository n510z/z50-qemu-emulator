# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only watcher of the NKA loader start over USB (S70R debugger).

Polls GetStorageIDs, property D0A4 and the loader state words 0xd0395ee0 (FEE2) and writes one JSON line per
sample to the output file, plus a line to stdout whenever something changes. Stops after --seconds or when the
file <output>.stop exists. Usage: python z50_nka_watch.py --out log.jsonl [--seconds 240] [--period 0.3]
"""
import argparse
import json
from pathlib import Path
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient  # noqa: E402

STATE = 0xd0395ee0


def signed(v):
    return v - (1 << 32) if v & 0x80000000 else v


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--seconds', type=float, default=240)
    p.add_argument('--period', type=float, default=0.3)
    a = p.parse_args()
    stop = a.out.with_suffix(a.out.suffix + '.stop')
    t0 = time.monotonic()
    last = None
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera, a.out.open('a', encoding='utf-8') as log:
        client = DebugClient(camera)
        client.ram_via_words = True
        ident = client.probe()
        log.write(json.dumps(dict(event='start', utc=time.strftime('%H:%M:%S'), debugger=ident)) + '\n')
        print('watching', ident, flush=True)
        while time.monotonic() - t0 < a.seconds and not stop.exists():
            sample = dict(t=round(time.monotonic() - t0, 2), clock=time.strftime('%H:%M:%S'))
            try:
                data, resp = camera.read(0x1004, ())
                n = struct.unpack_from('<I', data, 0)[0] if resp[0] == 0x2001 else 0
                sample['storages'] = [hex(s) for s in struct.unpack_from('<%dI' % n, data, 4)]
                sample['d0a4'] = hex(client.property(0xd0a4))
                sample['d1a6'] = client.property(0xd1a6)
                w = struct.unpack('<4I', client.words(STATE))
                sample.update(run=struct.pack('<I', w[0]).decode('ascii', 'replace').strip('\0') or '-',
                              stop_req=w[1], result=signed(w[2]), logptr=hex(w[3]))
            except Exception as exc:
                sample['error'] = repr(exc)
            key = {k: v for k, v in sample.items() if k not in ('t', 'clock')}
            log.write(json.dumps(sample) + '\n')
            log.flush()
            if key != last:
                print(json.dumps(sample, ensure_ascii=False), flush=True)
                last = key
            time.sleep(a.period)
        log.write(json.dumps(dict(event='end', t=round(time.monotonic() - t0, 2))) + '\n')
    print('done', flush=True)


if __name__ == '__main__':
    main()
