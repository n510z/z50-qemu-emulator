"""USB record with a read-only register timeline around the record stop (Open Gate preview fault).

One WPD session: sample in preview, D1F0=1, StartLiveView, sample, StartMovieRecord 920A, sample,
EndMovieRecord 920B (always), sample. One LV JPEG per phase. No memory writes.
"""
import argparse
import json
import struct
import time
from pathlib import Path

from z50_debug import DebugClient
from z50_ptp import WpdCamera
from s137_timeline import BLOCKS, FAST, LCD

ROOT = Path(__file__).resolve().parents[2]
EXTRA = ('lcd_scale', 'lcd_plane')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--preview', type=float, default=8)
    p.add_argument('--record', type=float, default=8)
    p.add_argument('--after', type=float, default=25)
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output directory is required')
    out.mkdir(parents=True)
    DebugClient.extra_ranges = LCD
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam, (out/'timeline.jsonl').open('x', encoding='utf8') as log:
        c = DebugClient(cam)
        start = time.monotonic()
        previous = {}

        def note(**kw):
            kw['t'] = round(time.monotonic() - start, 2)
            log.write(json.dumps(kw) + '\n')
            log.flush()
            print(kw, flush=True)

        def sample(phase, names=FAST):
            s = dict(t=round(time.monotonic() - start, 2), phase=phase)
            try:
                for name, address, length in BLOCKS:
                    if name in names:
                        data = b''.join(c.words(address + i) for i in range(0, length, 16))
                        s[name] = [f'{x:08x}' for x in struct.unpack(f'<{length//4}I', data)]
            except Exception as exc:
                s['error'] = repr(exc)
            log.write(json.dumps(s) + '\n')
            log.flush()
            changed = [k for k in s if k not in ('t', 'phase') and s[k] != previous.get(k)]
            if changed:
                print(f"{s['t']:6.1f} {phase:8} " + '; '.join(f"{k}={' '.join(s[k]) if isinstance(s[k], list) else s[k]}"
                                                               for k in changed if k != 'request'), flush=True)
            previous.update(s)

        def frame(tag):
            try:
                data, resp = cam.read(0x9203)
                soi = data.find(b'\xff\xd8\xff')
                if resp[0] == 0x2001 and soi >= 0:
                    (out/f'lv-{tag}.jpg').write_bytes(data[soi:])
                    (out/f'lv-{tag}.hdr').write_bytes(data[:soi])
                note(lv=tag, resp=hex(resp[0]), size=len(data))
            except Exception as exc:
                note(lv=tag, error=repr(exc))

        def run(phase, seconds):
            sample(phase, FAST + EXTRA)
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                sample(phase)
            sample(phase, FAST + EXTRA)

        note(probe=c.probe(), memory_writes=False)
        run('preview', a.preview)
        note(set_D1F0=hex(cam.write(0x1016, (0xd1f0,), b'\x01')[0]))
        run('appmode', 4)
        note(StartLiveView=hex(cam.send(0x9201)[0]))
        run('usb_lv', 4)
        frame('before')
        code, params = cam.send(0x920a)
        note(StartMovieRecord=hex(code), params=list(params))
        if code == 0x2001:
            try:
                run('record', a.record)
                frame('record')
            finally:
                code, params = cam.send(0x920b)
                note(EndMovieRecord=hex(code), params=list(params))
            run('after', 6)
            frame('after')
            run('after', a.after)
            frame('after-late')
        note(EndLiveView=hex(cam.send(0x9202)[0]))
        run('lv_off', 6)
    print(json.dumps(dict(folder=str(out))))


if __name__ == '__main__':
    raise SystemExit(main())
