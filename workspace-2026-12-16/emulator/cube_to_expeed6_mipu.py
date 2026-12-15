# SPDX-License-Identifier: GPL-2.0-or-later
"""Fit any 3D .cube LUT (e.g. TIMESTICKING/LUT-Replica-Lab Hasselblad HNCS) into
Nikon Z50 / EXPEED 6 MIPU multibit hardware registers (0x20380000):

  1. 3x3 CMAT_0..8 (0x20380B00, 13-bit signed Q10 = 1/1024) in 15-bit linear RGB
  2. 3x205 TONE_LUT_R/G/B (0x20383900/3C40/3F80) on EXPEED 6 piecewise-log 15-bit knots
  3. 3x3 RGB2YCC_MAT_0..8 (0x20380B64, 12-bit signed Q9 = 1/512)
  4. 257-knot Y2Y_GAIN & Y2C_GAIN (0x20385134/5544, Q12 = 1/4096)

Exports a 3,386-byte .mipulut preset (vs 64 MiB .YF4!) usable directly in QEMU
(Z50_MIPU_LUT_MODEL=1 Z50_MIPU_LUT_FILE=...) and optionally as a C header for
in-camera LUTLAB v29 (0% CPU, 15-bit linear pipeline before 8-bit quantization).
"""
import argparse
import json
import struct
from pathlib import Path
import numpy as np


SEG_N = (8, 4, 4, 12, 8, 24, 16, 16, 112)
BT709_YCC_Q9 = np.array([109, 366, 37, -59, -197, 256, 256, -233, -23], dtype=np.int16)
BT709_YCC_F = BT709_YCC_Q9.reshape(3, 3).astype(np.float64) / 512.0
BT709_INV_F = np.array([
    [1.0,  0.0,     1.5748],
    [1.0, -0.1873, -0.4681],
    [1.0,  1.8556,  0.0],
], dtype=np.float64)


def expeed6_tone_knots():
    """Exact 205-knot 15-bit linear grid from EXPEED 6 MIPU (0..32768)."""
    x = [0]
    for s, count in enumerate(SEG_N):
        step = 1 << s
        for _ in range(count):
            x.append(x[-1] + step)
    return np.array(x[:205], dtype=np.float64)


def srgb_to_linear(v):
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(v):
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.0031308, 12.92 * v, 1.055 * (v ** (1.0 / 2.4)) - 0.055)


def load_cube(path):
    """Parse standard Adobe/Resolve 3D .cube file -> (size, title, table[R,G,B,3])."""
    title = Path(path).stem
    size = None
    rows = []
    with open(path, 'r', encoding='utf-8', errors='replace') as fh:
        for line in fh:
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            if s.startswith('TITLE'):
                title = s.split(None, 1)[1].strip().strip('"')
            elif s.startswith('LUT_3D_SIZE'):
                size = int(s.split()[1])
            elif s.startswith(('DOMAIN_MIN', 'DOMAIN_MAX', 'LUT_1D_SIZE')):
                continue
            else:
                parts = s.split()
                if len(parts) == 3:
                    rows.append((float(parts[0]), float(parts[1]), float(parts[2])))
    if size is None or len(rows) != size ** 3:
        raise ValueError(f'Invalid 3D .cube: size={size}, rows={len(rows)}')
    # Standard .cube order: R fastest, then G, then B -> reshape (B, G, R, 3) then transpose to (R, G, B, 3)
    arr = np.array(rows, dtype=np.float64).reshape(size, size, size, 3).transpose(2, 1, 0, 3)
    return size, title, arr


