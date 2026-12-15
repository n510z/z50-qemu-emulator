# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the live H.264 encoder session over USB while the camera records (S70R debugger, read-only memory).

Static map (stock C2.60): *(0xc180a7e8) = AVC parameter object (constructor 0x102aa8b2, 0x1a0 bytes),
*(0xc180a7f0) = encoder context passed to the frame-encode call 0x102ab3d6 (via 0x104d5f92 / 0x104d6152):
ctx[0] params, ctx[2] -> 2 words for regs +0x404/+0x408, ctx[3..6] frame descriptors ([0] plane count,
plane pairs from [2], +0x50 halfword), ctx[7..10] pairs for +0x470..+0x49c, ctx[0xb/0xd/0xe/0x10] for
+0x4c4/+0x4b0/+0x4c8/+0x4b4. Driver key/value table 0xc1d44788 (16 x 8 bytes), H264EV1 state 0xc1d44748,
movie encode globals 0xc1d774c0. Every pointer that lands in whitelisted RAM is followed one level.

Sequence: identify, ApplicationMode D1F0=1 (volatile), StartMovieRecord 920A, snapshots at --at seconds,
EndMovieRecord 920B (always). Memory is read with FEE2 words only.
Usage: python z50_encoder_capture.py --label 4k --at 1 3
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient, in_range, RAM_RANGES, save_report  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIXED = [('globals_a7e0', 0xc180a7e0, 0x20), ('h264ev1_state', 0xc1d44748, 0x148), ('kv_table', 0xc1d44788, 0x80),
         ('counters_6e40', 0xc1806e40, 0x10), ('movie_globals', 0xc1d774c0, 0x20)]


def ram(client, address, length):
    return client.ram(address, length)


def words_of(data):
    return [int.from_bytes(data[i:i + 4], 'little') for i in range(0, len(data) - 3, 4)]


def snapshot(client, stage):
    blocks, seen = {}, set()

    def grab(name, address, length):
        if address in seen or not in_range(address, length, RAM_RANGES):
            return None
        seen.add(address)
        data = ram(client, address, length)
        blocks[name] = dict(address=hex(address), length=length, hex=data.hex())
        return data

    t0 = time.monotonic()
    for name, address, length in FIXED:
        grab(name, address, length)
    g = words_of(bytes.fromhex(blocks['globals_a7e0']['hex']))
    params_ptr, ctx_ptr = g[2], g[4]                    # 0xc180a7e8, 0xc180a7f0
    grab('params', params_ptr, 0x1a0)
    ctx = grab('ctx', ctx_ptr, 0x80)
    if ctx:
        for i, w in enumerate(words_of(ctx)):
            if w and in_range(w, 0x80, RAM_RANGES) and w not in (params_ptr, ctx_ptr):
                grab(f'ctx_{i:02x}_target', w, 0x80)
    kv = blocks.get('kv_table')
    if kv:
        kw = words_of(bytes.fromhex(kv['hex']))
        for i in range(0, len(kw), 2):
            if kw[i] and in_range(kw[i + 1], 0x80, RAM_RANGES):
                grab(f'kv_{kw[i]:08x}', kw[i + 1], 0x80)
    return dict(stage=stage, seconds=round(time.monotonic() - t0, 2), params_ptr=hex(params_ptr), ctx_ptr=hex(ctx_ptr),
                blocks=blocks)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--label', required=True)
    p.add_argument('--at', type=float, nargs='+', default=[1, 3])
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    folder = (a.out or ROOT / 'reports/usb-captures' / f'{datetime.now():%Y%m%d-%H%M%S}-enc-{a.label}').resolve()
    folder.mkdir(parents=True, exist_ok=False)
    report = dict(kind='encoder_session_capture', label=a.label, read_only_memory=True, steps=[], snapshots=[])

    def step(name, value):
        report['steps'].append(dict(t=time.strftime('%H:%M:%S'), step=name, value=value))
        save_report(folder / 'report.json', report)
        print(name, value, flush=True)

    client = None
    recording = False
    try:
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            client = DebugClient(camera)
            client.ram_via_words = True
            step('identify', client.probe())
            step('props', {hex(c): client.property(c) for c in (0xd1a6, 0xd0a0, 0xd0a4, 0xd1f0)})
            report['snapshots'].append(snapshot(client, 'preview'))
            step('preview', dict(params=report['snapshots'][-1]['params_ptr'], ctx=report['snapshots'][-1]['ctx_ptr']))
            step('set_D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
            time.sleep(0.5)
            resp = camera.send(0x920a)
            step('StartMovieRecord', hex(resp[0]))
            recording = resp[0] == 0x2001
            t0 = time.monotonic()
            if recording:
                for at in a.at:
                    time.sleep(max(0, at - (time.monotonic() - t0)))
                    snap = snapshot(client, f'record_{at:g}s')
                    report['snapshots'].append(snap)
                    step(f'record_{at:g}s', dict(params=snap['params_ptr'], ctx=snap['ctx_ptr'], seconds=snap['seconds'],
                                                 blocks=len(snap['blocks'])))
    except Exception as exc:
        report['error'] = repr(exc)
        print('error', repr(exc), flush=True)
    finally:
        if recording:
            try:
                with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
                    resp = camera.send(0x920b)
                    step('EndMovieRecord', hex(resp[0]))
            except Exception as exc:
                report['stop_error'] = repr(exc)
                print('stop error', repr(exc), flush=True)
        if client:
            report['transactions'] = len(client.audit)
        save_report(folder / 'report.json', report)
    print('report', folder / 'report.json')


if __name__ == '__main__':
    main()
