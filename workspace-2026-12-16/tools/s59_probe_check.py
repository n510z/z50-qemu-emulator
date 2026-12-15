# SPDX-License-Identifier: GPL-3.0-or-later
"""Judge an S59 probe MOV: did the last ISP scaler obey a 3328-wide descriptor?

Obeyed: the coded 3840x2160 frame holds live picture in columns 0..~3327 and a
stale/flat band to the right (low frame-to-frame change and/or low detail).
Not obeyed: change and detail are spread over the full width like S54.
Reports per 64-column band: mean |frame difference| and mean |horizontal gradient|.
This is a heuristic on decoded frames; look at the frames too.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'.toolchain/media-python'))
import av  # noqa: E402

BAND, SPLIT = 64, 3328


def analyze(path, frames=60):
    grey, size = [], None
    with av.open(str(path)) as c:
        for i, f in enumerate(c.decode(video=0)):
            a = f.to_ndarray(format='gray').astype(np.float32)
            size = a.shape[::-1]
            grey.append(a[::4, :])
            if len(grey) >= frames:
                break
    g = np.stack(grey)
    motion = np.abs(np.diff(g, axis=0)).mean(axis=(0, 1))
    detail = np.abs(np.diff(g, axis=2)).mean(axis=(0, 1))
    bands = [dict(x=x, motion=round(float(motion[x:x+BAND].mean()), 3),
                  detail=round(float(detail[x:x+BAND].mean()), 3))
             for x in range(0, g.shape[2]-BAND+1, BAND)]
    left = [b for b in bands if b['x']+BAND <= SPLIT-64]
    right = [b for b in bands if b['x'] >= SPLIT+64]
    ratio = lambda k: (np.mean([b[k] for b in right]) / max(1e-6, np.mean([b[k] for b in left]))) if right else None
    m, d = ratio('motion'), ratio('detail')
    verdict = 'no_right_band' if right == [] else ('scaler_obeyed_descriptor' if (m < 0.35 or d < 0.35)
                                                   else 'full_width_picture_like_s54')
    return dict(file=Path(path).name, size=size, frames=len(grey), right_to_left_motion=m,
                right_to_left_detail=d, verdict=verdict, bands=bands)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('movies', nargs='+'); p.add_argument('--output', type=Path)
    a = p.parse_args()
    rows = [analyze(m) for m in a.movies]
    for r in rows:
        print(r['file'], r['size'], r['verdict'], 'motion', r['right_to_left_motion'], 'detail', r['right_to_left_detail'])
    if a.output:
        a.output.write_text(json.dumps(rows, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
