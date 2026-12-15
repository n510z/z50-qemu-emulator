"""S143 clip still on the camera: check the patch bytes, record over USB, watch the picture jobs, fetch the movie header.

One WPD session, read-only memory (FEE2 words): S143 site + stub bytes, REQ/ACT, resizer job arguments
0xc232cee0 and register image 0xc18b6620 before the record and every ~0.1 s for --after seconds after the
stop; then the new object's first bytes (moov with udta/NCDT) are saved. Record = D1F0=1, 9201, 920A, 920B, 9202.
"""
import argparse
import json
import struct
import time
from pathlib import Path

from z50_debug import DebugClient
from z50_ptp import WpdCamera

ROOT = Path(__file__).resolve().parents[2]
CHECK = (('site', 0x100aa5f0, 0x20), ('stub', 0x11e18290, 0x90), ('mode', 0xd0395ec0, 0x10),
         ('jobs', 0xc232cee0, 0x30), ('regs', 0xc18b6620, 0x30), ('size_code', 0xc1890920, 0x10),
         ('job_ptr', 0xc1890980, 0x10))
WATCH = ('jobs', 'regs', 'size_code', 'job_ptr')


def handles(cam):
    data, resp = cam.read(0x1007, (0xffffffff, 0, 0))
    if resp[0] != 0x2001:
        raise RuntimeError(f'GetObjectHandles {resp[0]:#x}')
    n = struct.unpack_from('<I', data)[0]
    return set(struct.unpack_from(f'<{n}I', data, 4))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--record', type=float, default=6)
    p.add_argument('--after', type=float, default=12)
    p.add_argument('--header', type=int, default=0x300000)
    p.add_argument('--any-mode', action='store_true')
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output directory is required')
    out.mkdir(parents=True)
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam, (out/'log.jsonl').open('x', encoding='utf8') as log:
        c = DebugClient(cam)
        start = time.monotonic()
        last = {}

        def note(**kw):
            kw['t'] = round(time.monotonic() - start, 3)
            log.write(json.dumps(kw) + '\n')
            log.flush()
            print(json.dumps(kw), flush=True)

        def read(names, phase, quiet=False):
            s = {}
            for name, address, length in CHECK:
                if name in names:
                    try:
                        data = b''.join(c.words(address + i) for i in range(0, length, 16))
                        s[name] = data.hex()
                    except Exception as exc:
                        s[name] = repr(exc)
            changed = {k: v for k, v in s.items() if last.get(k) != v}
            last.update(s)
            if changed or not quiet:
                note(phase=phase, **changed)

        note(probe=c.probe(), d1a6=c.property(0xd1a6))
        read([n for n, _, _ in CHECK], 'before')
        act = bytes.fromhex(last['mode'])[4:8]
        note(act=act.hex(), open_gate=act == b'OGT1')
        if act != b'OGT1' and not a.any_mode:
            note(stop='ACT is not OGT1: choose 3216x2160 OG in the frame size menu (or --any-mode)')
            return 1
        before = handles(cam)
        note(objects=len(before))
        note(D1F0=hex(cam.write(0x1016, (0xd1f0,), b'\x01')[0]))
        note(StartLiveView=hex(cam.send(0x9201)[0]))
        time.sleep(2)
        code, params = cam.send(0x920a)
        note(StartMovieRecord=hex(code), params=list(params))
        if code == 0x2001:
            try:
                time.sleep(a.record)
            finally:
                code, params = cam.send(0x920b)
                note(EndMovieRecord=hex(code), params=list(params))
            end = time.monotonic() + a.after
            while time.monotonic() < end:
                read(WATCH, 'after', quiet=True)
        note(EndLiveView=hex(cam.send(0x9202)[0]))
        read([n for n, _, _ in CHECK], 'end')
        new = sorted(handles(cam) - before)
        note(new_objects=[hex(h) for h in new])
        for h in new:
            info, resp = cam.read(0x1008, (h,))
            size = struct.unpack_from('<I', info, 8)[0]
            n = info[52]
            name = info[53:53 + 2*n].decode('utf-16-le').rstrip('\0')
            total = min(size, a.header)
            data = bytearray()
            while len(data) < total:
                chunk, resp = cam.read(0x101b, (h, len(data), min(0x100000, total - len(data))))
                if resp[0] != 0x2001 or not chunk:
                    raise RuntimeError(f'GetPartialObject {resp[0]:#x}')
                data += chunk
            (out/f'{name}.head').write_bytes(data)
            note(object=hex(h), name=name, size=size, saved=len(data))
    print(json.dumps(dict(folder=str(out))))


if __name__ == '__main__':
    raise SystemExit(main())
