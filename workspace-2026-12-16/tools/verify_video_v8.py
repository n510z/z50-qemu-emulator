# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify v8: v7 behaviour with ASCII labels on the 8-bit text-slot path.

Same native checks as v7; labels are written by the stock SET_TEXT routine and
the stock row-draw classifier must see the three rows as type 2 (8-bit slots).
NOT verified: menu rendering (glyphs), RTOS acceptance of 0xb04 = 2, recording.
"""
import json
import build_z50 as b
import build_video_v4 as v4
import build_video_v5 as v5
import build_video_v8 as v8
import verify_video_v2 as v2
import verify_video_v4 as vv4
import verify_video_v5 as vv5
import verify_video_v6 as vv6
import verify_video_v7 as vv7
from z50_native import Context


def main():
    stock = (b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    artifact = b.ROOT / 'output/video-v8/z50-c260-video-v8.experimental.eg.bin'
    image, manifest = v8.build(stock)
    assert v8.build(stock)[0] == image, 'Build is not reproducible'
    if artifact.exists():
        assert artifact.read_bytes() == image, 'Saved artifact differs from verified build'
    report = dict(artifact=str(artifact), sha256=b.sha(image), camera_verified=False,
                  menu_rendered=False, video_recorded=False,
                  ui_property_accepts_value_2_verified=False)
    report['menu_availability'] = vv7.menu_rules(stock, image)
    report['menu_static'] = vv5.static_contracts(stock, image, v5.ASCII_FLAG)
    report['row_label_types'] = vv5.row_types(image, stock, 2)
    report['setters'] = vv5.setters(stock, image)
    report['page_init'] = vv5.page_init(stock, image, v8.LABELS, ascii_text=True)
    print('PASS menu: 4K available, 3 rows as 8-bit text slots, ASCII labels written by SET_TEXT', flush=True)

    c = Context(image)
    c.map(v4.PROPERTY_STORAGE, 4)
    report['records'] = vv6.records(c, stock)
    report['recording_caps'] = vv4.check_caps(c, v4.mode_caps(stock))
    report['quality_callbacks'] = v2.check_quality(c, True)
    report['recorder_configuration'] = v2.check_recorder(c, True)
    report['4k60'] = v2.check_4k60(c)
    report['mux_capacity'] = v2.check_mux_layout(c)
    print(f"PASS video: {report['records']['cases']} reader cases, caps, recorder", flush=True)

    report['source_guards'] = {}
    for label, data in (('truncated', stock[:-1]), ('changed', bytes([stock[0] ^ 1]) + stock[1:]),
                        ('wrong-model', (b.ROOT / 'firmware/extracted/z30-eg-stock.bin').read_bytes())):
        try:
            v8.build(data)
        except (ValueError, AssertionError):
            report['source_guards'][label] = 'rejected'
        else:
            raise AssertionError('Guard failed: ' + label)
    report['passed'] = True
    (b.ROOT / 'reports/video-v8-verification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print('PASS video-v8 native-function emulation. Glyph rendering NOT verified.', flush=True)


if __name__ == '__main__':
    main()
