# SPDX-License-Identifier: GPL-2.0-or-later
"""List a FAT32 SD image (first MBR partition) read-only: what the guest wrote."""
from pathlib import Path
import argparse
import json
import struct


def directory_time(entry, offset):
    """Decode the two-second field shared by creation and modification times."""
    from datetime import datetime
    time, date = struct.unpack_from('<HH', entry, offset)
    try:
        return datetime(1980 + (date >> 9), date >> 5 & 15, date & 31,
                        time >> 11, time >> 5 & 63, (time & 31) * 2).isoformat()
    except ValueError:
        return None


def entries(path, *, timestamps=None):
    with Path(path).open('rb') as f:
        def read(lba, count=1):
            f.seek(lba*512)
            return f.read(count*512)
        start = struct.unpack_from('<I', read(0), 454)[0]
        boot = read(start)
        sector, per_cluster, reserved, fats = struct.unpack_from('<HBHB', boot, 11)
        fat_size, root = struct.unpack_from('<I', boot, 36)[0], struct.unpack_from('<I', boot, 44)[0]
        if sector != 512 or boot[82:87] != b'FAT32':
            raise ValueError('Not a 512-byte-sector FAT32 volume')
        data = start+reserved+fats*fat_size
        def chain(cluster):
            seen = set()
            while 2 <= cluster < 0x0ffffff8 and cluster not in seen:
                seen.add(cluster)
                yield cluster
                fat = read(start+reserved+cluster*4//512)
                cluster = struct.unpack_from('<I', fat, cluster*4 % 512)[0] & 0x0fffffff
        def walk(cluster, prefix, depth=0):
            for c in chain(cluster):
                block = read(data+(c-2)*per_cluster, per_cluster)
                for off in range(0, len(block), 32):
                    e = block[off:off+32]
                    if e[0] == 0:
                        return
                    if e[0] == 0xe5 or e[11] == 0x0f or e[11] & 8:
                        continue
                    name = e[:8].decode('latin-1').rstrip()
                    ext = e[8:11].decode('latin-1').rstrip()
                    name = name+('.'+ext if ext else '')
                    if name in ('.', '..'):
                        continue
                    first = struct.unpack_from('<H', e, 20)[0] << 16 | struct.unpack_from('<H', e, 26)[0]
                    item = dict(path=prefix+name, directory=bool(e[11] & 0x10),
                                size=struct.unpack_from('<I', e, 28)[0], cluster=first)
                    if timestamps is not None:
                        timestamps[item['path']] = dict(created=directory_time(e, 14),
                                                        modified=directory_time(e, 22))
                        if timestamps[item['path']]['created'] is not None:
                            # Keep the raw FAT creation fraction, including the
                            # odd second. The modification field has no fraction.
                            timestamps[item['path']]['creation_10ms'] = e[13]
                    yield item
                    if item['directory'] and depth < 8:
                        yield from walk(first, item['path']+'/', depth+1)
        return list(walk(root, '/'))


def read_file(path, name):
    """Extract a short-name file from a closed image, checking its FAT chain."""
    item = next(e for e in entries(path) if e['path']==name and not e['directory'])
    with Path(path).open('rb') as f:
        def read(lba, count=1):
            f.seek(lba*512)
            return f.read(count*512)
        start=struct.unpack_from('<I',read(0),454)[0]
        boot=read(start)
        per=boot[13];reserved=struct.unpack_from('<H',boot,14)[0]
        fat_size=struct.unpack_from('<I',boot,36)[0]
        data=start+reserved+boot[16]*fat_size
        cluster=item['cluster'];seen=set();parts=[];remaining=item['size']
        while remaining:
            if not 2<=cluster<0x0ffffff8 or cluster in seen:
                raise ValueError('Truncated or cyclic FAT chain: '+name)
            seen.add(cluster)
            chunk=read(data+(cluster-2)*per,per)[:remaining]
            if not chunk:raise ValueError('Short image read')
            parts.append(chunk);remaining-=len(chunk)
            fat=read(start+reserved+cluster*4//512)
            cluster=struct.unpack_from('<I',fat,cluster*4%512)[0]&0x0fffffff
        return b''.join(parts)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=Path)
    print(json.dumps(entries(p.parse_args().image), indent=2))
