"""Decode the S82/S82c wide IMP IRQ journal from a z50_sequence_capture folder. Files only.

Entry (64 B): tag<<24|group, status, state 0xc1801ce0, dual, IMP0 +0x18 +0x28 +0x7c +0xa4 +0x360,
IMP1 same, svc 0xc180afd8, resizer lines. Count (OVR+0x24) is reserved before the store, so the last
entry may be partial; reads across cores are not atomic.
"""
import argparse, json, struct
from pathlib import Path

TAGS = {0: 'IMP0', 1: 'IMP1 single', 2: 'IMP1 dual'}
DONE = 0x14a0000
FILL = {0x55555555, 0xaaaaaaaa}


def progress(word):
    return dict(lines=word >> 16, tile_width=word & 0xffff)


def decode_entry(i, w):
    imp = lambda u: dict(zip(('r18', 'r28', 'r7c', 'ra4'), (hex(x) for x in w[4+u*5:8+u*5])), progress=progress(w[8+u*5]))
    return dict(index=i, callback=TAGS.get(w[0] >> 24, hex(w[0] >> 24)), group=w[0] & 0xff,
                status=hex(w[1]), done_bits=hex(w[1] & DONE), all_done=(w[1] & DONE) == DONE,
                state=hex(w[2]), dual=w[3], imp0=imp(0), imp1=imp(1), svc_started=w[14], resizer_lines=w[15])


def decode(folder, stage):
    snap = folder/f'{stage}-log2.bin'; ovr = folder/f'{stage}-ovr.bin'
    if not snap.exists():
        return None
    count = struct.unpack_from('<I', ovr.read_bytes(), 0x24)[0] if ovr.exists() else None
    first = 0   # tail reads start at the block address recorded by z50_sequence_capture
    rep = folder/'report.json'
    if rep.exists():
        for s in json.loads(rep.read_text(encoding='utf8')).get('snapshots', []):
            blk = s.get('blocks', {}).get('log2')
            if s.get('stage') == stage and blk:
                first = (int(blk['address'], 16) - 0xd0388000) // 64
    data = snap.read_bytes(); n = len(data)//64
    entries = []
    for k in range(n):
        i = first + k
        if count is not None and i >= count:
            break
        w = struct.unpack_from('<16I', data, k*64)
        if set(w) <= FILL:
            entries.append(dict(index=i, unwritten=True)); continue
        entries.append(decode_entry(i, w))
    if entries and count is not None and entries[-1]['index'] == count-1:
        entries[-1]['potentially_partial'] = True
    return dict(stage=stage, count=count, first_index=first, read_entries=n,
                truncated=count is not None and first > 0, entries=entries)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = dict(kind='s82_wide_irq_journal', folder=str(a.folder), atomic=False, causal=False,
               stages=[x for x in (decode(a.folder, s) for s in ('early-log', 'irq-before-stop')) if x])
    a.output.write_text(json.dumps(out, indent=1), encoding='utf8')
    for st in out['stages']:
        print(f"== {st['stage']}: count {st['count']}, read {st['read_entries']}, truncated {st['truncated']}")
        for e in st['entries']:
            if e.get('unwritten'):
                print(f"  #{e['index']} unwritten"); continue
            print(f"  #{e['index']} {e['callback']} g{e['group']} st={e['status']} done={e['done_bits']} "
                  f"state={e['state']} dual={e['dual']} "
                  f"IMP0 18={e['imp0']['r18']} 28={e['imp0']['r28']} 7c={e['imp0']['r7c']} a4={e['imp0']['ra4']} "
                  f"{e['imp0']['progress']['lines']}x{e['imp0']['progress']['tile_width']} | "
                  f"IMP1 18={e['imp1']['r18']} a4={e['imp1']['ra4']} "
                  f"{e['imp1']['progress']['lines']}x{e['imp1']['progress']['tile_width']} rs={e['resizer_lines']}")


if __name__ == '__main__': main()
