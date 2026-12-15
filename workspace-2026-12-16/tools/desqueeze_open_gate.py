# SPDX-License-Identifier: GPL-3.0-or-later
"""Restore correct proportions of an open-gate 4K clip (S45/S50 family).

S50 4K frames are vertically squeezed by 14/15 (resizer step 3/2 on 3402 sensor
rows vs 7/5 horizontally). This tool narrows the width by 14/15 (3840 -> 3584,
height kept, no upscaling) and re-encodes H.264 (CRF), copying the audio.
Usage: desqueeze_open_gate.py IN.MOV OUT.mp4 [--crf 16] [--factor 0.9333]
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'.toolchain/media-python'))
import av  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--factor', type=float, default=14/15, help='width factor (S50: 14/15)')
    p.add_argument('--crf', default='16')
    a = p.parse_args()
    if a.output.exists():
        p.error('output exists')
    src = av.open(str(a.input))
    vin = src.streams.video[0]
    ain = src.streams.audio[0] if src.streams.audio else None
    width = int(round(vin.codec_context.width * a.factor / 2)) * 2
    height = vin.codec_context.height
    dst = av.open(str(a.output), 'w')
    vout = dst.add_stream('libx264', rate=vin.average_rate)
    vout.width, vout.height, vout.pix_fmt = width, height, 'yuv420p'
    vout.options = {'crf': a.crf, 'preset': 'medium'}
    aout = dst.add_stream('aac', rate=ain.codec_context.sample_rate) if ain else None
    streams = [vin] + ([ain] if ain else [])
    for packet in src.demux(*streams):
        for frame in packet.decode():
            if packet.stream is vin:
                frame = frame.reformat(width=width, height=height, format='yuv420p', interpolation='LANCZOS')
                frame.pts = None
                for out in vout.encode(frame):
                    dst.mux(out)
            elif aout is not None:
                frame.pts = None
                for out in aout.encode(frame):
                    dst.mux(out)
    for out in vout.encode():
        dst.mux(out)
    if aout is not None:
        for out in aout.encode():
            dst.mux(out)
    dst.close()
    src.close()
    print(f'{a.output}: {width}x{height}')


if __name__ == '__main__':
    main()