def eval_cube_trilinear(cube, rgb):
    """Evaluate 3D cube[R,G,B,3] on Nx3 sRGB samples in [0, 1]."""
    n = cube.shape[0]
    p = np.clip(rgb, 0.0, 1.0) * (n - 1)
    i0 = np.floor(p).astype(np.int32)
    i1 = np.minimum(i0 + 1, n - 1)
    f = p - i0
    rx, gx, bx = f[:, 0:1], f[:, 1:2], f[:, 2:3]
    c000 = cube[i0[:, 0], i0[:, 1], i0[:, 2]]
    c100 = cube[i1[:, 0], i0[:, 1], i0[:, 2]]
    c010 = cube[i0[:, 0], i1[:, 1], i0[:, 2]]
    c110 = cube[i1[:, 0], i1[:, 1], i0[:, 2]]
    c001 = cube[i0[:, 0], i0[:, 1], i1[:, 2]]
    c101 = cube[i1[:, 0], i0[:, 1], i1[:, 2]]
    c011 = cube[i0[:, 0], i1[:, 1], i1[:, 2]]
    c111 = cube[i1[:, 0], i1[:, 1], i1[:, 2]]
    c00 = c000 * (1 - rx) + c100 * rx
    c10 = c010 * (1 - rx) + c110 * rx
    c01 = c001 * (1 - rx) + c101 * rx
    c11 = c011 * (1 - rx) + c111 * rx
    c0 = c00 * (1 - gx) + c10 * gx
    c1 = c01 * (1 - gx) + c11 * gx
    return c0 * (1 - bx) + c1 * bx


def srgb_to_lab(rgb):
    """Approximate sRGB -> CIE Lab (D65) for Delta-E reporting."""
    lin = srgb_to_linear(rgb)
    M = np.array([
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ])
    xyz = lin @ M.T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    eps = 216.0 / 24389.0
    kap = 24389.0 / 27.0
    f = np.where(xyz > eps, np.cbrt(np.maximum(xyz, 0.0)), (kap * xyz + 16.0) / 116.0)
    L = 116.0 * f[:, 1] - 16.0
    a = 500.0 * (f[:, 0] - f[:, 1])
    b = 200.0 * (f[:, 1] - f[:, 2])
    return np.stack([L, a, b], axis=-1)


def apply_mipu_numpy(lin_rgb, cmat_q10, tone_u16, y2y_q12, y2c_q12, knots,
                     hsl_hue=None, hsl_sat=None, hsl_lum=None, tone_max=4095.0):
    """Exact NumPy replica of nikon-z50-mipu-lut.h 15-bit linear + 36-sector HSL pipeline."""
    cmat = cmat_q10.reshape(3, 3).astype(np.float64) / 1024.0
    rgb15 = (lin_rgb @ cmat.T) * 32768.0
    tr = np.interp(rgb15[:, 0], knots, tone_u16[0]) / tone_max
    tg = np.interp(rgb15[:, 1], knots, tone_u16[1]) / tone_max
    tb = np.interp(rgb15[:, 2], knots, tone_u16[2]) / tone_max
    t_rgb = np.stack([tr, tg, tb], axis=-1)
    ycc = t_rgb @ BT709_YCC_F.T
    y = ycc[:, 0]
    y_grid = np.linspace(0.0, 1.0, 257)
    gy = np.interp(np.clip(y, 0.0, 1.0), y_grid, y2y_q12 / 4096.0)
    gc = np.interp(np.clip(y, 0.0, 1.0), y_grid, y2c_q12 / 4096.0)
    y = y * gy
    cb = ycc[:, 1] * gc
    cr = ycc[:, 2] * gc
    if hsl_hue is not None:
        c_mag = np.hypot(cb, cr)
        ang = np.mod(np.arctan2(cr, cb), 2.0 * np.pi)
        pos = ang * (36.0 / (2.0 * np.pi))
        s0 = np.floor(pos).astype(np.int32) % 36
        s1 = (s0 + 1) % 36
        frac = pos - np.floor(pos)
        dh = ((hsl_hue[s0] * (1.0 - frac) + hsl_hue[s1] * frac) - 128.0) * (np.pi / 6.0 / 127.0)
        ds = 1.0 + ((hsl_sat[s0] * (1.0 - frac) + hsl_sat[s1] * frac) - 128.0) / 128.0
        dl = 1.0 + ((hsl_lum[s0] * (1.0 - frac) + hsl_lum[s1] * frac) - 128.0) * (0.35 / 128.0)
        cs, sn = np.cos(dh), np.sin(dh)
        ncb = (cb * cs - cr * sn) * ds
        ncr = (cb * sn + cr * cs) * ds
        cw = np.clip(c_mag / 0.15, 0.0, 1.0)
        mask = c_mag > 1e-4
        y = np.where(mask, y * (1.0 + (dl - 1.0) * cw), y)
        cb = np.where(mask, ncb, cb)
        cr = np.where(mask, ncr, cr)
    ycc_out = np.stack([y, cb, cr], axis=-1)
    return np.clip(ycc_out @ BT709_INV_F.T, 0.0, 1.0)


