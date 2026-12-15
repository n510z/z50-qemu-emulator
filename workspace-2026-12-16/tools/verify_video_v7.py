# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify v7: "Movie quality" is available in 4K; every other rule unchanged.

Runs the stock menu-availability routine 0x1042294c natively for item 0x4e on
stock and v7. Only UI property reads (UI_GET) are substituted with the given
camera settings. All v6 checks are repeated on the v7 image.
NOT verified: RTOS acceptance of 0xb04 = 2, menu rendering, real recording.
"""
import json
import struct
import build_z50 as b
import build_video_v4 as v4
import build_video_v6 as v6
import build_video_v7 as v7
import verify_video_v2 as v2
import verify_video_v4 as vv4
import verify_video_v5 as vv5
import verify_video_v6 as vv6
from z50_native import Context
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR

UI_GET = 0x1041e0f4
REASON = 0xc181e624
SCENARIOS = (
    ('4K 30p', {0xb01: 2, 0xb02: 2, 0xb03: 0}, False),
    ('4K 24p', {0xb01: 2, 0xb02: 4, 0xb03: 0}, False),
    ('4K + slow motion', {0xb01: 2, 0xb02: 2, 0xb03: 1}, True),
    ('1080p 120', {0xb01: 1, 0xb02: 0, 0xb03: 0}, True),
    ('1080p 100', {0xb01: 1, 0xb02: 1, 0xb03: 0}, True),
    ('1080p 30', {0xb01: 1, 0xb02: 2, 0xb03: 0}, False),
    ('1080p 60 + slow motion', {0xb01: 1, 0xb02: 2, 0xb03: 1}, True),
    ('720p', {0xb01: 0, 0xb02: 0, 0xb03: 0}, False),
)


def availability(data, settings):
    c = Context(data)
    reads = []

    def get(u, address, size, user):
        key = u.reg_read(UC_ARM_REG_R0)
        reads.append(hex(key))
        u.reg_write(UC_ARM_REG_R0, settings[key])
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    c.u.hook_add(UC_HOOK_CODE, get, begin=UI_GET, end=UI_GET)
    disabled = c.call(v7.AVAILABILITY, (v7.QUALITY_ITEM, 0))
    return bool(disabled), c.u.mem_read(REASON, 1)[0], reads


def menu_rules(stock, image):
    cases = []
    for name, settings, disabled_v7 in SCENARIOS:
        s_dis, s_reason, _ = availability(stock, settings)
        p_dis, p_reason, reads = availability(image, settings)
        stock_expected = disabled_v7 or settings[0xb01] == 2
        assert s_dis == stock_expected, (name, 'stock', s_dis, hex(s_reason))
        assert p_dis == disabled_v7, (name, 'v7', p_dis, hex(p_reason))
        if s_dis and settings[0xb01] == 2 and not disabled_v7:
            assert s_reason == v7.RULE_4K
        cases.append(dict(settings=name, stock_greyed=s_dis, stock_reason=hex(s_reason),
                          v7_greyed=p_dis, v7_reason=hex(p_reason) if p_dis else None,
                          properties_read=reads))
    lists_changed = []
    for i in range(0xbe):
        for data in (stock,):
            p, n = struct.unpack_from('<IH', data, v7.ITEMS - b.BASE + i * 8)
        q, m = struct.unpack_from('<IH', image, v7.ITEMS - b.BASE + i * 8)
        assert (p, n) == (q, m)
        if n and b.BASE <= p < b.BASE + len(stock) and stock[p - b.BASE:p - b.BASE + n] != image[p - b.BASE:p - b.BASE + n]:
            lists_changed.append(hex(i))
    assert lists_changed == [hex(v7.QUALITY_ITEM)], lists_changed
    return dict(cases=cases, menu_items_with_changed_rules=lists_changed, substituted=['UI property get'])


def main():
    stock = (b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    artifact = b.ROOT / 'output/video-v7/z50-c260-video-v7.experimental.eg.bin'
    image, manifest = v7.build(stock)
    assert v7.build(stock)[0] == image, 'Build is not reproducible'
    if artifact.exists():
        assert artifact.read_bytes() == image, 'Saved artifact differs from verified build'
    report = dict(artifact=str(artifact), sha256=b.sha(image), camera_verified=False,
                  menu_rendered=False, video_recorded=False,
                  ui_property_accepts_value_2_verified=False)
    report['menu_availability'] = menu_rules(stock, image)
    print('PASS Movie quality available in 4K; slow-motion and 1080p 120/100 rules unchanged', flush=True)

    report['menu_static'] = vv5.static_contracts(stock, image)
    report['row_label_types'] = vv5.row_types(image, stock)
    report['setters'] = vv5.setters(stock, image)
    report['page_init'] = vv5.page_init(stock, image, v6.LABELS)
    c = Context(image)
    c.map(v4.PROPERTY_STORAGE, 4)
    report['records'] = vv6.records(c, stock)
    report['recording_caps'] = vv4.check_caps(c, v4.mode_caps(stock))
    report['quality_callbacks'] = v2.check_quality(c, True)
    report['recorder_configuration'] = v2.check_recorder(c, True)
    report['4k60'] = v2.check_4k60(c)
    report['mux_capacity'] = v2.check_mux_layout(c)
    print(f"PASS v6 checks on v7: {report['records']['cases']} reader cases, menu, caps, recorder", flush=True)

    report['source_guards'] = {}
    for label, data in (('truncated', stock[:-1]), ('changed', bytes([stock[0] ^ 1]) + stock[1:]),
                        ('wrong-model', (b.ROOT / 'firmware/extracted/z30-eg-stock.bin').read_bytes())):
        try:
            v7.build(data)
        except (ValueError, AssertionError):
            report['source_guards'][label] = 'rejected'
        else:
            raise AssertionError('Guard failed: ' + label)
    report['passed'] = True
    (b.ROOT / 'reports/video-v7-verification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print('PASS video-v7 native-function emulation. RTOS UI layer and rendering NOT verified.', flush=True)


if __name__ == '__main__':
    main()
