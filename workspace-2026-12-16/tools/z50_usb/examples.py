"""Example images of the ~28-row grid: plain crop, enhanced residue, row profile plot."""
import sys
from pathlib import Path
import av
import numpy as np
from PIL import Image, ImageDraw

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
tag = sys.argv[3]
c = av.open(str(src))
acc, k, first = None, 0, None
for f in c.decode(c.streams.video[0]):
    rgb = f.to_ndarray(format='rgb24')
    if first is None:
        first = rgb
    x = rgb.astype(np.float64)
    acc = x if acc is None else acc + x
    k += 1
    if k == 60:
        break
a = acc / k
H, W, _ = a.shape
y0, x0, h, w = 300, 900, 700, 1000
Image.fromarray(first[y0:y0 + h, x0:x0 + w]).save(out / f'{tag}-crop-1to1.png')
g = a.mean(axis=2)
# residue relative to a 31x31 box blur, scaled x25 around mid-grey
pad = np.pad(g, 15, mode='edge'); cs = np.pad(pad.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
blur = (cs[31:, 31:] - cs[:-31, 31:] - cs[31:, :-31] + cs[:-31, :-31]) / 961
res = (g - blur) / np.maximum(blur, 1)
enh = np.clip(128 + res * 128 * 25 / 4, 0, 255).astype(np.uint8)
Image.fromarray(enh[::2, ::2]).save(out / f'{tag}-residue-x25-half.png')
Image.fromarray(enh[y0:y0 + h, x0:x0 + w]).save(out / f'{tag}-residue-x25-crop.png')
# row profile plot of the residue (percent of level)
prof = res[:, W // 10:W * 2 // 3].mean(axis=1) * 100
img = Image.new('RGB', (1200, 300), 'white'); d = ImageDraw.Draw(img)
seg = prof[400:1000]
for i in range(len(seg) - 1):
    yA = 150 - seg[i] * 60; yB = 150 - seg[i + 1] * 60
    d.line([(i * 2, yA), ((i + 1) * 2, yB)], fill='black')
d.line([(0, 150), (1200, 150)], fill=(180, 180, 180))
d.text((5, 5), f'{tag}: row profile of residue, rows 400..1000, 1 px = 0.5 row, +-1% = +-60 px', fill='black')
img.save(out / f'{tag}-row-profile.png')
print('ok', tag, src.name)
