# SPDX-License-Identifier: GPL-3.0-or-later
"""Z50 C2.60 video research build v7: v6 plus the 4K menu-availability fix.

"Movie quality" (menu item 0x4e) is greyed by the rule list consulted through
0x1042294c, independent of the property callback v2-v6 unlock. Its list
[0x48, 0x45, 0x46] includes rule 0x48 ("frame size 0xb01 == 2", i.e. 4K), used
by no other item. v7 replaces that byte with 0x45 (slow motion on), already in
the list, so the remaining rules (slow motion, 1080p 120/100) are unchanged.
NOT an installable update container; see output/install-v7 for the module.
"""
import argparse
import json
import struct
import build_z50 as b
import build_video_v6 as v6

AVAILABILITY = 0x1042294c
ITEMS = 0x109177f0
QUALITY_ITEM = 0x4e
RULE_LIST = 0x10917723
RULE_4K, RULE_SLOW, RULE_FAST_1080 = 0x48, 0x45, 0x46


def rule_edit(source):
    entry = struct.unpack_from('<IH', source, ITEMS - b.BASE + QUALITY_ITEM * 8)
    if entry != (RULE_LIST, 3):
        raise ValueError('Unexpected Movie quality rule list binding')
    if source[RULE_LIST - b.BASE:RULE_LIST - b.BASE + 3] != bytes([RULE_4K, RULE_SLOW, RULE_FAST_1080]):
        raise ValueError('Unexpected Movie quality rules')
    users = [i for i in range(0xbe)
             for p, c in [struct.unpack_from('<IH', source, ITEMS - b.BASE + i * 8)]
             if c and b.BASE <= p < b.BASE + len(source) and RULE_4K in source[p - b.BASE:p - b.BASE + c]]
    if users != [QUALITY_ITEM]:
        raise ValueError('4K rule is shared with other menu items')
    return b.Edit(RULE_LIST - b.BASE, bytes([RULE_4K]), bytes([RULE_SLOW]),
                  'Movie quality: drop menu rule 0x48 (4K)')


def build(source):
    image, report = v6.build(source, [rule_edit(source)])
    report.update(artifact_type='integrated decoded EG research image (v7)',
                  menu_rule_fix=dict(item=hex(QUALITY_ITEM), list=hex(RULE_LIST),
                                     stock=[hex(RULE_4K), hex(RULE_SLOW), hex(RULE_FAST_1080)],
                                     patched=[hex(RULE_SLOW), hex(RULE_SLOW), hex(RULE_FAST_1080)]))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=b.Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        raise ValueError('Refusing to overwrite existing output')
    image, report = build((b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
