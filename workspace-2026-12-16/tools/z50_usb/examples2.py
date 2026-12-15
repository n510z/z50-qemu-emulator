"""Visualise the static ~28-row grid: horizontally smoothed residue and band-passed row profile."""
import sys
from pathlib import Path
import av
import numpy as np
from PIL import Image, ImageDraw

src, out, tag = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
c = av.open(str(src))
acc, k = None, 0
for f in c.decode(c.streams.video[0]):
    x = f.to_ndarray(format='gray').astype(np.float64)
    acc = x if acc is None else acc + x
    k += 1
    if k == 60:
        break
g = acc / k
H, W = g.shape


def box_h(img, n):
    cs = np.pad(np.pad(img, ((0, 0), (n // 2, n // 2)), mode='edge').cumsum(1), ((0, 0), (1, 0)))
    return (cs[:, n:] - cs[:, :-n]) / n


def box_v(img, n):
    return box_h(img.T, n).T


sm = box_h(g, 201)                         # texture averaged along rows
trend = box_v(sm, 81)                      # slow vertical scene trend
res = (sm - trend) / np.maximum(trend, 1) * 100   # percent of level
FV = np.fft.rfft(res, axis=0); frv = np.fft.rfftfreq(H)
FV[(frv < 1 / 40) | (frv > 1 / 20), :] = 0
resbp = np.fft.irfft(FV, H, axis=0)
img = np.clip(128 + resbp * 60, 0, 255).astype(np.uint8)   # 1 % = 60 grey levels, band 20..40 rows
Image.fromarray(img[60:-60:2, ::2]).save(out / f'{tag}-grid-visible-half.png')
first = np.clip(g, 0, 255).astype(np.uint8)
Image.fromarray(first[300:1000, 900:1900]).save(out / f'{tag}-frame-crop-1to1-gray.png')
# band-passed row profile (periods 20..40 rows) in the centre
p = res[:, W // 10:W * 2 // 3].mean(axis=1)
F = np.fft.rfft(p * np.hanning(H)); fr = np.fft.rfftfreq(H)
F[(fr < 1 / 40) | (fr > 1 / 20)] = 0
bp = np.fft.irfft(F, H)
pl = Image.new('RGB', (1200, 320), 'white'); d = ImageDraw.Draw(pl)
seg = bp[400:1000]
for i in range(len(seg) - 1):
    d.line([(i * 2, 160 - seg[i] * 80), ((i + 1) * 2, 160 - seg[i + 1] * 80)], fill=(200, 0, 0), width=2)
for yy, lab in ((80, '+1%'), (160, '0'), (240, '-1%')):
    d.line([(0, yy), (1200, yy)], fill=(200, 200, 200)); d.text((2, yy - 12), lab, fill='black')
d.text((60, 5), f'{tag}: brightness of rows 400-1000 (band 20-40 rows), 1 px = 0.5 row; period ~27.9 rows', fill='black')
pl.save(out / f'{tag}-grid-profile.png')
print('ok', round(float(np.std(bp[200:-200])), 3))
