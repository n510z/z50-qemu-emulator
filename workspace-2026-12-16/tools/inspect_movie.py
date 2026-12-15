# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only summary of Nikon MOV/MP4 files: geometry, H.264 profile/level, bitrate.

Walks ISO-BMFF boxes without external tools. Large mdat payloads are skipped,
never read into memory. Prints JSON lines, one per file.
"""
from pathlib import Path
import json
import struct
import sys

CONTAINERS = {b'moov', b'trak', b'mdia', b'minf', b'stbl', b'udta', b'edts', b'dinf'}
PROFILES = {66: 'Baseline', 77: 'Main', 88: 'Extended', 100: 'High', 110: 'High10', 122: 'High422'}


def boxes(f, start, end):
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        size, kind = struct.unpack('>I4s', f.read(8))
        header = 8
        if size == 1:
            size = struct.unpack('>Q', f.read(8))[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header:
            return
        yield kind, pos + header, pos + size
        pos += size


def walk(f, start, end, out, path=()):
    for kind, body, stop in boxes(f, start, end):
        here = path + (kind.decode('latin-1'),)
        if kind == b'mdat':
            out['mdat_bytes'] = out.get('mdat_bytes', 0) + stop - body
            continue
        f.seek(body)
        data = f.read(min(stop - body, 1 << 20)) if kind != b'mdat' else b''
        track = out['tracks'][-1] if out['tracks'] else None
        if kind == b'mvhd':
            version = data[0]
            scale, duration = struct.unpack_from('>IQ' if version else '>II', data, 20 if version else 12)
            out['duration_s'] = duration / scale
        elif kind == b'trak':
            out['tracks'].append({})
        elif kind == b'tkhd' and track is not None:
            w, h = struct.unpack_from('>II', data, len(data) - 8)
            track['size'] = [w >> 16, h >> 16]
        elif kind == b'mdhd' and track is not None:
            version = data[0]
            scale, duration = struct.unpack_from('>IQ' if version else '>II', data, 20 if version else 12)
            track['timescale'], track['duration_s'] = scale, duration / scale
        elif kind == b'hdlr' and track is not None:
            track['handler'] = data[8:12].decode('latin-1')
        elif kind == b'stsd' and track is not None:
            fmt = data[12:16].decode('latin-1')
            track['format'] = fmt
            at = data.find(b'avcC')
            if at >= 0:
                profile, compat, level = data[at + 5], data[at + 6], data[at + 7]
                track['h264'] = {'profile': PROFILES.get(profile, profile), 'constraints': hex(compat), 'level': level / 10}
                sps_len = struct.unpack_from('>H', data, at + 10)[0]
                track['h264']['sps_hex'] = data[at + 12:at + 12 + sps_len].hex()
                pps_at = at + 12 + sps_len
                pps_len = struct.unpack_from('>H', data, pps_at + 1)[0]
                track['h264']['pps_hex'] = data[pps_at + 3:pps_at + 3 + pps_len].hex()
        elif kind == b'stsz' and track is not None:
            uniform, count = struct.unpack_from('>II', data, 4)
            track['samples'] = count
            if not uniform and count:
                sizes = struct.unpack_from(f'>{count}I', data, 12) if 12 + 4 * count <= len(data) else ()
                if sizes:
                    track['sample_bytes'] = sum(sizes)
                    track['max_sample'] = max(sizes)
        elif kind == b'stss' and track is not None:
            count = struct.unpack_from('>I', data, 4)[0]
            sync = struct.unpack_from(f'>{min(count, 4)}I', data, 8)
            track['sync_samples'] = count
            track['first_sync'] = list(sync)
        elif kind in (b'NCDT', b'NCTG', b'NCVR', b'NCHD'):
            out.setdefault('nikon', {})[kind.decode()] = data[:96].hex()
        if kind in CONTAINERS or kind in (b'NCDT',):
            walk(f, body, stop, out, here)


def inspect(path):
    out = {'file': str(path), 'bytes': path.stat().st_size, 'tracks': []}
    with path.open('rb') as f:
        walk(f, 0, out['bytes'], out)
    for t in out['tracks']:
        if t.get('handler') == 'vide' and t.get('duration_s'):
            t['fps'] = round(t.get('samples', 0) / t['duration_s'], 3)
            if 'sample_bytes' in t:
                t['video_mbps'] = round(t['sample_bytes'] * 8 / t['duration_s'] / 1e6, 2)
    return out


if __name__ == '__main__':
    for name in sys.argv[1:]:
        for p in sorted(Path(name).glob('*')) if Path(name).is_dir() else [Path(name)]:
            if p.suffix.upper() in ('.MOV', '.MP4'):
                print(json.dumps(inspect(p), ensure_ascii=False))
