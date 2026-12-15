# SPDX-License-Identifier: GPL-3.0-or-later
"""S121-ТЗ: fast read-only sampling of IMP job-geometry registers during recording.

Reads (FEE2, 16 B) IMP0/IMP1 +0x400/+0x40c window, +0x47c..+0x488, +0x4c8, +0x40 size,
in a tight loop to reveal every distinct IMP job configuration per frame (a single snapshot
only shows whichever job happens to be programmed). No writes besides D0A0/D1F0 and
StartLiveView/StartMovieRecord/EndMovieRecord.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient, save_report  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GROUPS = (0x400, 0x470, 0x480, 0x4c0, 0x40)


def sample(client, base):
    out = {}
    for g in GROUPS:
        d = client.words(base + g)
        for i in range(4):
            out[g + 4 * i] = int.from_bytes(d[4 * i:4 * i + 4], 'little')
    return out


def key(s):
    # job geometry: window, out width/stride, size; not addresses
    return tuple(hex(s[o]) for o in (0x400, 0x40c, 0x470, 0x47c, 0x480, 0x484, 0x4c8, 0x48, 0x40))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--label', required=True)
    p.add_argument('--size', type=int, choices=range(13))
    p.add_argument('--seconds', type=float, default=8)
    p.add_argument('--no-record', action='store_true')
    a = p.parse_args()
    folder = (ROOT / 'reports/usb-captures' / f'{datetime.now():%Y%m%d-%H%M%S}-{a.label}').resolve()
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(schema=1, kind='imp_job_sampling', label=a.label, read_only_memory=True, steps=[],
                  samples=[], outcome='in_progress')

    def step(name, value):
        report['steps'].append(dict(utc=datetime.now(timezone.utc).isoformat(), step=name, value=value))
        save_report(folder / 'report.json', report)
        print(name, value, flush=True)

    try:
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            client = DebugClient(camera)
            client.ram_via_words = True
            step('identify', client.probe())
            if a.size is not None:
                step('set_D0A0', [a.size, hex(camera.write(0x1016, (0xd0a0,), bytes([a.size]))[0])])
                time.sleep(2.5)
            step('D0A0', client.property(0xd0a0))
            started = False
            if not a.no_record:
                step('set_D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
                step('StartLiveView', hex(camera.send(0x9201)[0]))
                time.sleep(0.5)
                code, params = camera.send(0x920a)
                step('StartMovieRecord', [hex(code), list(params)])
                started = code == 0x2001
            t0 = time.monotonic()
            try:
                time.sleep(1.0)
                while time.monotonic() - t0 < a.seconds:
                    t = round(time.monotonic() - t0, 3)
                    for unit, base in (('imp0', 0x20380000), ('imp1', 0x203c0000)):
                        s = sample(client, base)
                        report['samples'].append(dict(t=t, unit=unit, words={hex(k): hex(v) for k, v in s.items()}))
                save_report(folder / 'report.json', report)
            finally:
                if started:
                    code, params = camera.send(0x920b)
                    step('EndMovieRecord', [hex(code), list(params), round(time.monotonic() - t0, 2)])
                    time.sleep(3)
            stats = {}
            for unit in ('imp0', 'imp1'):
                c = Counter(key({int(k, 16): int(v, 16) for k, v in s['words'].items()})
                            for s in report['samples'] if s['unit'] == unit)
                stats[unit] = [dict(count=n, key=list(k)) for k, n in c.most_common()]
            report['distinct_jobs'] = stats
            report['key_fields'] = ['0x400', '0x40c', '0x470', '0x47c', '0x480', '0x484', '0x4c8', '0x48', '0x40']
            report['outcome'] = 'done'
    except Exception as exc:
        report.update(outcome='error', error=repr(exc))
    finally:
        save_report(folder / 'report.json', report)
    print(json.dumps(dict(outcome=report['outcome'], error=report.get('error'), folder=str(folder))))
    return int(report['outcome'] != 'done')


if __name__ == '__main__':
    raise SystemExit(main())
