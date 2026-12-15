# SPDX-License-Identifier: GPL-3.0-or-later
"""Precise row-grid fit of decoded MOV clips (S126): mean of 24 frames, relative high-pass row profile,
complex demodulation scanned at 0.002 rows in 26-30 and 0.01 rows in 45-70 (pyramid level 1 at 55.88).

grid_anatomy.py scans at 0.1 rows and cannot separate 27.940 from 27.946. Reports amplitude (% of local
level) at the best period, at the predicted 27.940003 / 55.880006 / 7.14 and the band median (floor).
Gamma-encoded grayscale; scene aliasing is a confound - compare like scenes.
Usage: python tools/grid_precise_fit.py CLIP.MOV [...] > fits.jsonl
"""
import json, sys
from pathlib import Path
import av
import numpy as np


def gaussian_filter1d(x, s, mode='reflect'):
    r = int(4*s+0.5); k = np.exp(-0.5*(np.arange(-r, r+1)/s)**2); k /= k.sum()
    return np.convolve(np.pad(x, r, mode='reflect'), k, 'valid')


def frames_mean(path, n=24):
    c = av.open(str(path)); v = c.streams.video[0]; acc = None; k = 0
    try:
        for f in c.decode(v):
            x = f.to_ndarray(format='gray').astype(np.float64)
            acc = x if acc is None else acc + x; k += 1
            if k == n: break
    except Exception as e:
        if acc is None: raise
    return acc / k, k, (v.width, v.height)


def amp(profile, period):
    t = np.arange(len(profile), dtype=float); w = np.hanning(len(t))
    z = 2*np.sum(profile*w*np.exp(-2j*np.pi*t/period))/w.sum()
    return abs(z)


def scan(profile, lo, hi, step=0.002):
    ps = np.arange(lo, hi, step); a = np.array([amp(profile, p) for p in ps])
    k = int(a.argmax()); return float(ps[k]), 100*float(a[k]), 100*float(np.median(a))


def measure(path, n=24):
    a, k, (W, H) = frames_mean(path, n)
    h, w = a.shape; y0, y1 = h//10, h*9//10
    out = dict(file=str(path), size=[W, H], frames=k, rois={})
    for name, (x0, x1) in dict(wide=(w//10, w*9//10), left=(w//10, w*2//3), right=(w*3//4, w*9//10)).items():
        prof = a[y0:y1, x0:x1].mean(axis=1)
        trend = gaussian_filter1d(prof, 20, mode='reflect')
        rel = (prof-trend)/np.maximum(trend, 1)
        p, ap, floor = scan(rel, 26, 30)
        p2, ap2, floor2 = scan(rel, 45, 70, 0.01)
        out['rois'][name] = dict(level=round(float(prof.mean()), 1), best=round(p, 3), amp=round(ap, 3), floor26_30=round(floor, 3),
                                 at27_940=round(100*amp(rel, 27.940003), 3), at7_14=round(100*amp(rel, 7.14), 3),
                                 best45_70=round(p2, 2), amp45_70=round(ap2, 3), floor45_70=round(floor2, 3),
                                 at55_88=round(100*amp(rel, 55.880006), 3))
    return out


if __name__ == '__main__':
    res = []
    for p in sys.argv[1:]:
        try:
            r = measure(Path(p))
        except Exception as e:
            r = dict(file=p, error=repr(e))
        print(json.dumps(r), flush=True); res.append(r)
