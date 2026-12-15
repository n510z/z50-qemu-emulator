# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify v4: integrated bitrate reader + per-mode structural recording caps.

Executes real Z50 ARM functions in the bounded Unicorn fixture. No sensor,
encoder, RTOS, SD card, menu rendering or full boot. Confirms:
  * the three 4K bitrate profiles are produced by the native record reader,
  * the native duration function returns each raised per-mode cap, and
  * every cap stays within the native 216000-frame MP4 index ceiling.
"""
import json
import struct
import build_z50 as b
import build_video_v4 as v4
import verify_video_v2 as v2
import verify_video_v3 as v3
from verify_z50 import MODES
from video_profiles_lab import PROFILES
from z50_native import Context, RAM


def check_caps(c, caps):
    out = []
    for (resolution, fps), (cap_ms, num, den, seconds) in caps.items():
        for quality in (0, 1):
            # Huge free space so the per-mode time cap, not capacity, is binding.
            actual = v2.duration(c, resolution, fps, quality, free=4 * 10**12)
            assert actual == cap_ms, (resolution, fps, quality, actual, cap_ms)
        frames = seconds * num // den
        assert frames <= v4.FRAME_CAPACITY, (resolution, fps, frames)
        out.append(dict(resolution=resolution, fps_id=fps, fps=round(num / den, 2),
                        cap_seconds=seconds, cap_minutes=round(seconds / 60, 1),
                        frames_at_cap=frames, index_capacity=v4.FRAME_CAPACITY))
    # Small-card path must still shrink below the raised cap via real estimator.
    small = v2.duration(c, 0, 2, 0, free=8 * 1024**3)
    assert 0 < small < caps[(0, 2)][0], small
    # Slow-motion and invalid-media behaviour is untouched.
    assert v2.duration(c, 1, 2, slow=1) == 180000
    assert v2.duration(c, media_valid=0) == 0
    return dict(modes=out, eight_gib_4k30_ms=small, slow_motion_unchanged=True,
                invalid_media_returns_zero=True, native_helpers_mocked=False)


def main():
    stock = (b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    artifact = b.ROOT / 'output/video-v4/z50-c260-video-v4.experimental.eg.bin'
    image, manifest = v4.build(stock)
    assert v4.build(stock)[0] == image, 'Build is not reproducible'
    if artifact.exists():
        assert artifact.read_bytes() == image, 'Saved artifact differs from verified build'

    c = Context(image)
    c.map(v4.PROPERTY_STORAGE, 4)
    caps = v4.mode_caps(stock)

    report = dict(artifact=str(artifact), sha256=b.sha(image), camera_verified=False,
                  full_emulator=False, menu_rendered=False, menu_has_three_choices=False,
                  video_recorded=False, four_k_60_exists=False)
    report['records'] = v3.records(c, stock)

    report['labels'] = []
    for value in (0, 1, 2, 3, 255, 0xffffffff):
        address = c.call(v4.LABEL, (value,))
        label = bytes(c.u.mem_read(address, 50)).decode('utf-16-le').split('\0', 1)[0]
        assert label == PROFILES[value if value <= 2 else 1][0]
        report['labels'].append(dict(input=value, label=label))
    print('PASS integrated reader and bitrate labels', flush=True)

    report['recording_caps'] = check_caps(c, caps)
    print('PASS per-mode recording caps within frame-index ceiling', flush=True)

    report['quality_callbacks'] = v2.check_quality(c, True)
    report['recorder_configuration'] = v2.check_recorder(c, True)
    report['4k60'] = v2.check_4k60(c)
    report['mux_capacity'] = v2.check_mux_layout(c)

    report['source_guards'] = {}
    for label, data in (('truncated', stock[:-1]), ('changed', bytes([stock[0] ^ 1]) + stock[1:]),
                        ('wrong-model', (b.ROOT / 'firmware/extracted/z30-eg-stock.bin').read_bytes())):
        try:
            v4.build(data)
        except (ValueError, AssertionError):
            report['source_guards'][label] = 'rejected'
        else:
            raise AssertionError('Guard failed: ' + label)

    report['passed'] = True
    (b.ROOT / 'reports/video-v4-verification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('PASS video-v4 native-function emulation. Full camera/UI/recording NOT verified.', flush=True)


if __name__ == '__main__':
    main()
