"""Where does the 27.9-row ripple live? Per channel, per frame (phase), per horizontal band."""
import json
import sys
import av
import numpy as np


def hp(r):
    return r - np.convolve(np.pad(r, 40, mode='edge'), np.ones(81) / 81, 'valid')


def cplx(r, period):
    r = hp(r); n = len(r); t = np.arange(n); w = np.hanning(n)
    return 2 * (r * w * np.exp(-2j * np.pi * t / period)).sum() / w.sum()


def spectrum(r, periods):
    return [abs(cplx(r, p)) for p in periods]


path = sys.argv[1]
c = av.open(path)
v = c.streams.video[0]
frames = []
for f in c.decode(v):
    frames.append(f.to_ndarray(format='rgb24').astype(float))
    if len(frames) == 24:
        break
a = np.stack(frames)              # n, H, W, 3
n, H, W, _ = a.shape
y0, y1 = H // 10, H * 9 // 10
x0, x1 = W // 10, W * 2 // 3
mean = a.mean(axis=0)
periods = np.arange(20, 40.01, 0.1)
lum = mean[..., 0] * .299 + mean[..., 1] * .587 + mean[..., 2] * .114
prof = lum[y0:y1, x0:x1].mean(axis=1)
sp = spectrum(prof, periods)
pk = periods[int(np.argmax(sp))]
out = dict(file=path, size=[W, H], peak_period=round(float(pk), 2), peak_amp=round(max(sp), 3),
           level=round(float(prof.mean()), 1))
# channels (relative amplitude = % of level)
for i, ch in enumerate('RGB'):
    pr = mean[y0:y1, x0:x1, i].mean(axis=1)
    z = cplx(pr, pk)
    out[f'{ch}_amp'] = round(abs(z), 3); out[f'{ch}_pct'] = round(100 * abs(z) / pr.mean(), 3)
    out[f'{ch}_phase'] = round(float(np.angle(z)), 2)
# per frame phase stability
ph = []
for k in range(n):
    l = a[k, y0:y1, x0:x1].mean(axis=(1, 2))
    z = cplx(l, pk); ph.append((round(abs(z), 2), round(float(np.angle(z)), 2)))
out['per_frame'] = ph
# horizontal bands
bands = []
for xs in range(0, W - 400, 400):
    l = lum[y0:y1, xs:xs + 400].mean(axis=1)
    z = cplx(l, pk); bands.append((xs, round(abs(z), 2), round(float(np.angle(z)), 2), round(float(l.mean()), 1)))
out['bands'] = bands
# 2-row (Nyquist) component in raw rows: even minus odd
eo = lum[y0:y1:2, x0:x1].mean() - lum[y0 + 1:y1:2, x0:x1].mean()
out['even_minus_odd'] = round(float(eo), 3)
# vertical-period scan in finer detail around 7-9 and 13-16
for lo, hi in ((6, 10), (12, 17), (26, 31), (50, 60)):
    ps = np.arange(lo, hi, 0.05)
    s = spectrum(prof, ps)
    out[f'peak_{lo}_{hi}'] = (round(float(ps[int(np.argmax(s))]), 2), round(max(s), 3))
# column profile periodicity (vertical stripes)
cp = lum[y0:y1, :].mean(axis=0)[W // 10:W * 9 // 10]
for lo, hi in ((6, 10), (12, 17), (26, 31)):
    ps = np.arange(lo, hi, 0.05)
    s = spectrum(cp, ps)
    out[f'col_peak_{lo}_{hi}'] = (round(float(ps[int(np.argmax(s))]), 2), round(max(s), 3))
print(json.dumps(out, indent=0))
