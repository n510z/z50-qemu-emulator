"""S86 MMIO scan: read (FEE2, 16 bytes) only registers the firmware itself writes with constant addresses
(reports/server-research/mmio_flow.jsonl) inside the S86 whitelisted pipeline blocks, then look for 4K
geometry values. Movie mode only; no writes.

  z50_mmio_scan.py plan            list groups per block (no camera)
  z50_mmio_scan.py compare A B     diff two saved scans (JSON from z50_sequence_capture 'mmio' stage)
"""
import argparse, json, struct, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FLOW = ROOT/'reports/server-research/mmio_flow.jsonl'
BLOCKS = (0x2001, 0x2002, 0x2004, 0x2007, 0x2010, 0x2014, 0x2016, 0x2017, 0x2019, 0x201a, 0x201d, 0x2020,
          0x202c, 0x2402, 0x2406, 0x2407, 0x250c, 0x2528, 0x2a10, 0x2a20, 0x2aa0, 0x2aa2, 0x2aa3,
          0x2b00, 0x2b10, 0x2b20)
# Camera 2026-11-04: a 32-bit FEE2 read of 0x20160400 during 4K record dropped USB (0x2016xxxx are byte registers,
# 0x10269402, likely audio/codec). Never read these blocks. 0x2010 was read fine and holds no geometry.
# 0x202c5b00 dropped USB too (2026-11-04, working 4K record).
EXCLUDED = (0x2016, 0x2017, 0x202c)
# Geometry fingerprints: working 4K (4000x2268, stride 6000, out 3840x2160) and the 3440 trial.
TARGETS = {4000: 'W4000', 3999: 'W4000-1', 2268: 'H2268', 2267: 'H2268-1', 6000: 'S6000', 3840: 'W3840',
           3839: 'W3840-1', 2160: 'H2160', 2159: 'H2160-1', 3440: 'W3440', 3439: 'W3440-1', 5168: 'S5168',
           1920: 'W1920', 1080: 'H1080', 1088: 'H1088', 3328: 'W3328',
           2000: 'W4000/2', 1134: 'H2268/2', 1720: 'W3440/2'}


def groups():
    seen = set()
    for line in FLOW.open(encoding='utf8'):
        a = json.loads(line).get('addr_const')
        if a:
            a = int(a, 16)
            if (a >> 16) in BLOCKS and (a >> 16) not in EXCLUDED:
                seen.add(a & ~15)
    by_block = defaultdict(list)
    for g in sorted(seen):
        by_block[g >> 16].append(g)
    return by_block


def pipeline_first():
    return [r for r in ranges() if r[1] >> 16 == 0x2020]


def ranges(block_order=None):
    """z50_sequence_capture snapshot ranges, ordered block by block (pipeline blocks first)."""
    by_block = groups()
    order = block_order or sorted(by_block, key=lambda k: (k >= 0x2100, k not in (0x2020, 0x2019, 0x201a, 0x201d), k))
    return [(f'mmio_{g:08x}', g, 16, 'words') for blk in order for g in by_block.get(blk, [])]


def hits(words):
    out = []
    for addr, value in words.items():
        v = int(value, 16) if isinstance(value, str) else value
        for half, part in (('lo', v & 0xffff), ('hi', v >> 16)):
            if part in TARGETS:
                out.append(dict(address=hex(int(addr, 16) if isinstance(addr, str) else addr), value=hex(v), half=half, match=TARGETS[part]))
    return out


def snapshot_words(report_path, stage):
    r = json.loads(Path(report_path).read_text(encoding='utf8'))
    words = {}
    for s in r['snapshots']:
        if s['stage'] == stage:
            for name, blk in s['blocks'].items():
                if name.startswith('mmio_') and blk.get('complete'):
                    words.update(blk['words'])
    return words


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('plan')
    c = sub.add_parser('compare'); c.add_argument('a'); c.add_argument('b'); c.add_argument('--stage', default='mmio')
    h = sub.add_parser('hits'); h.add_argument('report'); h.add_argument('--stage', default='mmio')
    a = p.parse_args()
    if a.cmd == 'plan':
        by = groups()
        print(json.dumps({hex(k << 16): len(v) for k, v in sorted(by.items())}), 'total groups', sum(map(len, by.values())))
    elif a.cmd == 'hits':
        for x in hits(snapshot_words(a.report, a.stage)):
            print(x)
    else:
        wa, wb = snapshot_words(a.a, a.stage), snapshot_words(a.b, a.stage)
        for addr in sorted(set(wa) & set(wb), key=lambda s: int(s, 16)):
            if wa[addr] != wb[addr]:
                print(addr, wa[addr], '->', wb[addr], [t['match'] for t in hits({addr: wa[addr]})], [t['match'] for t in hits({addr: wb[addr]})])


if __name__ == '__main__':
    main()
