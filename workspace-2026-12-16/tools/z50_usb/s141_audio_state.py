"""Read-only timeline of the sound driver state (BAudioService / CSoundService RAM) while the camera plays a clip.

Addresses from docs/research/AUDIO-STACK-RU.md (static). Nothing is written to the camera.
"""
import argparse, json, struct, time
from pathlib import Path
from z50_debug import DebugClient
from z50_ptp import WpdCamera

ROOT = Path(__file__).resolve().parents[2]
READS = (('driver', 0xc1808b10, 0x90),       # BAudioService: mode, format indices, record/play flags, callbacks
         ('buffers', 0xc1d496e0, 0x150),     # lower-layer requests and record/play buffer parameters
         ('sound', 0xc18170f0, 0x30),        # CSoundService state
         ('paths', 0xc1f8c530, 0x170))       # CSoundService path/gain records


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--seconds', type=float, default=120)
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output directory is required')
    out.mkdir(parents=True)
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam, (out/'audio.jsonl').open('x', encoding='utf8') as log:
        c = DebugClient(cam)
        print(c.probe(), 'D1A6', c.property(0xd1a6), flush=True)
        c.allow_playback_mode()
        start = time.monotonic()
        prev = {}
        while time.monotonic() - start < a.seconds:
            s = dict(t=round(time.monotonic() - start, 2))
            for name, address, n in READS:
                s[name] = [x for i in range(0, n, 16) for x in struct.unpack('<4I', c.words(address + i))]
            log.write(json.dumps(s) + '\n')
            log.flush()
            for name, address, n in READS:
                old = prev.get(name)
                diff = [(address + 4*i, old[i] if old else None, v) for i, v in enumerate(s[name]) if not old or old[i] != v]
                if old and diff:
                    print(s['t'], name, ' '.join(f'{at:08x}:{b:08x}>{v:08x}' for at, b, v in diff[:24]), flush=True)
                elif not old:
                    print(s['t'], name, ' '.join(f'{v:08x}' for v in s[name]), flush=True)
            prev = s


if __name__ == '__main__':
    raise SystemExit(main())
