# SPDX-License-Identifier: GPL-3.0-or-later
"""Read C2.60 display/capture status via the existing S70R monitor in movie mode."""
import argparse
import datetime
import json
import time
from pathlib import Path

# Address ranges match s174_trace.snapshot. Only the first four bytes of
# display_config and the active mode are needed for a fast repeat sample.
FIELDS = {
    'input_balance': (0xc18908c8, 4), 'output_balance': (0xc18908d4, 4),
    'output_live': (0xc1890932, 1),
    'allocated': (0xc18c0648, 4), 'submitted': (0xc18c064c, 4),
    'retained': (0xc18c06f4, 4), 'mode': (0xc18c05fb, 1),
    'app_submode': (0xc182c574, 1), 'app_filter': (0xc1823307, 1),
    'rec_mode': (0xc20210ec, 1), 'rec_control': (0xc2021247, 1),
    'app_key': (0xc1824f44, 4), 'previous': (0xc1890984, 4),
    'stop_count': (0xc18c0650, 4), 'stop_acks': (0xc18c0654, 4),
    'card_allowed': (0xc18e70c0, 1), 'card_state': (0xc18e70c4, 4),
    'prep': (0xc18c0609, 1), 'frame_sequence': (0xc1890980, 4),
    'svc15': (0xc18c05f9, 1), 'cap_sm': (0xc18db25c, 1), 'ready': (0xc18c0658, 4),
    'queue': (0xc237f730, 4), 'lock': (0xc182c8dc, 4), 'error_mask': (0xc24dfb0c, 4),
    'output_mode': (0xc18bea74, 1), 'output_request': (0xc23649b4, 4),
    'display_block': (0xc181d820, 1), 'display_mask': (0xc182338c, 4),
    'display_width': (0xc2364968, 2), 'display_height': (0xc236496a, 2),
    'display_video': (0xc2364980, 1), 'display_active': (0xc1f1c624, 1),
    'controller': (0xc1890931, 1), 'frame_counter': (0xc189097c, 4),
    'fe_flags': (0xc261dd54, 4), 'fe_drain': (0xc261dd58, 4),
    'wait_mask': (0xc18db294, 4), 'display_queue': (0xc238855c, 4),
}


# WI 101719a4 reads capture properties from the cache populated by 1017241c.
MOVIE_FIELDS = {f'property_{code:x}': (0xc2377024 + 4*i, 4)
                for i, code in enumerate((0x151f, 0x1521, 0x1573, 0x151c, 0x158e, 0x1525))}


# C2.60 guards in 1040ddd0/1040de9c, assignments 103c/103d.
REC_FIELDS = {
    'rec_assignment': (0xc24e0e2c, 4), 'rec_assignment_next': (0xc24e0e30, 4),
    'app_guard': (0xc2387c30, 4), 'app_guard5': (0xc2387c35, 1),
    'obj0': (0xc2387c80, 4), 'obj5': (0xc2387c85, 1), 'obj44': (0xc2387cc4, 4),
}


def sample(client, fields=FIELDS):
    # Use short reads only. The camera continues running between reads.
    blocks = {}
    for address, length in fields.values():
        base = address & ~15
        if base not in blocks:
            blocks[base] = client.words(base)
    return {key: int.from_bytes(blocks[a & ~15][a % 16:a % 16+n], 'little')
            for key, (a, n) in fields.items()}


def main():
    from z50_ptp import WpdCamera
    from z50_debug import DebugClient
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--samples', type=int, default=3)
    parser.add_argument('--rec-path', action='store_true', help='Also read button assignments and application state')
    parser.add_argument('--movie-profile', action='store_true', help='Read movie size D0A0 and WI capture properties')
    args = parser.parse_args()
    fields = FIELDS | REC_FIELDS if args.rec_path else FIELDS
    if args.movie_profile:
        fields = fields | MOVIE_FIELDS
    if not 1 <= args.samples <= 30:
        parser.error('Choose 1 to 30 samples')
    if args.output.exists():
        parser.error('Use a fresh output path')
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        info = camera.device_info()
        if info['model'].strip() != 'Z 50' or info['version'] != 'V2.60':
            raise RuntimeError('Expected Nikon Z 50 V2.60')
        client = DebugClient(camera)
        client.require_video()
        if client.build != 'S70R':
            raise RuntimeError('Expected S70R monitor')
        data = dict(model=info['model'], version=info['version'], monitor=client.build,
                    utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    sequential_reads=True, addresses={k: hex(a) for k, (a, _) in fields.items()}, samples=[])
        if args.movie_profile:
            data['movie_size_d0a0'] = client.property(0xd0a0)
        t = time.monotonic()
        for _ in range(args.samples):
            start = round(time.monotonic()-t, 4)
            row = sample(client, fields)
            row.update(start=start, end=round(time.monotonic()-t, 4))
            data['samples'].append(row)
    with args.output.open('x', encoding='utf8') as f:
        json.dump(data, f, indent=2)
    print(data['samples'])


if __name__ == '__main__':
    main()
