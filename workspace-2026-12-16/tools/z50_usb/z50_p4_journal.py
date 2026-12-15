"""Read and decode the S115 P4 playback journal ring over FEE0.

The ring (S115 EG1630VM) lives at 0xd03a0000, 16 KiB, armed from boot:
header {u32 magic 'P4J1', u32 count, u32 seq, u32 reserved} then up to 1023
slots {u32 r0, u32 r1, u32 seq, u32 tag}. Tags: 1 = T1 writer 0x10115578
(r1 = record+0xd0; widths at r1+0xa0), 2 = IMP size 0x10111050 (r1 = msg,
W|H<<16 at r1+4), 3 = output descriptor 0x101244aa (r0 = ctx).

Workflow: play the wide clip on the camera WITHOUT USB, then attach USB
(the firmware exits playback by itself - the ring survives), then:
  z50_p4_journal.py            # print header + decoded slots
RAM is volatile: do not power-cycle between playback and the read.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from z50_ptp import WpdCamera                     # noqa: E402
from z50_debug import DebugClient                 # noqa: E402

RING, RING_MAGIC, RING_LEN = 0xd0800000, 0x314a3450, 0x4000   # S117; S115/S116 = 0xd03a0000
TAGS = {1: 't1_writer', 2: 'imp_size', 3: 'output_descriptor'}


def decode(data):
    magic, count, seq = struct.unpack_from('<3I', data, 0)
    if magic != RING_MAGIC:
        raise ValueError(f'Ring magic {magic:#x} != P4J1 (not an S115 build, '
                         'or ring never armed, or power was lost)')
    slots = []
    for i in range(min(count, (RING_LEN - 16) // 16)):
        r0, r1, s, tag = struct.unpack_from('<4I', data, 16 + 16 * i)
        slots.append(dict(seq=s, tag=tag, name=TAGS.get(tag, f'tag{tag}'),
                          r0=hex(r0), r1=hex(r1)))
    return dict(ring=hex(RING), count=count, seq=seq, slots=slots)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, default=None, help='save decoded JSON here')
    a = p.parse_args()
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client = DebugClient(camera)
        client.ram_via_words = True
        client.probe()
        data = client.ram(RING, RING_LEN)
    report = decode(data)
    text = json.dumps(report, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + '\n', encoding='utf8')


if __name__ == '__main__':
    main()
