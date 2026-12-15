# SPDX-License-Identifier: GPL-3.0-or-later
"""Download camera objects (movies) over USB with GetObjectInfo + GetPartialObject (read-only).

Usage: python tools/z50_usb/z50_fetch_object.py 0x5919000a 0x5919000b --out-dir reports/s70r-camera
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera  # noqa: E402

CHUNK = 8 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[2]


def ptp_string(data, offset):
    n = data[offset]
    text = data[offset + 1:offset + 1 + 2 * n].decode('utf-16-le').rstrip('\0')
    return text, offset + 1 + 2 * n


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('handles', nargs='+', type=lambda s: int(s, 0))
    p.add_argument('--out-dir', type=Path, required=True)
    p.add_argument('--header-only', type=int, default=0, help='fetch only the first N bytes')
    a = p.parse_args()
    a.out_dir = a.out_dir.resolve()
    if not a.out_dir.is_relative_to(ROOT) or a.header_only < 0:
        p.error('Output must stay inside workspace and header length must be nonnegative')
    a.out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        for handle in a.handles:
            info, resp = camera.read(0x1008, (handle,))
            if resp[0] != 0x2001:
                raise RuntimeError(f'GetObjectInfo {handle:#x}: {resp[0]:#x}')
            size = struct.unpack_from('<I', info, 8)[0]
            name, _ = ptp_string(info, 52)
            if not name or Path(name).name != name or any(c in name for c in '/\\:'):
                raise ValueError('Unsafe camera object name')
            total = min(size, a.header_only) if a.header_only else size
            data = bytearray()
            while len(data) < total:
                chunk, resp = camera.read(0x101b, (handle, len(data), min(CHUNK, total - len(data))))
                if resp[0] != 0x2001 or not chunk:
                    raise RuntimeError(f'GetPartialObject 0x{resp[0]:04x} at {len(data)}')
                if len(chunk) > total-len(data):
                    raise ValueError('Object transfer exceeded requested length')
                data += chunk
            path = a.out_dir / name
            if path.exists():
                path = a.out_dir / f'{path.stem}-{handle:08x}{path.suffix}'
            with path.open('xb') as stream: stream.write(data)
            result=dict(handle=hex(handle), name=name, size=size, saved=str(path),
                        bytes=len(data), complete=len(data)==size, sha256=hashlib.sha256(data).hexdigest())
            results.append(result)
            (a.out_dir/'download-manifest.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
            print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
