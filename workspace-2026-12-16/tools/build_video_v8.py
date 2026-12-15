# SPDX-License-Identifier: GPL-3.0-or-later
"""Z50 C2.60 video research build v8: v7 with readable menu labels.

On a real Z50 the v7 UTF-16 labels (row flag 0x2000, UNICODE_TEXT style 117)
rendered as empty boxes. v8 uses the 8-bit text path that ha1vk ships on the
same camera for its English menu labels: row flag 0x200, SET_TEXT 0x10413658,
style 0, ASCII strings. Everything else is identical to v7.
NOT an installable update container; see output/install-v8 for the module.
"""
import argparse
import json
import build_z50 as b
import build_video_v6 as v6
import build_video_v7 as v7

LABELS = {0: 'Low 4K60 FHD24/12',
          1: 'Mid 4K120 FHD48/24',
          2: 'High 4K180 FHD90/60'}


def build(source):
    image, report = v6.build(source, [v7.rule_edit(source)], LABELS, ascii_text=True)
    report.update(artifact_type='integrated decoded EG research image (v8)',
                  label_path='8-bit text slots: row flag 0x200, SET_TEXT 0x10413658, style 0',
                  menu_rule_fix=dict(item=hex(v7.QUALITY_ITEM), list=hex(v7.RULE_LIST)),
                  camera_feedback='v7 installed from EG1630V7.BIN; 4K Movie quality enabled; '
                                  'UTF-16 labels rendered as boxes')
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
