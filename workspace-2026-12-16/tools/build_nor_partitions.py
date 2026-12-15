# SPDX-License-Identifier: GPL-2.0-or-later
"""S159: NOR NVRAM partitions for QEMU (Z50_NOR_IMAGE) rebuilt from camera RAM copies of loaded items.

Storage table 0xc1888eec + id*0x2c on the camera (read-only FEE2, reports/camera-storage-s159.json):
word 0 = NOR base, word 2 = region size, word 3 = data capacity, word 4 = DMA-copy flag, word 5 low byte =
format (2 = record journal 0x1009acfc, otherwise raw). Items 0x3b and 0x38 live in raw storages 0x18 and
0x15, read at boot by 0x1017f450 -> 0x101db3d6 -> 0x101db36a -> 0x1009b3de:
  0x1009afb2 / 0x1009ac6e: the last 4 bytes of the region (base + size - 4) must equal the marker at
                           RAM 0xc1888ed0 ('ENDM'), otherwise the storage is invalid;
  0x101c364e:              copies the item length from the NOR base to the item RAM address.
Bytes between the data and the marker are not read (erased 0xff here). This is a reconstruction from
the loaded RAM image, not a NOR dump: whether the firmware accepts it in QEMU is the test.
"""
import argparse
import hashlib
import json
from pathlib import Path

EVIDENCE = Path(r'Z:/proshivka/mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/emu-inputs/nvram')
# item -> (storage id, NOR base, region size, RAM image file, item length)
PARTITIONS = {
    0x3b: (0x18, 0x13e80000, 0x180000, 'nvram-item-3b-c9700000.bin', 0x168000),
    0x38: (0x15, 0x13420000, 0x0e0000, 'nvram-item-38-c9868000.bin', 0x0df000),
}
MARKER = b'ENDM'


def partition(item):
    storage, base, size, name, length = PARTITIONS[item]
    data = (EVIDENCE / name).read_bytes()
    if len(data) != length:
        raise ValueError(f'{name}: {len(data):#x} bytes, item descriptor says {length:#x}')
    if length > size - len(MARKER):
        raise ValueError(f'item {item:#x} does not fit storage {storage:#x}')
    image = data + b'\xff' * (size - length - len(MARKER)) + MARKER
    return base, image, dict(item=hex(item), storage=hex(storage), base=hex(base), size=hex(size), format='raw',
                             marker_at=hex(base + size - len(MARKER)), source=name,
                             source_sha256=hashlib.sha256(data).hexdigest())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    spec, manifest = [], []
    for item in sorted(PARTITIONS):
        base, image, info = partition(item)
        path = a.output / f'nor-{base:08x}.bin'
        path.write_bytes(image)
        info.update(file=path.name, sha256=hashlib.sha256(image).hexdigest())
        manifest.append(info)
        spec.append(f'{base:x}:{path.resolve()}')
    (a.output / 'nor-partitions.json').write_text(json.dumps(dict(
        scope='Reconstructed from camera RAM copies of loaded NVRAM items; not a physical NOR dump',
        env=dict(Z50_NOR_FLASH='1', Z50_NOR_IMAGE=';'.join(spec)), partitions=manifest), indent=1) + '\n',
        encoding='utf-8')
    print(';'.join(spec))


if __name__ == '__main__':
    main()
