# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify v5: three-row quality menu on top of the v4 video changes.

Executes real Z50 ARM code in the bounded Unicorn fixture. Substitutions are
limited to RTOS/UI services that cannot run without a booted camera and are
listed in the report: UI property get/set, the menu-mode query and the two row
selection calls (captured as sinks). Row classification, both setters, the new
page init and the stock UNICODE_TEXT routine execute unmodified.
NOT verified: RTOS acceptance/persistence of 0xb04 = 2, menu rendering.
"""
import json
import struct
import sys
import build_z50 as b
import build_video_v4 as v4
import build_video_v5 as v5
import verify_video_v2 as v2
import verify_video_v3 as v3
import verify_video_v4 as vv4
from video_profiles_lab import PROFILES
from z50_native import Context, RAM
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, \
    UC_ARM_REG_R5, UC_ARM_REG_PC, UC_ARM_REG_LR, UC_ARM_REG_SP

sys.path.insert(0, str(b.ROOT / 'emulator'))
import z50_addresses as a

ROW_DRAW_LABEL, ROW_DRAW_DONE = 0x1041b758, 0x1041b794
STUBS = ('UI property get', 'UI property set', 'menu mode query', 'row cursor select',
         'row current select')


def words(data, address, count):
    return struct.unpack_from(f'<{count}I', data, address - b.BASE)


def static_contracts(stock, image, text_flag=v5.TEXT_FLAG):
    assert words(image, v5.METADATA, 6) == (0x1008, 0x11289770, 0x11180668, v5.ROWS, v5.EVENTS, 0x20003)
    assert words(image, v5.EVENTS, 3) == (*v5.STOCK_TABLES, v5.TABLE)
    assert words(image, v5.VTABLE, 1) == (v5.INIT | 1,)
    # Untouched stock tables stay byte-identical; only references moved.
    for start, size in ((v5.STOCK_ROWS, 56), (v5.STOCK_EVENTS, 8), (v5.STOCK_TABLES[0], 0x1e0)):
        assert image[start - b.BASE:start - b.BASE + size] == stock[start - b.BASE:start - b.BASE + size]
    rows = []
    for position, value in enumerate(v5.ROW_VALUES):
        row = list(words(image, v5.ROWS + position * 28, 7))
        if value != 2:
            stock_row = list(words(stock, v5.STOCK_ROWS + (0 if value == 1 else 1) * 28, 7))
            assert row[1:4] + row[5:] == stock_row[1:4] + stock_row[5:]
            assert row[4] == stock_row[4] | text_flag
        assert row[0] == v5.SLOTS[value] and row[6] == v5.ROW_IDS[value]
        rows.append(dict(position=position, value=value, row=[hex(x) for x in row]))
    original = stock[v5.STOCK_TABLES[0] - b.BASE:v5.STOCK_TABLES[1] - b.BASE]
    table = image[v5.TABLE - b.BASE:v5.TABLE - b.BASE + len(original)]
    changed = [i for i in range(len(original) // 16) if original[i * 16:i * 16 + 16] != table[i * 16:i * 16 + 16]]
    assert changed == [6, 7, 12]
    for i in changed:
        assert words(image, v5.TABLE + i * 16, 4) == (words(stock, v5.STOCK_TABLES[0] + i * 16, 1)[0],
                                                      v5.SETTER | 1, 0, 0x3a5)
    return dict(metadata_rows=3, rows=rows, event_entries_retargeted=changed,
                stock_tables_unchanged=True, vtable_init=hex(v5.INIT))


def row_types(image, stock, label_type=3):
    """Run the stock row-draw label classifier on each row record."""
    out = []
    for data, base, count, label in ((stock, v5.STOCK_ROWS, 2, 'stock'), (image, v5.ROWS, 3, 'v5')):
        c = Context(data)
        for position in range(count):
            c.write(RAM, bytes(0x40))
            c.u.reg_write(UC_ARM_REG_R5, base + position * 28)
            c.u.reg_write(UC_ARM_REG_R4, RAM)
            c.u.reg_write(UC_ARM_REG_SP, 0x600f0000)
            c.u.emu_start(ROW_DRAW_LABEL | 1, ROW_DRAW_DONE, count=200)
            assert c.u.reg_read(UC_ARM_REG_PC) == ROW_DRAW_DONE
            row_id, kind, value = c.read_word(RAM), c.read_word(RAM + 0xc), c.read_word(RAM + 8)
            out.append(dict(image=label, position=position, row_id=hex(row_id),
                            label_type=kind, label_value=hex(value)))
    assert [r['label_type'] for r in out] == [1, 1] + [label_type] * 3
    return out


def services(c, value=0, mode=0):
    calls = []

    def stub(u, address, size, user):
        r0, r1, r2 = (u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        result = 1
        if address == v5.UI_GET:
            calls.append(('get', hex(r0)))
            result = value
        elif address == v5.UI_SET:
            calls.append(('set', hex(r0), r1))
        elif address == v5.MODE_QUERY:
            result = mode
        else:
            calls.append(('select' if address == v5.SELECT_CURSOR else 'current', r0, hex(r1), r2))
        u.reg_write(UC_ARM_REG_R0, result)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
    hooks = [c.u.hook_add(UC_HOOK_CODE, stub, begin=x, end=x)
             for x in (v5.UI_GET, v5.UI_SET, v5.MODE_QUERY, v5.SELECT_CURSOR, v5.SELECT_CURRENT)]
    return calls, hooks


def setters(stock, image):
    out = {}
    for name, data, address, expected in (('stock_high', stock, v5.SET_HIGH, 1),
                                          ('stock_normal', stock, 0x10429cca, 0),
                                          ('v5_third', image, v5.SETTER, 2)):
        c = Context(data)
        calls, hooks = services(c)
        c.call(address)
        assert calls == [('set', hex(v5.QUALITY), expected)], (name, calls)
        out[name] = calls[0][2]
    return out


def text_fixture(c):
    c.map(a.TEXT_SLOTS, 0xe10 + 128 * 16)
    c.write(a.TEXT_SLOTS, bytes(0xe10 + 128 * 16))
    for slot in v5.SLOTS.values():
        c.word(a.TEXT_SLOTS + slot * 12 + 4, RAM + 0x800 + slot * 0x40)
        c.write(RAM + 0x800 + slot * 0x40, b'\xa5' * 0x40)


def page_init(stock, image, label_texts=v5.LABELS, ascii_text=False):
    page = a.QUALITY_OBJECT
    cases = []
    for value in (0, 1, 2, 3):
        for mode in (0, 1):
            results = {}
            for label, data, entry in (('stock', stock, v5.QUALITY_INIT), ('v5', image, v5.INIT)):
                c = Context(data)
                text_fixture(c)
                calls, hooks = services(c, value, mode)
                c.call(entry, (page,))
                selects = [x for x in calls if x[0] != 'get']
                assert calls[0] == ('get', hex(v5.QUALITY))
                results[label] = selects
                if label == 'v5':
                    labels = {}
                    for row_value, slot in v5.SLOTS.items():
                        text = label_texts[row_value]
                        if ascii_text:
                            raw = bytes(c.u.mem_read(RAM + 0x800 + slot * 0x40, len(text) + 1))
                            assert raw == text.encode('ascii') + b'\0', (slot, raw)
                            style = v5.ASCII_STYLE
                        else:
                            raw = bytes(c.u.mem_read(RAM + 0x800 + slot * 0x40, len(text) * 2))
                            assert raw.decode('utf-16-le') == text, (slot, raw)
                            style = v5.UNICODE_STYLE
                        assert c.read_word(a.TEXT_SLOTS + slot * 12) == len(text)
                        assert c.read_word(a.TEXT_SLOTS + slot * 12 + 8) == style
                        labels[hex(slot)] = text
            expected_id = v5.ROW_IDS[value if value in (0, 2) else 1]
            want = ([] if mode == 1 else [('select', page, hex(expected_id), 0)]) + \
                   [('current', page, hex(expected_id), 1)]
            # The r2 seen by the cursor call is whatever init left there; compare id/page only.
            got = [(k, p, i, r2) if k == 'current' else (k, p, i, 0) for k, p, i, r2 in results['v5']]
            assert got == want, (value, mode, results['v5'])
            if value in (0, 1, 3):
                stock_got = [(k, p, i, r2) if k == 'current' else (k, p, i, 0)
                             for k, p, i, r2 in results['stock']]
                assert stock_got == got, ('stock-equivalence', value, mode)
            cases.append(dict(ui_value=value, menu_mode=mode, selected_row=hex(expected_id),
                              matches_stock=value != 2, labels_written=labels))
    return cases


def main():
    stock = (b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    artifact = b.ROOT / 'output/video-v5/z50-c260-video-v5.experimental.eg.bin'
    image, manifest = v5.build(stock)
    assert v5.build(stock)[0] == image, 'Build is not reproducible'
    if artifact.exists():
        assert artifact.read_bytes() == image, 'Saved artifact differs from verified build'
    report = dict(artifact=str(artifact), sha256=b.sha(image), camera_verified=False,
                  full_emulator=False, menu_rendered=False, video_recorded=False,
                  ui_property_accepts_value_2_verified=False, substituted_services=STUBS)

    report['menu_static'] = static_contracts(stock, image)
    report['row_label_types'] = row_types(image, stock)
    report['setters'] = setters(stock, image)
    report['page_init'] = page_init(stock, image)
    print('PASS three-row quality menu: tables, row types, setters, init, UTF-16 labels', flush=True)

    c = Context(image)
    c.map(v4.PROPERTY_STORAGE, 4)
    report['records'] = v3.records(c, stock)
    report['reader_labels'] = [c.call(v4.LABEL, (value,)) for value in (0, 1, 2)]
    report['recording_caps'] = vv4.check_caps(c, v4.mode_caps(stock))
    report['quality_callbacks'] = v2.check_quality(c, True)
    report['recorder_configuration'] = v2.check_recorder(c, True)
    report['4k60'] = v2.check_4k60(c)
    report['mux_capacity'] = v2.check_mux_layout(c)
    print('PASS v4 video behaviour unchanged in v5', flush=True)

    report['source_guards'] = {}
    for label, data in (('truncated', stock[:-1]), ('changed', bytes([stock[0] ^ 1]) + stock[1:]),
                        ('wrong-model', (b.ROOT / 'firmware/extracted/z30-eg-stock.bin').read_bytes())):
        try:
            v5.build(data)
        except (ValueError, AssertionError):
            report['source_guards'][label] = 'rejected'
        else:
            raise AssertionError('Guard failed: ' + label)
    report['passed'] = True
    (b.ROOT / 'reports/video-v5-verification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print('PASS video-v5 native-function emulation. RTOS UI layer and rendering NOT verified.', flush=True)


if __name__ == '__main__':
    main()
