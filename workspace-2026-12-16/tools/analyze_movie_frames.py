# SPDX-License-Identifier: GPL-3.0-or-later
"""Classify every decoded frame of a camera MOV: good, smeared (vertical streaks), repeated.

Hardware acceptance check for open-gate builds. A file that plays at 29.97p is
not proof of live video: S24 DSC_0035 (450 frames) holds only ~18 distinct
good images and freezes after ~3 s; S27 DSC_0036 is the same.

smeared: mean |vertical gradient| < 0.5 x mean |horizontal gradient| on a
160x90 grey thumbnail (columns nearly constant). new: a good frame differing
from the previous good frame by more than --threshold (mean absolute, 0..255).
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'.toolchain/media-python'))
import av  # noqa: E402


def analyze(path, threshold=0.3):
    frames, rate = [], None
    with av.open(str(path)) as c:
        vs = c.streams.video[0]
        rate = float(vs.average_rate)
        size = (vs.codec_context.width, vs.codec_context.height)
        for f in c.decode(video=0):
            frames.append(np.asarray(f.to_image().resize((160, 90)).convert('L'), np.float32))
    kinds, new_good, last_good = [], [], None
    for i, a in enumerate(frames):
        ratio = float(np.abs(np.diff(a, axis=0)).mean() / (np.abs(np.diff(a, axis=1)).mean() + 1e-6))
        smeared = ratio < 0.5
        kinds.append('g' if smeared else '.')
        if not smeared:
            if last_good is None or float(np.abs(a - last_good).mean()) > threshold:
                new_good.append(i)
            last_good = a
    smeared_idx = [i for i, k in enumerate(kinds) if k == 'g']
    last_activity = max(new_good[-1] if new_good else 0, smeared_idx[-1] if smeared_idx else 0)
    gaps = np.diff(new_good) if len(new_good) > 1 else []
    return dict(file=path.name, size=list(size), fps=round(rate, 3), frames=len(frames),
                smeared_frames=len(smeared_idx), distinct_good_frames=len(new_good),
                new_good_frame_indices=new_good[:80],
                median_new_frame_gap=float(np.median(gaps)) if len(gaps) else None,
                effective_new_fps=round(rate/float(np.median(gaps)), 2) if len(gaps) else None,
                last_activity_frame=last_activity, last_activity_s=round(last_activity/rate, 2),
                frozen_after_s=round(last_activity/rate, 2) if last_activity < len(frames)-rate else None,
                pattern=''.join(kinds),
                verdict='live' if len(new_good) > 0.8*len(frames) and not smeared_idx else 'not_live_video')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('movies', type=Path, nargs='+')
    p.add_argument('--threshold', type=float, default=0.3)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    rows = [analyze(m, a.threshold) for m in a.movies]
    for r in rows:
        print(json.dumps({k: v for k, v in r.items() if k not in ('pattern', 'new_good_frame_indices')}))
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(rows, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
