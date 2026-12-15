# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic RAW input for the inherited QEMU ingress experiment, not Z50 calibration."""
from pathlib import Path
import argparse
import hashlib
import json
import struct

WIDTH, HEIGHT, STRIDE = 2780, 932, 5568


def image_source(image_path, raw_path, width=WIDTH, height=HEIGHT, stride=STRIDE, *, linearize=False):
    """Fit a repeatable RGB scene into a specified LE16 Bayer input plane."""
    import io
    import numpy as np
    from PIL import Image, ImageOps

    image_path = Path(image_path)
    source = image_path.read_bytes()
    with Image.open(io.BytesIO(source)) as image:
        oriented = ImageOps.exif_transpose(image).convert('RGB')
        scene = ImageOps.contain(oriented, (width, height), Image.Resampling.LANCZOS)
    canvas = Image.new('RGB', (width, height))
    offset = ((width - scene.width) // 2, (height - scene.height) // 2)
    canvas.paste(scene, offset)
    pixels = np.asarray(canvas)
    rows = np.zeros((height, stride // 2), dtype='<u2')
    # Full-range RGB code values mapped to 12 bits. CFA phase is hypothetical.
    lut = (np.arange(256, dtype=np.uint32) * 4095 + 127) // 255
    if linearize:
        encoded = np.arange(256, dtype=np.float64) / 255
        linear = np.where(encoded <= 0.04045, encoded / 12.92, ((encoded + 0.055) / 1.055) ** 2.4)
        lut = np.rint(4095 * linear).astype('<u2')
    for y, x, channel in ((0, 0, 0), (0, 1, 1), (1, 0, 1), (1, 1, 2)):
        rows[y::2, x:width:2] = lut[pixels[y::2, x::2, channel]]
    with Path(raw_path).open('xb') as output:
        output.write(memoryview(rows))
    return dict(image=str(image_path.resolve()), image_sha256=hashlib.sha256(source).hexdigest(),
                raw_sha256=hashlib.sha256(rows).hexdigest(), width=width, height=height,
                stride=stride, content_box=[*offset, offset[0]+scene.width, offset[1]+scene.height],
                transfer='sRGB to linear' if linearize else 'RGB code values',
                packing='synthetic RGGB12 in LE16', z50_validated=False)


def create(path):
    path=Path(path)
    if path.exists() or path.with_suffix('.json').exists():
        raise FileExistsError('RAW source or its manifest already exists')
    path.parent.mkdir(parents=True,exist_ok=True)
    digest=hashlib.sha256()
    with path.open('xb') as out:
        for y in range(HEIGHT):
            row=bytearray(STRIDE)
            for x in range(WIDTH):
                # Deterministic 12-bit ramp in LE16 with a checkerboard.
                sample=256+((x*3072//WIDTH+y*512//HEIGHT)%3584)
                if (x//128+y//128)%2: sample//=2
                struct.pack_into('<H',row,x*2,sample)
            out.write(row);digest.update(row)
    report=dict(path=str(path.resolve()),sha256=digest.hexdigest(),width=WIDTH,height=HEIGHT,
                stride=STRIDE,packing='synthetic LE16 CFA hypothesis',z50_validated=False)
    path.with_suffix('.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


def configure(env, path):
    path=Path(path).resolve()
    if not path.is_file() or path.stat().st_size != STRIDE*HEIGHT:
        raise ValueError(f'RAW source must contain exactly {STRIDE*HEIGHT} bytes')
    env['Z50_RAW_NATIVE0_TEST']=str(path)
    env['Z50_TG_PERIODIC_TEST']='1'
    # Stock C2.60 waits for task flag 8 in 1010d2fa. The paired TG fixture
    # reaches that wait and clears the observed 0x20 setup error.
    env['Z50_TG_PAIRED_TEST']='1'
    # No invented ISP completion events. The native firmware must configure the
    # ingress before the inherited model can transfer any pixels.


def evidence(log):
    return dict(raw_transfers=log.count('Z50_RAW_NATIVE0_STREAM seq='),
                frame_dma_transfers=log.count('Z50_FRAME_DMA '),
                frame_dma_blockers=[line for line in log.splitlines() if line.startswith('Z50_FRAME_BLOCKED ')],
                timing_events=log.count('Z50_TG_PERIODIC_TEST seq='),
                sensor_hardware_validated=False, encoder_hardware_validated=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    print(json.dumps(create(p.parse_args().path),indent=2))
