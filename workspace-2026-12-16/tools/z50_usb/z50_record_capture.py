# SPDX-License-Identifier: GPL-3.0-or-later
"""Record over USB and take read-only S70R snapshots before, during and after recording.

One WPD session: identify (FEE1), quick snapshot in preview, optional ApplicationMode D1F0=1
(volatile, reset by power cycle), StartLiveView, StartMovieRecord 920A, quick snapshots at the
given seconds plus one LV JPEG each, EndMovieRecord 920B (always, in finally), snapshot after.
Memory reads only through z50_debug.DebugClient (D1A6==1 checked before every read).
Usage: python tools/z50_usb/z50_record_capture.py --label 4k24 --at 1 3 5 8 --app-mode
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
from z50_debug import DebugClient, QUICK, FULL, save_report, in_range, RAM_RANGES  # noqa: E402


def read_kind(address):
    """'ram' for whitelisted RAM (FEE0 bulk, or FEE2 words with --ram-via-words),
    'words' (FEE2) for word-readable non-RAM blocks such as MMIO 0x2006xxxx."""
    return 'ram' if in_range(address, 1, RAM_RANGES) else 'words'
from z50_probe import decode_events  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
# S177, Z50 C2.60 S148-USBW: MovieFNumber (D1A9) follows the video
# display. FNumber (5007) can differ. Both are hundredths of an f-stop.
PROPS = (0xd1a6, 0xd1a2, 0xd0a0, 0xd0a4, 0xd1f0, 0xd1a9, 0x5007, 0x5008)


def snapshot(client, ranges, folder, stage):
    out = dict(stage=stage, utc=datetime.now(timezone.utc).isoformat(), blocks={})
    t0 = time.monotonic()
    for name, address, length, kind in ranges:
        data = bytearray()
        step = 16 if kind == 'words' else 0x8000
        for offset in range(0, length, step):
            data += (client.words(address + offset) if kind == 'words'
                     else client.ram(address + offset, min(step, length - offset)))
        (folder / f'{stage}-{name}.bin').write_bytes(data)
        block = dict(address=hex(address), length=length, access=kind, sha256=hashlib.sha256(data).hexdigest())
        if kind == 'words' and length <= 0x100:
            block['words'] = {hex(address + i): hex(int.from_bytes(data[i:i + 4], 'little'))
                              for i in range(0, len(data), 4)}
        out['blocks'][name] = block
    out['seconds'] = round(time.monotonic() - t0, 3)
    return out


def props(client):
    result = {}
    for code in PROPS:
        try:
            result[hex(code)] = client.property(code)
        except Exception as exc:  # property may be unsupported; keep going
            result[hex(code)] = repr(exc)
    return result


def lv_frame(camera, path):
    data, resp = camera.read(0x9203)
    soi = data.find(b'\xff\xd8\xff')
    if resp[0] == 0x2001 and soi >= 0:
        path.write_bytes(data[soi:])
        return len(data) - soi
    return hex(resp[0])


def events(camera):
    data, resp = camera.read(0x90c7)
    return [dict(code=hex(c), param=hex(p)) for c, p in decode_events(data)] if resp[0] == 0x2001 else hex(resp[0])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--label', required=True)
    p.add_argument('--at', type=float, nargs='+', default=[1, 3, 5, 8], help='seconds after record start')
    p.add_argument('--app-mode', action='store_true', help='set D1F0=1 (volatile) so 920A is allowed')
    p.add_argument('--full-preview', action='store_true', help='FULL profile in preview before recording')
    p.add_argument('--full-record', action='store_true', help='FULL profile for snapshots during recording')
    p.add_argument('--no-record', action='store_true')
    p.add_argument('--size', type=int, choices=range(13), help='set movie size D0A0 first')
    p.add_argument('--out', type=Path)
    p.add_argument('--ram-via-words', action='store_true', help='read RAM with FEE2 words, never FEE0')
    p.add_argument('--read-before-stop', nargs='+', default=[], metavar='ADDR:LEN',
                   type=lambda s: tuple(int(x, 0) for x in s.split(':')),
                   help='RAM blocks read once after the last record snapshot, before EndMovieRecord')
    a = p.parse_args()
    folder = (a.out or ROOT / 'reports/usb-captures' / f'{datetime.now():%Y%m%d-%H%M%S}-{a.label}').resolve()
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(schema=1, kind='record_capture', label=a.label, read_only_memory=True, snapshots=[],
                  steps=[], outcome='in_progress')

    def step(name, value):
        report['steps'].append(dict(utc=datetime.now(timezone.utc).isoformat(), step=name, value=value))
        save_report(folder / 'report.json', report)
        print(name, value, flush=True)

    client = None
    try:
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            info = camera.device_info()
            report['camera'] = dict(model=info['model'], version=info['version'], ops=len(info['operations']))
            client = DebugClient(camera)
            client.ram_via_words = a.ram_via_words
            step('identify', client.probe())
            step('props_before', props(client))
            if a.size is not None:
                # D0A0 movie size (UINT8 0..12; 0 4K30, 2 4K24, 5 1080p60, 7 1080p30 per Nikon enum)
                if a.app_mode:
                    step('set_D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
                step('set_D0A0', [a.size, hex(camera.write(0x1016, (0xd0a0,), bytes([a.size]))[0])])
                time.sleep(2)
                step('D0A0', client.property(0xd0a0))
            report['snapshots'].append(snapshot(client, FULL if a.full_preview else QUICK, folder, 'preview'))
            step('preview_snapshot', report['snapshots'][-1]['seconds'])
            if not a.no_record:
                if a.app_mode:
                    step('set_D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
                step('StartLiveView', hex(camera.send(0x9201)[0]))
                time.sleep(0.5)
                step('D0A4', client.property(0xd0a4))
                code, params = camera.send(0x920a)
                t0 = time.monotonic()
                step('StartMovieRecord', [hex(code), list(params)])
                if code == 0x2001:
                    try:
                        for i, when in enumerate(sorted(a.at)):
                            time.sleep(max(0, when - (time.monotonic() - t0)))
                            snap = snapshot(client, FULL if a.full_record else QUICK, folder, f'rec{i}-{when:g}s')
                            snap['t_record'] = round(time.monotonic() - t0, 3)
                            snap['properties'] = props(client)
                            report['snapshots'].append(snap)
                            step(f'rec_snapshot_{when:g}s', snap['seconds'])
                            step(f'lv_frame_{when:g}s', lv_frame(camera, folder / f'lv-{when:g}s.jpg'))
                        step('events_during', events(camera))
                        if a.read_before_stop:
                            # S75/S76: the camera stops answering PTP after EndMovieRecord, so
                            # RAM-only evidence (S76 release snapshot) is read while recording.
                            snap = snapshot(client, [('before_stop_' + hex(addr), addr, n, read_kind(addr))
                                                     for addr, n in a.read_before_stop], folder, 'before-stop')
                            report['snapshots'].append(snap)
                            step('before_stop_snapshot', snap['seconds'])
                    finally:
                        code, params = camera.send(0x920b)
                        step('EndMovieRecord', [hex(code), list(params), round(time.monotonic() - t0, 2)])
                    time.sleep(3)
                    step('events_after', events(camera))
                    report['snapshots'].append(snapshot(client, QUICK, folder, 'after-stop'))
                    step('after_snapshot', report['snapshots'][-1]['seconds'])
            step('props_after', props(client))
            report['outcome'] = 'done'
    except Exception as exc:
        report.update(outcome='error', error=repr(exc))
    finally:
        if client:
            report['transactions'] = len(client.audit)
        save_report(folder / 'report.json', report)
    print(json.dumps(dict(outcome=report['outcome'], error=report.get('error'), folder=str(folder))))
    return int(report['outcome'] != 'done')


if __name__ == '__main__':
    raise SystemExit(main())
