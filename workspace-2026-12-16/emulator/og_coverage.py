# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure the visible rectangle of a known synthetic Open Gate input.

python og_coverage.py make C:/Temp/og-input
python og_coverage.py measure C:/Temp/decoded.png

Use the new directory as --frame-video, or its PNG as --frame-image.
Decode a frame without player scaling or overlays. The measurement assumes
axis-aligned crop, independent X/Y resizing and optional solid padding. It
cannot establish where a still came from, verify recording or determine
the active physical sensor area. Even an uncropped fit has finite precision.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from video_source import DEFAULT_HEIGHT, DEFAULT_WIDTH


def _edges(size, axis, seed):
    # Unequal, reproducible run lengths make each axis identifiable after crop.
    key = f'OG1/{axis}/{seed}'.encode('utf-8')
    pos = np.cumsum([12 + b % 19 for b in hashlib.shake_256(key).digest(size // 12 + 1)])
    return pos[pos <= size - 12]


def chart(seed=0):
    """Neutral tones preserve the pattern through either RGGB12 conversion."""
    x = np.searchsorted(_edges(DEFAULT_WIDTH, 'x', seed), np.arange(DEFAULT_WIDTH), side='right') % 2
    y = np.searchsorted(_edges(DEFAULT_HEIGHT, 'y', seed), np.arange(DEFAULT_HEIGHT), side='right') % 2
    return Image.fromarray((62 + 84*x + 84*y[:, None]).astype('uint8'))


def _span(frame, axis):
    # Use variation rather than brightness so both black and white bars work.
    spread = np.std(frame, axis=axis, dtype=np.float32)
    threshold = np.percentile(spread, 80) * .32
    used = np.flatnonzero(spread > threshold)
    if threshold < 2 or len(used) < 160 or used[-1] - used[0] + 1 != len(used):
        raise ValueError('No continuous chart area with enough contrast')
    return int(used[0]), int(used[-1])+1


def _fit(profile, size, axis, seed):
    ref = _edges(size, axis, seed)
    threshold = np.mean(np.percentile(profile, (20, 80)))
    bright = profile > threshold
    indices = np.flatnonzero(np.diff(bright))
    # Interpolate the threshold crossings between output pixel centres.
    hits = indices + .5 + (threshold - profile[indices]) / (profile[indices+1] - profile[indices])
    if not 14 <= len(hits) <= len(ref):
        raise ValueError(f'Insufficient or extra {axis} transitions')
    fits = []
    for start in range(len(ref)-len(hits)+1):
        if bool(start % 2) != bright[0]:
            continue
        source = ref[start:start+len(hits)]
        scale, offset = np.polyfit(source, hits, 1)
        residual = hits - (source * scale + offset)
        if scale <= 0 or np.max(np.abs(residual)) > 1.6:
            continue
        rms = float(np.sqrt(np.mean(residual**2)))
        if rms > .8:
            continue
        # A conservative sampling allowance, not a statistical confidence bound.
        tol = (1.5 + 2*rms) / scale
        lo, hi = -offset/scale, (len(profile)-offset)/scale
        if lo < -tol or hi > size+tol:
            continue
        if start and ref[start-1] > lo+tol:
            continue
        if start+len(hits) < len(ref) and ref[start+len(hits)] < hi-tol:
            continue
        lo, hi = max(lo, 0.), min(hi, size)
        fraction = (hi-lo)/size
        fits.append((dict(source_edges_px=[round(float(lo), 3), round(float(hi), 3)],
                          edge_tolerance_px=round(float(tol), 3),
                          transitions=len(hits), rms_output_px=round(rms, 4),
                          visible_percent=round(float(100*fraction), 4),
                          uncropped_consistent=bool(lo <= tol and hi >= size-tol)),
                     fraction, 2*tol/size, scale, offset))
    if len(fits) != 1:
        raise ValueError(f'No unique {axis} match to the reference chart')
    return fits[0]


def measure(image, seed=0):
    """Return chart-space geometry or raise ValueError for an unreliable fit."""
    pixels = np.asarray(image.convert('L'))
    left, right = _span(pixels, 0)
    top, bottom = _span(pixels, 1)
    content = pixels[top:bottom, left:right]
    x, fx, dx, sx, ox = _fit(content.mean(axis=0), DEFAULT_WIDTH, 'x', seed)
    y, fy, dy, sy, oy = _fit(content.mean(axis=1), DEFAULT_HEIGHT, 'y', seed)

    # Check the fitted pattern in 2D. Matching row/column averages alone can
    # miss local damage. Sample stripe interiors, away from interpolation.
    def interiors(length, size, axis, scale, offset):
        boundaries = _edges(size, axis, seed) * scale + offset
        centres = (boundaries[1:] + boundaries[:-1]) / 2
        good = (centres >= 1) & (centres < length-1)
        return centres[good].astype(int), (np.flatnonzero(good)+1) % 2

    xs, xb = interiors(content.shape[1], DEFAULT_WIDTH, 'x', sx, ox)
    ys, yb = interiors(content.shape[0], DEFAULT_HEIGHT, 'y', sy, oy)
    samples = content[np.ix_(ys, xs)]
    levels = xb + yb[:, None]
    tones = np.array([np.median(samples[levels == i]) for i in range(3)])
    if np.min(np.diff(tones)) < 10 or np.mean(np.abs(samples - tones[levels]) > 24) > .025:
        raise ValueError('Interior pattern is inconsistent with the chart')

    return dict(chart='OG1', seed=seed, source_size=[DEFAULT_WIDTH, DEFAULT_HEIGHT],
                output_size=list(image.size), content_box=[left, top, right, bottom],
                x=x, y=y, visible_area_percent=round(float(100*fx*fy), 4),
                area_range_percent=[round(float(100*max(0, fx-dx)*max(0, fy-dy)), 4),
                                    round(float(100*min(1, fx+dx)*min(1, fy+dy)), 4)],
                uncropped_consistent=x['uncropped_consistent'] and y['uncropped_consistent'],
                scope='Synthetic chart geometry in one image. A host preview can also match.',
                recording_verified=False, physical_sensor_verified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('make', 'measure'))
    parser.add_argument('path', type=Path, help='New input folder or decoded frame image')
    parser.add_argument('--seed', type=int, default=0, help='Same identifier for both commands')
    args = parser.parse_args()
    if args.action == 'make':
        args.path.mkdir(parents=True, exist_ok=False)
        path = args.path / 'OG1.png'
        chart(args.seed).save(path)
        report = dict(input_folder=str(args.path.resolve()), chart=str(path.resolve()),
                      sha256=hashlib.sha256(path.read_bytes()).hexdigest(), seed=args.seed)
    else:
        try:
            with Image.open(args.path) as frame:
                report = measure(frame, args.seed)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        report['image_sha256'] = hashlib.sha256(args.path.read_bytes()).hexdigest()
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
