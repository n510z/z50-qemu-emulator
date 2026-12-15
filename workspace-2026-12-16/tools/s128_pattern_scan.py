# SPDX-License-Identifier: GPL-3.0-or-later
"""S128: find the band/comb period in any orientation, not only the known 27.94 / 55.88 / 7.14 rows.

grid_precise_fit.py only scans rows in 26-30 and 45-70. S128 uses a 5/3 filter, whose PDAF residue is
predicted at ~6.95 rows and whose 3-phase comb (if any) can be vertical, horizontal or at a short period.
This scans the 2D spectrum of the mean frame and both 1D profiles over periods 2..120.

Usage: python tools/s128_pattern_scan.py CLIP.MOV [...] > scan.jsonl
"""
import json, sys
from pathlib import Path
import av
import numpy as np


def blur(x, s):
    r = int(4 * s + 0.5)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2)
    k /= k.sum()
    return np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode='reflect'), k, 'valid'), 0, x)


def blur2(x, s):
    return blur(blur(x, s).T, s).T


def frames_mean(path, n=32):
    c = av.open(str(path)); v = c.streams.video[0]
    acc = None; k = 0
    for f in c.decode(v):
        x = f.to_ndarray(format='gray').astype(np.float64)
        acc = x if acc is None else acc + x
        k += 1
        if k == n:
            break
    c.close()
    return acc / k, k, (v.width, v.height)


def demod(profile, period):
    t = np.arange(len(profile), dtype=float)
    w = np.hanning(len(t))
    z = 2 * np.sum(profile * w * np.exp(-2j * np.pi * t / period)) / w.sum()
    return abs(z)


def scan1d(rel, lo, hi, step):
    ps = np.arange(lo, hi, step)
    a = np.array([demod(rel, p) for p in ps])
    order = np.argsort(a)[::-1]
    peaks = []
    for k in order:
        p = float(ps[k])
        if all(abs(p - q[0]) > 0.6 for q in peaks):
            peaks.append((round(p, 3), round(100 * float(a[k]), 4)))
        if len(peaks) == 5:
            break
    return peaks, round(100 * float(np.median(a)), 4)


def spectrum_peaks(hp, top=8):
    """2D FFT of the high-passed mean frame -> list of (period_rows, period_cols, amp%)."""
    h, w = hp.shape
    win = np.outer(np.hanning(h), np.hanning(w))
    F = np.fft.rfft2(hp * win)
    mag = np.abs(F) * 2 / win.sum()
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    r = np.hypot(fy * (w / h), fx)
    mag[r < 1 / 120.0] = 0
    flat = mag.ravel()
    idx = np.argsort(flat)[::-1]
    out = []
    for k in idx[:4000]:
        iy, ix = divmod(int(k), mag.shape[1])
        py = 1 / abs(fy[iy, 0]) if fy[iy, 0] else float('inf')
        px = 1 / abs(fx[0, ix]) if fx[0, ix] else float('inf')
        if all(abs(py - o[0]) > 0.5 and abs(px - o[1]) > 0.5 for o in out):
            out.append((round(py, 3), round(px, 3), round(100 * float(flat[k]), 4)))
        if len(out) == top:
            break
    return out


def measure(path, n=32):
    a, k, (W, H) = frames_mean(path, n)
    h, w = a.shape
    hp = a - blur2(a, 12)
    rel_level = float(a.mean())
    out = dict(file=str(path), size=[W, H], frames=k, level=round(rel_level, 1),
               peaks2d=spectrum_peaks(hp), profiles={})
    for axis, name in ((1, 'rows'), (0, 'cols')):
        for roi, (l0, l1) in dict(wide=(0.1, 0.9), left=(0.1, 0.45), right=(0.65, 0.9)).items():
            if axis == 1:
                sub = a[int(h * 0.1):int(h * 0.9), int(w * l0):int(w * l1)]
                prof = sub.mean(axis=1)
            else:
                sub = a[int(h * l0):int(h * l1), int(w * 0.1):int(w * 0.9)]
                prof = sub.mean(axis=0)
            trend = np.convolve(np.pad(prof, 40, mode='reflect'), np.ones(81) / 81, 'valid')
            rel = (prof - trend) / np.maximum(trend, 1)
            peaks, floor = scan1d(rel, 2.0, 120.0, 0.005 if axis == 1 else 0.01)
            out['profiles'][f'{name}_{roi}'] = dict(
                floor_pct=floor, peaks=peaks,
                at6_95=round(100 * demod(rel, 6.9516), 4),
                at7_14=round(100 * demod(rel, 7.14), 4),
                at27_94=round(100 * demod(rel, 27.940003), 4),
                at55_88=round(100 * demod(rel, 55.880006), 4),
                at2=round(100 * demod(rel, 2.0), 4),
                at3=round(100 * demod(rel, 3.0), 4),
                at5=round(100 * demod(rel, 5.0), 4))
    return out


if __name__ == '__main__':
    for p in sys.argv[1:]:
        try:
            r = measure(Path(p))
        except Exception as e:
            r = dict(file=p, error=repr(e))
        print(json.dumps(r), flush=True)