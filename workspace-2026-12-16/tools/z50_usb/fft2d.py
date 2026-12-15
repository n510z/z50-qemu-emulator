"""2D spectrum of the static pattern: mean of N frames, high-pass, windowed FFT, list strongest peaks."""
import json
import sys
import av
import numpy as np

path = sys.argv[1]
c = av.open(path)
acc, k = None, 0
for f in c.decode(c.streams.video[0]):
    x = f.to_ndarray(format='gray').astype(np.float64)
    acc = x if acc is None else acc + x
    k += 1
    if k == 60:
        break
a = acc / k
H, W = a.shape
y0, y1, x0, x1 = 200, 200 + 1536, 300, 300 + 2560
r = a[y0:y1, x0:x1]
# remove scene: subtract 2D box blur (31x31)
from numpy.lib.stride_tricks import sliding_window_view
pad = np.pad(r, 15, mode='edge')
cs = pad.cumsum(0).cumsum(1)
cs = np.pad(cs, ((1, 0), (1, 0)))
blur = (cs[31:, 31:] - cs[:-31, 31:] - cs[31:, :-31] + cs[:-31, :-31]) / 961
hp = (r - blur) / np.maximum(blur, 1)          # relative (multiplicative) residue
win = np.outer(np.hanning(hp.shape[0]), np.hanning(hp.shape[1]))
F = np.fft.rfft2(hp * win)
P = np.abs(F)
fy = np.fft.fftfreq(hp.shape[0])
fx = np.fft.rfftfreq(hp.shape[1])
P[0, :] = 0; P[:, 0] = 0
# ignore very low frequencies (residual scene) and |fy|>0.45
mask = (np.abs(fy)[:, None] < 0.004) & (fx[None, :] < 0.004)
P[mask] = 0
peaks = []
Q = P.copy()
for _ in range(14):
    i, j = np.unravel_index(np.argmax(Q), Q.shape)
    peaks.append(dict(fy=round(float(fy[i]), 5), fx=round(float(fx[j]), 5),
                      period_y=round(1 / fy[i], 2) if fy[i] else None, period_x=round(1 / fx[j], 1) if fx[j] else None,
                      amp=round(float(Q[i, j]) / (win.sum() / 2) * 100, 4)))
    Q[max(0, i - 3):i + 4, max(0, j - 3):j + 4] = 0
    if i < 4:
        Q[-4 + i:, max(0, j - 3):j + 4] = 0
print(json.dumps(dict(file=path[-30:], frames=k, peaks_pct=peaks), indent=0))
