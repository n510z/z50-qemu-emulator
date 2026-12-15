"""Observe the C2.60 H.264 interrupt queue during stock movie playback."""
import argparse
import json
from pathlib import Path
import struct
import time

# Verify the instructions and both literal pools before interpreting the RAM.
SIGNATURE = {
    0x102BECB4: "d5e920740be0641c202c00d3002455f8",
    0x102BED14: "01684548083001603d4ad2f88000401c",
    0x102BED24: "202800d3002042f82010c2f880000121",
    0x102BEE14: "0848d4c1406e80c1a5ec2b1048323634",
    0x102BEE2C: "280c072413ed2b108020704770b50546",
}


def ring_address(read):
    for address, expected in SIGNATURE.items():
        if read(address) != bytes.fromhex(expected):
            raise ValueError(f'H.264 driver differs at {address:#x}')
    return struct.unpack_from('<I', bytes.fromhex(SIGNATURE[0x102BEE14]))[0]


def sample(read, ring):
    # Two last slots and both indices are consecutive in one USB response.
    slot30, slot31, producer, consumer = struct.unpack('<4I', read(ring + 30 * 4))
    if max(producer, consumer) >= 32:
        raise ValueError('Invalid H.264 queue indices')
    return dict(producer=producer, consumer=consumer, slots_30_31=[slot30, slot31])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-image', type=Path, help='Verify the driver layout offline using decoded EG')
    mode.add_argument('--out', type=Path, help='Write samples to a new JSONL while you play, pause, and resume a clip')
    parser.add_argument('--seconds', type=int, default=45, choices=range(1, 181), metavar='1..180')
    args = parser.parse_args()
    if args.check_image:
        with args.check_image.open('rb') as image:
            def read(address):
                image.seek(address - 0x10020000)
                return image.read(16)
            print(f'H.264 queue in firmware RAM: {ring_address(read):#x}')
        return
    from z50_debug import DebugClient
    from z50_ptp import WpdCamera
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client = DebugClient(camera)
        identity = client.probe()
        client.allow_playback_mode()
        ring = ring_address(client.words)
        with args.out.open('x', encoding='utf-8', buffering=1) as output:
            print(json.dumps(dict(build=identity['build'], ring=hex(ring))), file=output)
            print('Recording. Play a clip, then pause and resume it.', flush=True)
            start = time.monotonic()
            while time.monotonic() - start < args.seconds:
                before = time.monotonic()
                state = sample(client.words, ring)
                end = time.monotonic()
                print(json.dumps(dict(t_start=round(before-start, 4), t_end=round(end-start, 4), **state)), file=output)
                time.sleep(max(0, .15 - (end - before)))


if __name__ == '__main__':
    main()
