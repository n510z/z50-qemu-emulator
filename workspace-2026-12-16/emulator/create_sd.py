# SPDX-License-Identifier: GPL-3.0-or-later
"""Create a new local FAT32 SD image. Never opens a physical drive."""
from pathlib import Path
import argparse
import json
import struct

SECTOR = 512
TOTAL = 512*1024*1024//SECTOR
START, RESERVED, CLUSTER = 2048, 32, 8


def create(path, size_mib=TOTAL*SECTOR//(1024*1024), *, cluster_kib=4):
    if type(cluster_kib) is not int or cluster_kib not in (4, 8, 16, 32):
        raise ValueError('Cluster size must be 4, 8, 16 or 32 KiB')
    per_cluster = cluster_kib * 1024 // SECTOR
    # nikon-z62-qemu (Z6 II, EXPEED 6): a 4 GiB SDHC FAT32 image mounted,
    # a 512 MiB card did not (cause not isolated there).
    total = size_mib*1024*1024//SECTOR
    if not 64 <= size_mib <= 32*1024:
        raise ValueError('Size must be 64 MiB .. 32 GiB (FAT32)')
    path = Path(path)
    # Only regular image files, exclusive creation; no existing images/devices.
    if path.suffix.lower() != '.img' or str(path).startswith(('\\\\', '/dev/')):
        raise ValueError('Expected a new local .img file')
    path.parent.mkdir(parents=True, exist_ok=True)
    sectors = total-START
    fat = 1
    while True:
        clusters = (sectors-RESERVED-2*fat)//per_cluster
        needed = ((clusters+2)*4+SECTOR-1)//SECTOR
        if needed <= fat:
            break
        fat = needed
    if per_cluster != CLUSTER and clusters < 65525:
        raise ValueError('Too few clusters for FAT32. Choose a larger image or smaller clusters.')
    with path.open('xb') as f:
        f.truncate(total*SECTOR)
        def sector(lba, data):
            if len(data) != SECTOR:
                raise ValueError('Wrong sector length')
            f.seek(lba*SECTOR)
            f.write(data)
        mbr = bytearray(SECTOR)
        mbr[446:462] = struct.pack('<B3sB3sII', 0, b'\xfe\xff\xff', 0x0c, b'\xfe\xff\xff', START, sectors)
        mbr[510:] = b'\x55\xaa'
        sector(0, mbr)
        boot = bytearray(SECTOR)
        boot[:11] = b'\xeb\x58\x90Z50LAB  '
        struct.pack_into('<HBHBHHBHHHII', boot, 11, SECTOR, per_cluster, RESERVED, 2, 0, 0, 0xf8, 0, 63, 255, START, sectors)
        struct.pack_into('<IHHIHH', boot, 36, fat, 0, 0, 2, 1, 6)
        boot[64] = 0x80
        boot[66] = 0x29
        struct.pack_into('<I', boot, 67, 0x5a503050)
        boot[71:82] = b'Z50 LAB    '
        boot[82:90] = b'FAT32   '
        boot[510:] = b'\x55\xaa'
        sector(START, boot)
        sector(START+6, boot)
        info = bytearray(SECTOR)
        struct.pack_into('<I', info, 0, 0x41615252)
        struct.pack_into('<III', info, 484, 0x61417272, clusters-1, 3)
        struct.pack_into('<I', info, 508, 0xaa550000)
        sector(START+1, info)
        sector(START+7, info)
        allocation = bytearray(SECTOR)
        struct.pack_into('<III', allocation, 0, 0x0ffffff8, 0xffffffff, 0x0fffffff)
        sector(START+RESERVED, allocation)
        sector(START+RESERVED+fat, allocation)
        root = bytearray(SECTOR)
        root[:11], root[11] = b'Z50 LAB    ', 8
        sector(START+RESERVED+2*fat, root)
    return dict(path=str(path.resolve()), bytes=total*SECTOR, filesystem='FAT32',
                partition_lba=START, fat_sectors=fat, clusters=clusters, cluster_kib=cluster_kib,
                physical_device_accessed=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('path', type=Path)
    p.add_argument('--size-mib', type=int, default=TOTAL*SECTOR//(1024*1024))
    p.add_argument('--cluster-kib', type=int, choices=(4, 8, 16, 32), default=4,
                   help='32 KiB shortens the C2.60 FAT scan on a 4 GiB virtual card')
    a = p.parse_args()
    print(json.dumps(create(a.path, a.size_mib, cluster_kib=a.cluster_kib), indent=2))
