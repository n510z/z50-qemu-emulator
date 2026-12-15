# SPDX-License-Identifier: GPL-3.0-or-later
"""S121-ТЗ: read-only wide IMP dump (+0x000..+0x13ff of IMP0/IMP1) in preview and recording.

Only FEE2 four-word reads inside the existing whitelist 0x20380000-0x20400000 plus
standard PTP StartLiveView/StartMovieRecord/EndMovieRecord and D0A0 movie size.
Every block is written to disk as soon as it is read (progress survives a hang).
Usage: python tools/z50_usb/z50_imp_wide.py --label s120-4k30 [--size 0] [--record] [--length 0x1400]
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient, save_report  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PROPS = (0xd1a6, 0xd1a2, 0xd0a0, 0xd0a4)


def dump(client, folder, report, stage, length, extra=()):
    blocks = ([('imp0', 0x20380000, length), ('imp1', 0x203c0000, length)] if length else []) + list(extra)
    out = dict(stage=stage, utc=datetime.now(timezone.utc).isoformat(), blocks={})
    report['snapshots'].append(out)
    t0 = time.monotonic()
    for name, base, n in blocks:
        path = folder / f'{stage}-{name}.bin'
        data = bytearray()
        with path.open('wb') as f:
            for off in range(0, n, 16):
                w = client.words(base + off)
                f.write(w)
                f.flush()
                data += w
                out['blocks'][name] = dict(address=hex(base), bytes=len(data))
                if off % 0x200 == 0:
                    save_report(folder / 'report.json', report)
        out['blocks'][name].update(sha256=hashlib.sha256(data).hexdigest())
    out['seconds'] = round(time.monotonic() - t0, 2)
    save_report(folder / 'report.json', report)
    return out


def mmio_scan(client, folder, report, stage):
    """Firmware-written MMIO groups (z50_mmio_scan.groups: 0x2016/0x2017/0x202c excluded)."""
    from z50_mmio_scan import groups
    from z50_debug import MMIO_SCAN_RANGES
    client.extra_ranges = MMIO_SCAN_RANGES
    words = {}
    out = dict(stage=stage + '-mmio', utc=datetime.now(timezone.utc).isoformat(), words=words)
    report['snapshots'].append(out)
    t0 = time.monotonic()
    for blk, addrs in sorted(groups().items()):
        for g in addrs:
            data = client.words(g)
            for i in range(4):
                words[hex(g + 4 * i)] = hex(int.from_bytes(data[4 * i:4 * i + 4], 'little'))
        save_report(folder / 'report.json', report)
    out['seconds'] = round(time.monotonic() - t0, 2)
    save_report(folder / 'report.json', report)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--label', required=True)
    p.add_argument('--size', type=int, choices=range(13))
    p.add_argument('--record', action='store_true')
    p.add_argument('--at', type=float, default=3.0)
    p.add_argument('--length', type=lambda s: int(s, 0), default=0x1400)
    p.add_argument('--no-preview', action='store_true')
    p.add_argument('--mmio', action='store_true', help='also scan firmware-written MMIO groups while recording')
    a = p.parse_args()
    folder = (ROOT / 'reports/usb-captures' / f'{datetime.now():%Y%m%d-%H%M%S}-{a.label}').resolve()
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(schema=1, kind='imp_wide_capture', label=a.label, read_only_memory=True,
                  length=hex(a.length), snapshots=[], steps=[], outcome='in_progress')

    def step(name, value):
        report['steps'].append(dict(utc=datetime.now(timezone.utc).isoformat(), step=name, value=value))
        save_report(folder / 'report.json', report)
        print(name, value, flush=True)

    try:
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            info = camera.device_info()
            report['camera'] = dict(model=info['model'], version=info['version'])
            client = DebugClient(camera)
            client.ram_via_words = True
            step('identify', client.probe())
            if a.size is not None:
                step('set_D0A0', [a.size, hex(camera.write(0x1016, (0xd0a0,), bytes([a.size]))[0])])
                time.sleep(2.5)
            step('props_before', {hex(c): client.property(c) for c in PROPS})
            if not a.no_preview:
                step('preview_dump', dump(client, folder, report, 'preview', a.length)['seconds'])
            if a.record:
                # D1F0=1 ApplicationMode (volatile, reset by power cycle) allows 920A.
                step('set_D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
                step('StartLiveView', hex(camera.send(0x9201)[0]))
                time.sleep(0.5)
                step('D0A4', client.property(0xd0a4))
                time.sleep(0.5)
                code, params = camera.send(0x920a)
                t0 = time.monotonic()
                step('StartMovieRecord', [hex(code), list(params)])
                if code == 0x2001:
                    try:
                        time.sleep(max(0, a.at - (time.monotonic() - t0)))
                        step('rec_dump', dump(client, folder, report, 'rec', a.length)['seconds'])
                        if a.mmio:
                            step('rec_mmio', mmio_scan(client, folder, report, 'rec')['seconds'])
                    finally:
                        code, params = camera.send(0x920b)
                        step('EndMovieRecord', [hex(code), list(params), round(time.monotonic() - t0, 2)])
                    time.sleep(3)
            step('props_after', {hex(c): client.property(c) for c in PROPS})
            report['outcome'] = 'done'
    except Exception as exc:
        report.update(outcome='error', error=repr(exc))
    finally:
        save_report(folder / 'report.json', report)
    print(json.dumps(dict(outcome=report['outcome'], error=report.get('error'), folder=str(folder))))
    return int(report['outcome'] != 'done')


if __name__ == '__main__':
    raise SystemExit(main())
