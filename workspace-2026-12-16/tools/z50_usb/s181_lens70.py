# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the six known WI FTZ response slots through S70R in movie mode."""
import argparse
import datetime
import json
from pathlib import Path
import struct

# WI 0x11df3518, 16 bytes per entry. Slot, receive length, receive buffer.
SLOTS = {
    '7040': (14, 14, 0xc2881f00),
    '7041': (15, 8, 0xc2881f40),
    '70c2': (25, 10, 0xc28821c0),
    '70e7': (54, 6, 0xc2882900),
    '70ea': (57, 6, 0xc28829c0),
    '7028': (8, 50, 0xc2881d80),
}


def read_reply(client, key):
    index, length, address = SLOTS[key]
    table = 0x11df3518 + 16 * index
    entry = client.words(table)
    if (entry[:2].hex() != key or struct.unpack_from('<H', entry, 6)[0] != length
            or struct.unpack_from('<I', entry, 12)[0] != address):
        raise ValueError('Unexpected WI descriptor for ' + key)
    # The lens driver can update a slot while individual blocks are being read.
    for attempt in range(1, 10):
        payload = b''.join(client.words(address + i) for i in range(0, length, 16))[:length]
        if len(payload) == length and payload[0] == 0x55 and sum(payload) % 256 == 0:
            return dict(table=hex(table), entry=entry.hex(), address=hex(address),
                        reply=payload.hex(), checksum=0, attempts=attempt)
    raise ValueError('No complete checksum-valid reply for ' + key)


def main():
    from z50_ptp import WpdCamera
    from z50_debug import DebugClient
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Use a new filename')
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        info = camera.device_info()
        if info['model'].strip() != 'Z 50' or info['version'] != 'V2.60':
            raise ValueError('Expected Nikon Z 50 C2.60')
        client = DebugClient(camera)
        client.require_video()
        if client.build != 'S70R' or int.from_bytes(client.words(0x11387ff0)[:4], 'little') != 0x11e18609:
            raise ValueError('Expected WI operation table and S70R')
        data = dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    model=info['model'], version=info['version'], protocol=client.build,
                    slots={key: read_reply(client, key) for key in SLOTS})
    with args.output.open('x', encoding='utf8') as f:
        json.dump(data, f, indent=2)


if __name__ == '__main__':
    main()
