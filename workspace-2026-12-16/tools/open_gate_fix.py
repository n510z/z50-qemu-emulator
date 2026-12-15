# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert an S24 1080p open-gate movie into a playable 3:2 clip on the PC.

S24 (hardware 2026-10-31, DSC_0035.MOV): every other frame holds the full
3:2 sensor area squeezed vertically into 1920x1080; the other frames are
mis-laid-out garbage. This keeps the good parity (picked by lower horizontal
gradient energy over the first frames), restores 3:2 (default 1620x1080),
writes H.264 at half the frame rate and re-encodes the audio to AAC.
Requires PyAV (python -m pip install av). Read-only on the input.
"""
import argparse
from fractions import Fraction
from pathlib import Path

import av
from PIL import ImageChops, ImageStat


def roughness(image):
    small = image.convert('L').resize((480, 270))
    shifted = small.transform(small.size, 0, (1, 0, 1, 0, 1, 0))  # one-pixel horizontal shift
    return ImageStat.Stat(ImageChops.difference(small, shifted)).mean[0]


def pick_parity(path, probe=20):
    scores = [[], []]
    with av.open(str(path)) as c:
        for n, frame in enumerate(c.decode(video=0)):
            scores[n % 2].append(roughness(frame.to_image()))
            if n + 1 >= probe:
                break
    means = [sum(s) / len(s) for s in scores]
    return min((0, 1), key=lambda p: means[p]), means


def convert(src, dst, width, height, parity, crf):
    with av.open(str(src)) as inp, av.open(str(dst), 'w') as out:
        vin = inp.streams.video[0]
        rate = Fraction(vin.average_rate) / 2
        vout = out.add_stream('libx264', rate=rate)
        vout.width, vout.height, vout.pix_fmt = width, height, 'yuv420p'
        vout.options = {'crf': str(crf), 'preset': 'medium'}
        ain = inp.streams.audio[0] if inp.streams.audio else None
        aout = out.add_stream('aac', rate=ain.rate) if ain else None
        kept = 0
        for n, frame in enumerate(inp.decode(video=0)):
            if n % 2 != parity:
                continue
            image = frame.to_image().resize((width, height))
            new = av.VideoFrame.from_image(image)
            new.pts, new.time_base = kept, Fraction(1) / rate
            for packet in vout.encode(new):
                out.mux(packet)
            kept += 1
        for packet in vout.encode():
            out.mux(packet)
        if ain:
            inp.seek(0)
            for frame in inp.decode(audio=0):
                frame.pts = None
                for packet in aout.encode(frame):
                    out.mux(packet)
            for packet in aout.encode():
                out.mux(packet)
    return kept, rate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--width', type=int, default=1620)
    p.add_argument('--height', type=int, default=1080)
    p.add_argument('--crf', type=int, default=16)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new file')
    parity, means = pick_parity(args.input)
    kept, rate = convert(args.input, args.output, args.width, args.height, parity, args.crf)
    print(f'parity {parity} (roughness even {means[0]:.1f}, odd {means[1]:.1f}); '
          f'{kept} frames at {float(rate):.3f} fps -> {args.output}')


if __name__ == '__main__':
    main()
