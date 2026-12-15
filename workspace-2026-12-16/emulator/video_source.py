# SPDX-License-Identifier: GPL-2.0-or-later
"""Build multi-frame RGGB12 Bayer sequences (.z50vid) for QEMU's Z50_FRAME_VIDEO input.

Supports:
  1. Video files (.mp4/.mov/.mkv/.avi) via ffmpeg on PATH (decoded to RGB24 frames)
  2. Directories of images (.png/.jpg/.jpeg/.bmp) via Pillow
  3. Built-in 'synthetic' Open Gate 3:2 / 16:9 animated calibration chart (no ffmpeg needed)

Binary format (.z50vid, little-endian):
  32-byte header: b'Z50V', width, height, stride, nframes, fps_num, fps_den, flags
  followed by nframes x (height * stride) bytes of LE16 12-bit RGGB Bayer samples.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile

DEFAULT_WIDTH = 1400   # 5600 / 4 — preserves exact 3:2 Open Gate aspect & RGGB phase
DEFAULT_HEIGHT = 932   # 3728 / 4


def _rgb_to_rggb12(rgb_bytes, width, height, linearize=True):
    """Pack an RGB24 buffer (width x height x 3) into LE16 12-bit RGGB Bayer."""
    import numpy as np
    pixels = np.frombuffer(rgb_bytes, dtype=np.uint8).reshape((height, width, 3))
    lut = (np.arange(256, dtype=np.uint32) * 4095 + 127) // 255
    if linearize:
        encoded = np.arange(256, dtype=np.float64) / 255.0
        linear = np.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)
        lut = np.rint(4095.0 * linear).astype(np.uint16)
    else:
        lut = lut.astype(np.uint16)
    rows = np.zeros((height, width), dtype='<u2')
    rows[0::2, 0::2] = lut[pixels[0::2, 0::2, 0]]  # R
    rows[0::2, 1::2] = lut[pixels[0::2, 1::2, 1]]  # Gr
    rows[1::2, 0::2] = lut[pixels[1::2, 0::2, 1]]  # Gb
    rows[1::2, 1::2] = lut[pixels[1::2, 1::2, 2]]  # B
    return rows.tobytes()


def build_synthetic_video(out_path, width=DEFAULT_WIDTH, height=DEFAULT_HEIGHT,
                          nframes=30, fps_num=30000, fps_den=1001, linearize=True):
    """Generate an animated 3:2 Open Gate vs 16:9 test chart without ffmpeg."""
    import numpy as np
    width &= ~1
    height &= ~1
    stride = width * 2
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # 16:9 crop bounds inside 3:2 frame (top/bottom 12.5% bands show Open Gate gain!)
    h169 = int(round(width * 9 / 16)) & ~1
    y_top = (height - h169) // 2
    y_bot = y_top + h169
    bars = np.array([
        [235, 235, 235], [235, 235, 16], [16, 235, 235], [16, 235, 16],
        [235, 16, 235], [235, 16, 16], [16, 16, 235], [24, 24, 24],
    ], dtype=np.uint8)
    xs = np.arange(width)
    bar_idx = np.minimum(7, (xs * 8) // width)
    base = np.zeros((height, width, 3), dtype=np.uint8)
    base[:, :, :] = bars[bar_idx][None, :, :]
    # Highlight top & bottom Open Gate extra sensor bands in teal/amber stripes
    base[:y_top, :, :] = np.array([20, 180, 190], dtype=np.uint8)
    base[y_bot:, :, :] = np.array([210, 140, 20], dtype=np.uint8)
    # Bright white 16:9 crop guide lines & 3:2 outer border
    base[y_top:y_top + 4, :, :] = 250
    base[y_bot - 4:y_bot, :, :] = 250
    base[:6, :, :] = 250
    base[-6:, :, :] = 250
    base[:, :6, :] = 250
    base[:, -6:, :] = 250
    # Neutral 18% grey strip in middle for LUT / exposure checks
    gy0, gy1 = height // 2 - 48, height // 2 + 48
    ramp = np.linspace(0, 255, width, dtype=np.uint8)
    base[gy0:gy1, :, 0] = ramp
    base[gy0:gy1, :, 1] = ramp
    base[gy0:gy1, :, 2] = ramp

    digest = hashlib.sha256()
    header = struct.pack('<4s7I', b'Z50V', width, height, stride, nframes, fps_num, fps_den, int(linearize))
    with out_path.open('wb') as f:
        f.write(header)
        digest.update(header)
        for i in range(nframes):
            frame = base.copy()
            # Moving white motion bar so live view & recorded MOV prove motion
            bx0 = int((i * (width - 80)) // max(1, nframes - 1))
            frame[y_top + 20:y_bot - 20, bx0:bx0 + 60, :] = np.array([255, 255, 255], dtype=np.uint8)
            frame[y_top + 40:y_top + 100, bx0 + 10:bx0 + 50, :] = np.array([240, 40, 40], dtype=np.uint8)
            raw = _rgb_to_rggb12(frame.tobytes(), width, height, linearize=linearize)
            f.write(raw)
            digest.update(raw)
    return dict(source='synthetic_open_gate_chart', path=str(out_path.resolve()),
                sha256=digest.hexdigest(), width=width, height=height, stride=stride,
                nframes=nframes, fps=[fps_num, fps_den], linearize=linearize,
                open_gate_bands=[0, y_top, y_bot, height], z50_validated=False)


def video_source(input_spec, out_path, width=DEFAULT_WIDTH, height=DEFAULT_HEIGHT,
                 max_frames=60, fps=30, linearize=True):
    """Create a .z50vid Bayer sequence from 'synthetic', an image folder, or a video file."""
    width &= ~1
    height &= ~1
    stride = width * 2
    if str(input_spec).lower() == 'synthetic':
        return build_synthetic_video(out_path, width=width, height=height,
                                     nframes=max_frames, fps_num=int(fps * 1000),
                                     fps_den=1000, linearize=linearize)
    src = Path(input_spec)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    frames_rgb = []
    if src.is_dir():
        from PIL import Image, ImageOps
        exts = {'.png', '.jpg', '.jpeg', '.bmp', '.ppm'}
        files = sorted(p for p in src.iterdir() if p.suffix.lower() in exts)[:max_frames]
        if not files:
            raise ValueError(f'No image frames found in {src}')
        for img_path in files:
            with Image.open(img_path) as im:
                im = ImageOps.exif_transpose(im).convert('RGB')
                im = ImageOps.fit(im, (width, height), Image.Resampling.LANCZOS)
                frames_rgb.append(im.tobytes())
    elif src.is_file():
        ffmpeg = shutil.which(os.environ.get('TEST_FFMPEG') or 'ffmpeg')
        if not ffmpeg:
            raise RuntimeError(
                'ffmpeg is required to decode video files into .z50vid; '
                'install ffmpeg on PATH, pass a directory of PNG/JPG frames, or use --frame-video synthetic')
        cmd = [
            ffmpeg, '-nostdin', '-v', 'error', '-protocol_whitelist', 'file', '-i', str(src),
            '-vf', f'fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}',
            '-frames:v', str(max_frames), '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1',
        ]
        raw_stream = subprocess.check_output(cmd)
        fsize = width * height * 3
        n = len(raw_stream) // fsize
        if n == 0:
            raise RuntimeError(f'ffmpeg produced 0 frames from {src}')
        frames_rgb = [raw_stream[i * fsize:(i + 1) * fsize] for i in range(n)]
    else:
        raise FileNotFoundError(f'Video source not found: {input_spec}')

    nframes = len(frames_rgb)
    digest = hashlib.sha256()
    header = struct.pack('<4s7I', b'Z50V', width, height, stride, nframes, int(fps * 1000), 1000, int(linearize))
    with out_path.open('wb') as f:
        f.write(header)
        digest.update(header)
        for rgb in frames_rgb:
            raw = _rgb_to_rggb12(rgb, width, height, linearize=linearize)
            f.write(raw)
            digest.update(raw)
    return dict(source=str(src.resolve()), path=str(out_path.resolve()),
                sha256=digest.hexdigest(), width=width, height=height, stride=stride,
                nframes=nframes, fps=[int(fps * 1000), 1000], linearize=linearize,
                z50_validated=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', help="Video file, frame directory, or 'synthetic'")
    p.add_argument('output', type=Path, help='Output .z50vid file')
    p.add_argument('--width', type=int, default=DEFAULT_WIDTH)
    p.add_argument('--height', type=int, default=DEFAULT_HEIGHT)
    p.add_argument('--max-frames', type=int, default=30)
    p.add_argument('--fps', type=float, default=30.0)
    p.add_argument('--no-linearize', action='store_true')
    a = p.parse_args()
    info = video_source(a.input, a.output, width=a.width, height=a.height,
                        max_frames=a.max_frames, fps=a.fps, linearize=not a.no_linearize)
    print(json.dumps(info, indent=2))
