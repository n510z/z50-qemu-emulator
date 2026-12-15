"""Check Z50 page contracts through native page registration/lookup helpers."""
import json
import struct
import sys
from pathlib import Path
from z50_native import Context

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'emulator'))
import z50_addresses as addresses


def main():
    addresses.audit()
    image = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    ctx = Context(image)
    registry = struct.unpack_from('<I', image, 0x104147d0 - addresses.BASE)[0]
    # The normal UI initialization owns this BSS registry. This bounded test
    # explicitly supplies its zero state, then runs the unmodified registrar.
    ctx.map(registry, 28)
    ctx.write(registry, bytes(28))
    group_base = addresses.QUALITY_OBJECT - addresses.QUALITY_PAGE * 44
    previous = ctx.call(0x10414674, (2, group_base))
    assert previous == 0
    cases = []
    for page_id in range(addresses.QUALITY_PAGE - 2, addresses.QUALITY_PAGE + 3):
        page = ctx.call(addresses.PAGE_GETTER, (2, page_id))
        assert page == group_base + page_id * 44
        assert ctx.read_word(page) == (page_id << 16) | 2
        cases.append(dict(page_id=hex(page_id), address=hex(page), passed=True))
    page = ctx.call(addresses.PAGE_GETTER, (2, addresses.QUALITY_PAGE))
    assert ctx.read_word(page + 16) == 0x1067d8c8
    assert ctx.read_word(page + 40) == 0xc187bd70
    assert ctx.call(addresses.PAGE_GETTER, (7, 0)) == 0
    report = dict(passed=True, cases=cases, invalid_group_returns_null=True,
                  quality_page=hex(addresses.QUALITY_PAGE),
                  fixture='zero BSS registry, native registration of group 2 using scatter-derived object array',
                  native_helpers_mocked=False, camera_boot=False, menu_rendered=False)
    (ROOT / 'reports/menu-address-verification.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
