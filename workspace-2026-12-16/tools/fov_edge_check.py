"""FOV registration of a 4K clip against an FHD clip of the same static scene + right-edge colour."""
import json, sys
import av
import numpy as np


def frame(path, idx=12, fmt='rgb24'):
    c = av.open(path)
    for i, f in enumerate(c.decode(video=0)):
        if i == idx:
            return f.to_ndarray(format=fmt).astype(np.float64)


def resize(img, s):
    h, w = img.shape
    nh, nw = int(h*s), int(w*s)
    ys = (np.arange(nh)+0.5)/s-0.5; xs = (np.arange(nw)+0.5)/s-0.5
    # box-ish: blur then bilinear sample
    k = max(1, int(round(1/s)))
    if k > 1:
        ker = np.ones(k)/k
        img = np.apply_along_axis(lambda r: np.convolve(r, ker, 'same'), 1, img)
        img = np.apply_along_axis(lambda r: np.convolve(r, ker, 'same'), 0, img)
    y0 = np.clip(np.floor(ys).astype(int), 0, h-2); x0 = np.clip(np.floor(xs).astype(int), 0, w-2)
    fy = (ys-y0)[:, None]; fx = (xs-x0)[None, :]
    a = img[y0][:, x0]; b = img[y0][:, x0+1]; c = img[y0+1][:, x0]; d = img[y0+1][:, x0+1]
    return a*(1-fy)*(1-fx)+b*(1-fy)*fx+c*fy*(1-fx)+d*fy*fx


def edges(g):
    gx = np.zeros_like(g); gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:]-g[:, :-2]; gy[1:-1] = g[2:]-g[:-2]
    return np.hypot(gx, gy)


def best_shift(big, small):
    """Normalised cross-correlation via FFT: position of small inside big."""
    H, W = big.shape; h, w = small.shape
    if h > H or w > W:
        return None
    s = (small-small.mean())/ (small.std()+1e-9)
    F = np.fft.rfft2(big, s=(H, W)); G = np.fft.rfft2(s[::-1, ::-1], s=(H, W))
    num = np.fft.irfft2(F*G, s=(H, W))[h-1:, w-1:]
    c1 = np.cumsum(np.cumsum(np.pad(big, ((1, 0), (1, 0))), 0), 1)
    c2 = np.cumsum(np.cumsum(np.pad(big**2, ((1, 0), (1, 0))), 0), 1)
    def box(c):
        return c[h:, w:]-c[:-h, w:]-c[h:, :-w]+c[:-h, :-w]
    n = h*w; mu = box(c1)/n; var = np.maximum(box(c2)/n-mu**2, 1e-9)
    ncc = num/(n*np.sqrt(var))
    k = np.unravel_index(np.argmax(ncc), ncc.shape)
    return float(ncc[k]), int(k[0]), int(k[1])


def main(k4, fhd):
    A = frame(k4); B = frame(fhd)
    ga = A.mean(2); gb = B.mean(2)
    eb = edges(gb)
    best = None
    for s in np.arange(0.50, 0.70, 0.004):
        sm = edges(resize(ga, s))
        # FHD is inside 4K horizontally? test both: 4K patch inside FHD and FHD inside 4K
        if sm.shape[0] <= eb.shape[0] and sm.shape[1] <= eb.shape[1]:
            r = best_shift(eb, sm); mode = '4k_in_fhd'
        else:
            # crop centre of FHD and look for it in scaled 4K
            ch, cw = min(eb.shape[0], sm.shape[0])-40, min(eb.shape[1], sm.shape[1])-40
            y0 = (eb.shape[0]-ch)//2; x0 = (eb.shape[1]-cw)//2
            r = best_shift(sm, eb[y0:y0+ch, x0:x0+cw]); mode = 'fhd_crop_in_4k'
            if r: r = (r[0], r[1]-y0, r[2]-x0)   # offset of FHD origin inside scaled 4K
        if r and (best is None or r[0] > best[0]):
            best = (r[0], float(s), r[1], r[2], mode)
    ncc, s, dy, dx, mode = best
    # 4K frame in FHD pixel units: position of 4K origin relative to FHD origin = -(dy,dx) in fhd_crop_in_4k mode
    h4, w4 = 2160*s, 3248*s
    if mode == 'fhd_crop_in_4k':
        top, left = -dy, -dx
    else:
        top, left = dy, dx
    res = dict(ncc=round(ncc, 4), scale_4k_to_fhd=round(s, 4), mode=mode,
               k4_in_fhd_px=dict(left=round(left, 1), top=round(top, 1), right=round(left+w4, 1), bottom=round(top+h4, 1),
                                 width=round(w4, 1), height=round(h4, 1)),
               ratio_w=round(w4/1920, 4), ratio_h=round(h4/1080, 4))
    # right-edge colour: last 70 columns vs columns 2000..2900, middle rows
    rows = slice(200, 1960)
    edge = A[rows, -70:].reshape(-1, 3).mean(0); ref = A[rows, 2000:2900].reshape(-1, 3).mean(0)
    cols = A[rows].mean(0)  # per-column RGB
    chroma = cols - cols.mean(1, keepdims=True)
    res['right_edge_rgb'] = [round(x, 1) for x in edge]; res['ref_rgb'] = [round(x, 1) for x in ref]
    res['chroma_last70_minus_ref'] = [round(x, 2) for x in (edge-edge.mean())-(ref-ref.mean())]
    res['chroma_last10'] = [[round(x, 1) for x in c] for c in chroma[-10:]]
    print(json.dumps(res, indent=1))


main(*sys.argv[1:3])
