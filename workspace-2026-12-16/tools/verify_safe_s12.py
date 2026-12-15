# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify S12 (EG1630SC.BIN): three-row Movie quality page and 0xb04 rates.

Menu checks reuse the v5/v7 native verifiers (rule availability, relocated
rows, 8-bit label slots, setters, page init). Rates and the 0x151c domain are
checked by emulator/test_recording_lab.py. NOT verified: glyph rendering,
RTOS persistence of 0xb04 = 2, recording on hardware.
"""
import json
import sys
import build_z50 as b
import build_safe as s
import build_video_v5 as v5
import verify_video_v5 as vv5
import verify_video_v7 as vv7


def main():
    stock = (b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    step = sys.argv[1] if len(sys.argv) > 1 else 'S12'
    artifact = b.ROOT / ('output/install-safe/EG1630SD.BIN' if step == 'S13' else 'output/install-safe/EG1630SC.BIN')
    image, _ = s.build(stock, step)
    assert s.build(stock, step)[0] == image, 'Build is not reproducible'
    assert artifact.read_bytes() == image, 'Saved artifact differs from verified build'
    report = dict(artifact=str(artifact), sha256=b.sha(image), camera_verified=False,
                  menu_rendered=False, video_recorded=False)
    report['menu_availability'] = vv7.menu_rules(stock, image)
    report['menu_static'] = vv5.static_contracts(stock, image, v5.ASCII_FLAG)
    report['row_label_types'] = vv5.row_types(image, stock, 2)
    report['setters'] = vv5.setters(stock, image)
    report['page_init'] = vv5.page_init(stock, image, s.S12_LABELS, ascii_text=True)
    report['passed'] = True
    (b.ROOT / f'reports/safe-{step.lower()}-verification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print(f'PASS {step} menu: 4K available, 3 rows, ASCII labels, setters, page init. Glyphs NOT verified.')


if __name__ == '__main__':
    main()
