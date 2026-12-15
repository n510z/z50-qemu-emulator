"""LV frame during recording: periodicity of the garbage band rows vs the picture rows."""
import json
import sys
import numpy as np
from PIL import Image

im = np.asarray(Image.open(sys.argv[1]).convert('RGB')).astype(float)
H, W, _ = im.shape
g = im.mean(axis=2)
col = g.mean(axis=0)
edge = int(np.argmax(np.abs(np.diff(col[W // 2:])))) + W // 2 + 1


def spec(r, lo, hi):
    r = r - np.convolve(np.pad(r, 10, mode='edge'), np.ones(21) / 21, 'valid')
    t = np.arange(len(r)); w = np.hanning(len(r))
    ps = np.arange(lo, hi, 0.02)
    a = [abs((r * w * np.exp(-2j * np.pi * t / p)).sum()) * 2 / w.sum() for p in ps]
    i = int(np.argmax(a))
    return round(float(ps[i]), 2), round(a[i], 3)


band = g[:, edge + 3:W - 2].mean(axis=1)
pic = g[:, W // 10:edge - 20].mean(axis=1)
# expected LV period for 28.9 T2 rows: LV rows = 2240/H T2 rows each
lvrow = 2240 / H
out = dict(size=[W, H], band_start=edge, lv_row_in_t2_rows=round(lvrow, 3),
           expected_lv_period=round(28.91 / lvrow, 2),
           band_mean=round(float(band.mean()), 1), band_std=round(float(band.std()), 2),
           band_peak_3_12=spec(band, 3, 12), pic_peak_3_12=spec(pic, 3, 12),
           band_rows_corr_with_pic=round(float(np.corrcoef(band - band.mean(), pic - pic.mean())[0, 1]), 3))
# band texture tilt: column-wise cross-correlation shift between left/right halves of the band
bl, br = g[:, edge + 3:edge + 3 + (W - edge) // 2].mean(axis=1), g[:, edge + 3 + (W - edge) // 2:W - 2].mean(axis=1)
xc = [float(np.corrcoef(np.roll(bl, s), br)[0, 1]) for s in range(-6, 7)]
out['band_left_right_shift'] = int(np.argmax(xc)) - 6
print(json.dumps(out))