def fit_cube_to_expeed6_mipu(cube_path):
    size, title, cube = load_cube(cube_path)
    knots = expeed6_tone_knots()
    lin_knots = knots / 32768.0
    srgb_knots = linear_to_srgb(lin_knots)

    # Dense 17^3 training grid across full sRGB gamut
    g = np.linspace(0.0, 1.0, 17)
    rr, gg, bb = np.meshgrid(g, g, g, indexing='ij')
    srgb_in = np.stack([rr.ravel(), gg.ravel(), bb.ravel()], axis=-1)
    lin_in = srgb_to_linear(srgb_in)
    srgb_target = np.clip(eval_cube_trilinear(cube, srgb_in), 0.0, 1.0)

    # 1. Exact neutral-axis 3x205 15-bit TONE_LUT_R/G/B (guarantees exact gray balance & tone curve)
    neutral_in = np.stack([srgb_knots, srgb_knots, srgb_knots], axis=-1)
    neutral_out = np.clip(eval_cube_trilinear(cube, neutral_in), 0.0, 1.0)
    tone_f = np.maximum.accumulate(neutral_out, axis=0)  # (205, 3)
    tone_u16 = np.rint(tone_f.T * 4095.0).clip(0, 4095).astype(np.uint16)

    y2y_flat = np.full(257, 4096, dtype=np.uint16)
    y2c_flat = np.full(257, 4096, dtype=np.uint16)

    # 2. Direct damped Gauss-Newton on 3x3 CMAT directly minimizing sRGB output MSE!
    #    Guarantees monotone improvement over identity!
    cmat = np.eye(3, dtype=np.float64)
    def eval_cmat(cm):
        rgb15 = np.clip((lin_in @ cm.T) * 32768.0, 0.0, knots[-1])
        return np.stack([
            np.interp(rgb15[:, 0], knots, tone_f[:, 0]),
            np.interp(rgb15[:, 1], knots, tone_f[:, 1]),
            np.interp(rgb15[:, 2], knots, tone_f[:, 2]),
        ], axis=-1)

    for _ in range(12):
        pred = eval_cmat(cmat)
        res = (srgb_target - pred).reshape(-1)
        mse = float(np.mean(res * res))
        J = np.empty((res.size, 9), dtype=np.float64)
        eps = 1e-3
        for k in range(9):
            cm_p = cmat.copy()
            cm_p.ravel()[k] += eps
            J[:, k] = ((eval_cmat(cm_p) - pred) / eps).reshape(-1)
        step = np.linalg.solve(J.T @ J + 1e-1 * np.eye(9), J.T @ res)
        improved = False
        for alpha in (1.0, 0.5, 0.25, 0.1):
            cand = cmat + alpha * step.reshape(3, 3)
            p_cand = eval_cmat(cand)
            if float(np.mean((srgb_target - p_cand) ** 2)) < mse:
                cmat = cand
                improved = True
                break
        if not improved:
            break

    cmat_q10 = np.clip(np.rint(cmat * 1024.0), -4096, 4095).astype(np.int16).ravel()

    # 3. Fit 257-knot Y2Y_GAIN and Y2C_GAIN (Q12 = 1/4096) in YCbCr space, keeping only if MSE improves
    pred0 = apply_mipu_numpy(lin_in, cmat_q10, tone_u16, y2y_flat, y2c_flat, knots)
    mse0 = float(np.mean((pred0 - srgb_target) ** 2))
    ycc_pred = pred0 @ BT709_YCC_F.T
    ycc_tgt = srgb_target @ BT709_YCC_F.T

    anchors = np.linspace(0.0, 1.0, 17)
    gy_a = np.ones(17, dtype=np.float64)
    gc_a = np.ones(17, dtype=np.float64)
    yp, yt = ycc_pred[:, 0], ycc_tgt[:, 0]
    cp = np.hypot(ycc_pred[:, 1], ycc_pred[:, 2])
    for idx, yc in enumerate(anchors):
        mask = np.abs(yp - yc) < 0.06
        if mask.sum() > 15 and yc > 0.05:
            num_y = float(np.sum(yp[mask] * yt[mask]))
            den_y = float(np.sum(yp[mask] * yp[mask])) + 1e-6
            gy_a[idx] = np.clip(num_y / den_y, 0.85, 1.15)
            cmask = mask & (cp > 0.05)
            if cmask.sum() > 10:
                dot_c = float(np.sum(ycc_pred[cmask, 1] * ycc_tgt[cmask, 1] +
                                     ycc_pred[cmask, 2] * ycc_tgt[cmask, 2]))
                den_c = float(np.sum(ycc_pred[cmask, 1] ** 2 + ycc_pred[cmask, 2] ** 2)) + 1e-6
                gc_a[idx] = np.clip(dot_c / den_c, 0.65, 1.40)
    y_grid = np.linspace(0.0, 1.0, 257)
    y2y_q12 = np.rint(np.interp(y_grid, anchors, gy_a) * 4096.0).clip(0, 16383).astype(np.uint16)
    y2c_q12 = np.rint(np.interp(y_grid, anchors, gc_a) * 4096.0).clip(0, 16383).astype(np.uint16)

    pred_gain = apply_mipu_numpy(lin_in, cmat_q10, tone_u16, y2y_q12, y2c_q12, knots)
    if float(np.mean((pred_gain - srgb_target) ** 2)) < mse0:
        pred = pred_gain
    else:
        y2y_q12 = y2y_flat
        y2c_q12 = y2c_flat
        pred = pred0

    # 3b. Fit 36-sector (10-deg) EXPEED 6 HSL table (0x20381F90) directly in Cb/Cr polar coordinates!
    ycc_p = pred @ BT709_YCC_F.T
    ycc_t = srgb_target @ BT709_YCC_F.T
    ang_p = np.mod(np.arctan2(ycc_p[:, 2], ycc_p[:, 1]), 2.0 * np.pi)
    ang_t = np.mod(np.arctan2(ycc_t[:, 2], ycc_t[:, 1]), 2.0 * np.pi)
    mag_p = np.hypot(ycc_p[:, 1], ycc_p[:, 2])
    mag_t = np.hypot(ycc_t[:, 1], ycc_t[:, 2])
    hsl_h = np.full(36, 128.0)
    hsl_s = np.full(36, 128.0)
    hsl_l = np.full(36, 128.0)
    for sec in range(36):
        center = (sec + 0.5) * (2.0 * np.pi / 36.0)
        d = np.abs(np.arctan2(np.sin(ang_p - center), np.cos(ang_p - center)))
        m = (d < (2.0 * np.pi / 24.0)) & (mag_p > 0.06) & (ycc_p[:, 0] > 0.05) & (ycc_p[:, 0] < 0.95)
        if m.sum() >= 6:
            w_s = mag_p[m] ** 2
            dh = np.arctan2(np.sin(ang_t[m] - ang_p[m]), np.cos(ang_t[m] - ang_p[m]))
            mean_dh = float(np.sum(dh * w_s) / np.sum(w_s))
            sat_ratio = float(np.sum(mag_p[m] * mag_t[m]) / (np.sum(mag_p[m] ** 2) + 1e-6))
            lum_ratio = float(np.sum(ycc_p[m, 0] * ycc_t[m, 0]) / (np.sum(ycc_p[m, 0] ** 2) + 1e-6))
            hsl_h[sec] = np.clip(128.0 + mean_dh * (127.0 / (np.pi / 6.0)), 1.0, 255.0)
            hsl_s[sec] = np.clip(128.0 + (sat_ratio - 1.0) * 128.0, 16.0, 255.0)
            hsl_l[sec] = np.clip(128.0 + (lum_ratio - 1.0) * (128.0 / 0.35), 16.0, 255.0)
    # Circular 3-tap smoothing so sector transitions stay band-free
    def smooth_circ(a):
        return 0.25 * np.roll(a, -1) + 0.5 * a + 0.25 * np.roll(a, 1)
    hsl_hue = np.rint(smooth_circ(hsl_h)).clip(1, 255).astype(np.uint8)
    hsl_sat = np.rint(smooth_circ(hsl_s)).clip(1, 255).astype(np.uint8)
    hsl_lum = np.rint(smooth_circ(hsl_l)).clip(1, 255).astype(np.uint8)

    pred_hsl = apply_mipu_numpy(lin_in, cmat_q10, tone_u16, y2y_q12, y2c_q12, knots,
                                hsl_hue, hsl_sat, hsl_lum)
    if float(np.mean((pred_hsl - srgb_target) ** 2)) < float(np.mean((pred - srgb_target) ** 2)):
        pred = pred_hsl
    else:
        hsl_hue = np.full(36, 128, dtype=np.uint8)
        hsl_sat = np.full(36, 128, dtype=np.uint8)
        hsl_lum = np.full(36, 128, dtype=np.uint8)

    # 4. Evaluate accuracy vs full 3D .cube on 17^3 gamut
    err_rgb = np.sqrt(np.mean((pred - srgb_target) ** 2))
    psnr = -20.0 * np.log10(max(err_rgb, 1e-9))
    de = np.linalg.norm(srgb_to_lab(pred) - srgb_to_lab(srgb_target), axis=-1)
    de_raw = np.linalg.norm(srgb_to_lab(srgb_in) - srgb_to_lab(srgb_target), axis=-1)

    return {
        'title': title,
        'cube_size': size,
        'cmat_q10': cmat_q10,
        'ycc_q9': BT709_YCC_Q9,
        'tone_u16': tone_u16,
        'y2y_q12': y2y_q12,
        'y2c_q12': y2c_q12,
        'hsl_hue': hsl_hue,
        'hsl_sat': hsl_sat,
        'hsl_lum': hsl_lum,
        'metrics': {
            'rgb_rmse': round(float(err_rgb), 5),
            'psnr_db': round(float(psnr), 2),
            'delta_e76_mean': round(float(np.mean(de)), 2),
            'delta_e76_p95': round(float(np.percentile(de, 95)), 2),
            'raw_vs_cube_delta_e76_mean': round(float(np.mean(de_raw)), 2),
        },
    }


