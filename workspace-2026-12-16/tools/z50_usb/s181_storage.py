# SPDX-License-Identifier: GPL-3.0-or-later
"""Read Z50 storage availability and movie readiness without starting REC."""
import argparse
import datetime
import json
from pathlib import Path
import struct

from s179_display import sample


def storage(camera):
    data, response = camera.read(0x1004)
    if response[0] != 0x2001 or len(data) < 4:
        raise RuntimeError('GetStorageIDs failed')
    count, = struct.unpack_from('<I', data)
    if len(data) != 4 + 4 * count or count > 16:
        raise ValueError('Unexpected StorageIDs list')
    rows = []
    for (sid,) in struct.iter_unpack('<I', data[4:]):
        row = dict(id=hex(sid))
        rows.append(row)
        if not sid & 0xffff:
            continue
        payload, result = camera.read(0x1005, (sid,))
        row['response'] = hex(result[0])
        if result[0] == 0x2001:
            names = ('storage_type', 'filesystem', 'access', 'capacity', 'free', 'images')
            row.update(zip(names, struct.unpack_from('<HHHQQI', payload)))
    return rows


def main():
    from z50_ptp import WpdCamera
    from z50_debug import DebugClient
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Choose a new output path')
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        info = camera.device_info()
        if info['model'].strip() != 'Z 50' or info['version'] != 'V2.60':
            raise ValueError('Expected Z 50 V2.60')
        client = DebugClient(camera)
        data = dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    model=info['model'], version=info['version'], storage=storage(camera),
                    selector=client.property(0xd1a6), samples=[])
        if data['selector'] == 1:
            client.require_video()
            data['protocol'] = client.build
            if client.build == 'S70R':
                for _ in range(3):
                    row = sample(client)
                    row['remaining_ms'] = int.from_bytes(client.words(0xc288fd20)[12:], 'little')
                    data['samples'].append(row)
    with args.output.open('x', encoding='utf8') as f:
        json.dump(data, f, indent=2)
    print(data['storage'])
    for row in data['samples']:
        print({k: row[k] for k in ('card_allowed', 'card_state', 'remaining_ms', 'ready', 'lock')})


if __name__ == '__main__':
    main()
