"""Pass v3 Russian labels through Z50's original Unicode text routine.

Checks native text-buffer contents and style binding, not GPU font rendering.
"""
import json
import sys
from pathlib import Path
from z50_native import Context, RAM
from build_video_v3 import LABEL
from video_profiles_lab import PROFILES

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'emulator'))
import z50_addresses as a


def main():
    a.audit()
    data = (ROOT / 'output/video-v3/z50-c260-video-v3.experimental.eg.bin').read_bytes()
    ctx = Context(data)
    ctx.map(a.TEXT_SLOTS, 0xe10 + 118 * 16)
    ctx.write(a.TEXT_SLOTS, bytes(0xe10 + 118 * 16))
    cases = []
    for profile, (label, maximum, average) in enumerate(PROFILES):
        slot = 280 + profile
        target = RAM + profile * 0x100
        ctx.write(target, b'\xa5' * 96)
        ctx.word(a.TEXT_SLOTS + slot * 12 + 4, target)
        pointer = ctx.call(LABEL, (profile,))
        ctx.call(a.UNICODE_TEXT, (pointer, slot, a.UNICODE_STYLE))
        expected = label.encode('utf-16-le')
        assert len(expected) <= 48
        assert ctx.read_word(a.TEXT_SLOTS + slot * 12) == len(expected) // 2
        assert ctx.read_word(a.TEXT_SLOTS + slot * 12 + 8) == a.UNICODE_STYLE
        actual = bytes(ctx.u.mem_read(target, len(expected) + 2))
        assert actual == expected + b'\0\0'
        assert bytes(ctx.u.mem_read(target + 64, 32)) == b'\xa5' * 32
        cases.append(dict(profile=profile, label=label, slot=slot, passed=True))
    style = bytes(ctx.u.mem_read(a.TEXT_SLOTS + 0xe10 + a.UNICODE_STYLE * 16, 16))
    assert style[:4] == bytes.fromhex('0f246402')
    report = dict(passed=True, cases=cases, native_unicode_style=a.UNICODE_STYLE,
                  native_helpers_mocked=False, text_buffers_explicit_fixture=True,
                  gpu_font_rendering_verified=False, menu_implemented=False,
                  scope='v3 label getter -> stock Z50 UTF-16 copy/length/style routine')
    (ROOT / 'reports/native-label-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