def write_mipulut(fit, out_path):
    name_bytes = fit['title'].encode('ascii', 'replace')[:47].ljust(48, b'\0')
    blob = bytearray()
    blob += b'Z50MLUT1'
    blob += name_bytes
    blob += struct.pack('<IHH', 4095, 256, 0)
    blob += fit['cmat_q10'].astype('<i2').tobytes()
    blob += fit['ycc_q9'].astype('<i2').tobytes()
    blob += fit['tone_u16'].astype('<u2').tobytes()
    blob += fit['y2y_q12'].astype('<u2').tobytes()
    blob += fit['y2y_q12'].astype('<u2').tobytes()
    blob += fit['y2c_q12'].astype('<u2').tobytes()
    blob += fit['y2c_q12'].astype('<u2').tobytes()
    blob += fit['hsl_hue'].astype(np.uint8).tobytes()
    blob += fit['hsl_sat'].astype(np.uint8).tobytes()
    blob += fit['hsl_lum'].astype(np.uint8).tobytes()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_bytes(bytes(blob))
    return len(blob)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cube', type=Path, help='Input 3D .cube LUT file')
    p.add_argument('--out', type=Path, required=True, help='Output .mipulut binary (3386 bytes)')
    args = p.parse_args()
    fit = fit_cube_to_expeed6_mipu(args.cube)
    nbytes = write_mipulut(fit, args.out)
    print(json.dumps({
        'title': fit['title'],
        'cube_size': fit['cube_size'],
        'output': str(args.out),
        'output_bytes': nbytes,
        'cmat_q10': fit['cmat_q10'].tolist(),
        'metrics': fit['metrics'],
    }, indent=2))


if __name__ == '__main__':
    main()
