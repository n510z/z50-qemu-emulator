"""Amplitude of the 27.9-row and 7.11-row patterns versus vertical position (PDAF band test)."""
import json
import sys
import av
import numpy as np

c = av.open(sys.argv[1])
acc, k = None, 0
for f in c.decode(c.streams.video[0]):
    x = f.to_ndarray(format='gray').astype(np.float64)
    acc = x if acc is None else acc + x
    k += 1
    if k == 60:
        break
a = acc / k
H, W = a.shape
prof = a[:, W // 10:W * 2 // 3].mean(axis=1)
trend = np.convolve(np.pad(prof, 40, mode='edge'), np.ones(81) / 81, 'valid')
rel = (prof - trend) / trend * 100          # % of level


def amp(seg, period):
    t = np.arange(len(seg)); w = np.hanning(len(seg))
    return float(2 * abs((seg * w * np.exp(-2j * np.pi * t / period)).sum()) / w.sum())


rows = []
for y in range(0, H - 168, 84):
    seg = rel[y:y + 168]
    rows.append((y, round(amp(seg, 27.93), 3), round(amp(seg, 7.11), 3), round(float(np.std(seg)), 3)))
print(json.dumps(dict(H=H, rows=rows)))
