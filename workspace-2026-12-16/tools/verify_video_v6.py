# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify v6: 4K and Full HD bitrate profiles plus the v5 three-row menu.

Executes the integrated reader through the native record entry point for every
mode, quality row and profile input; only the bitrate fields of the intended
groups may differ from stock. Menu and recording checks are reused from v5/v4.
NOT verified: RTOS acceptance of 0xb04 = 2, menu rendering, real recording.
"""
import json
import struct
import build_z50 as b
import build_video_v4 as v4
import build_video_v6 as v6
import verify_video_v2 as v2
import verify_video_v4 as vv4
import verify_video_v5 as vv5
from verify_z50 import MODES
from z50_native import Context, RAM
from unicorn import UC_HOOK_CODE


def group(resolution, fps):
    if resolution == 0 and fps in (2, 3, 4):
        return 0
    if resolution == 1 and fps in (0, 1):
        return 1
    if resolution == 1 and fps in (2, 3, 4):
        return 2
    return None


def records(c, stock):
    seen = set()
    hooks = [c.u.hook_add(UC_HOOK_CODE, lambda u, a, s, d: seen.add(a), begin=x, end=x)
             for x in (b.COPY, v4.APPEND, b.INDEX, 0x10172fb4, v4.GET_PROPERTY)]
    cases, changed = 0, {}
    try:
        for profile in (0, 1, 2, 3, 255, 0xffffffff):
            c.word(v4.PROPERTY_STORAGE, profile)
            selected = profile if profile <= 2 else 1
            for index, (resolution, fps) in enumerate(MODES):
                for quality in (0, 1):
                    mode = bytes([resolution, fps, quality, 0])
                    c.write(RAM, mode)
                    c.write(RAM + 0x100, b'\xa5' * 16 + b'\xcc' * 28 + b'\xa5' * 16)
                    c.call(b.COPY, (RAM, RAM + 0x110))
                    actual = bytes(c.u.mem_read(RAM + 0x100, 60))
                    row = (index * 2 + quality) * 28
                    expected = bytearray(stock[b.TABLE - b.BASE + row:b.TABLE - b.BASE + row + 28])
                    g = group(resolution, fps)
                    if g is not None:
                        maximum, average = v6.PROFILES[selected][g]
                        struct.pack_into('<2I', expected, 20, maximum * 1000000, average * 1000000)
                        changed[(v6.GROUPS[g], selected)] = (maximum, average)
                    assert actual[:16] == b'\xa5' * 16 and actual[-16:] == b'\xa5' * 16
                    assert actual[16:44] == expected, (profile, resolution, fps, quality, actual[16:44].hex())
                    assert actual[16:36] == stock[b.TABLE - b.BASE + row:b.TABLE - b.BASE + row + 20]
                    cases += 1
    finally:
        for hook in hooks:
            c.u.hook_del(hook)
    assert {b.COPY, v4.APPEND, b.INDEX, 0x10172fb4, v4.GET_PROPERTY} <= seen
    return dict(cases=cases, applied={f'{g} profile {p}': f'{m}/{a} Mbit/s'
                                      for (g, p), (m, a) in sorted(changed.items())},
                non_bitrate_fields_identical_to_stock=True, native_helpers_mocked=False)


def main():
    stock = (b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    artifact = b.ROOT / 'output/video-v6/z50-c260-video-v6.experimental.eg.bin'
    image, manifest = v6.build(stock)
    assert v6.build(stock)[0] == image, 'Build is not reproducible'
    if artifact.exists():
        assert artifact.read_bytes() == image, 'Saved artifact differs from verified build'
    report = dict(artifact=str(artifact), sha256=b.sha(image), camera_verified=False,
                  full_emulator=False, menu_rendered=False, video_recorded=False,
                  ui_property_accepts_value_2_verified=False, substituted_services=vv5.STUBS)

    report['menu_static'] = vv5.static_contracts(stock, image)
    report['row_label_types'] = vv5.row_types(image, stock)
    report['setters'] = vv5.setters(stock, image)
    report['page_init'] = vv5.page_init(stock, image, v6.LABELS)
    print('PASS three-row menu with v6 labels', flush=True)

    c = Context(image)
    c.map(v4.PROPERTY_STORAGE, 4)
    report['records'] = records(c, stock)
    print(f"PASS reader: {report['records']['cases']} native record cases", flush=True)
    report['recording_caps'] = vv4.check_caps(c, v4.mode_caps(stock))
    report['quality_callbacks'] = v2.check_quality(c, True)
    report['recorder_configuration'] = v2.check_recorder(c, True)
    report['4k60'] = v2.check_4k60(c)
    report['mux_capacity'] = v2.check_mux_layout(c)
    print('PASS recording caps, quality, recorder, 4K60 absence, MP4 index capacity', flush=True)

    report['source_guards'] = {}
    for label, data in (('truncated', stock[:-1]), ('changed', bytes([stock[0] ^ 1]) + stock[1:]),
                        ('wrong-model', (b.ROOT / 'firmware/extracted/z30-eg-stock.bin').read_bytes())):
        try:
            v6.build(data)
        except (ValueError, AssertionError):
            report['source_guards'][label] = 'rejected'
        else:
            raise AssertionError('Guard failed: ' + label)
    report['passed'] = True
    (b.ROOT / 'reports/video-v6-verification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print('PASS video-v6 native-function emulation. RTOS UI layer and rendering NOT verified.', flush=True)


if __name__ == '__main__':
    main()
