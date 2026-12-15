# SPDX-License-Identifier: GPL-3.0-or-later
"""Unicorn check of the S8 4K-normal hook against the stock record reader.

Runs the patched entry 0x103543c4 (jump -> appended hook -> native INDEX,
memcpy and property getter) for every resolution/fps/quality the stock
selector knows, with property 0x151c = 0 and 1, and compares each
28-byte record with what the stock reader returns from the same image's
table. Only 4K with 0x151c == 0 may differ, and only in the bitrate pair.
No sensor, encoder, RTOS or SD model.
"""
import json
import struct
import sys
import build_z50 as b
import build_safe as s
from z50_native import Context, RAM

PROPERTY_STORAGE = 0xc24df40c


def stock_record(image, mode):
    """Stock reader semantics: INDEX(mode) then the 28-byte table row."""
    c = Context(image[:b.COPY - b.BASE] + bytes.fromhex(b.COPY_PREFIX.hex()) +
                image[b.COPY - b.BASE + len(b.COPY_PREFIX):])
    c.write(RAM, bytes(mode))
    c.call(b.COPY, (RAM, RAM + 0x100))
    return bytes(c.u.mem_read(RAM + 0x100, 28))


def main():
    image = (b.ROOT / 'output/install-safe/EG1630S8.BIN').read_bytes()
    expected_image, _ = s.build((b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes(), 'S8')
    assert image == expected_image, 'Artifact differs from a fresh build'
    normal = struct.pack('<2I', *(n * 1000000 for n in s.FOUR_K_RATES['normal']))
    cases, changed = [], 0
    for res, fpss in ((0, range(2, 5)), (1, range(0, 7)), (2, range(0, 2))):
        for fps in fpss:
            for quality in (0, 1):
                mode = (res, fps, quality)
                want_stock = stock_record(image, mode)
                for prop in (0, 1):
                    c = Context(image)
                    c.map(PROPERTY_STORAGE, 4)
                    c.word(PROPERTY_STORAGE, prop)
                    c.write(RAM, bytes(mode))
                    c.write(RAM + 0xfc, b'\xa5' * 4)
                    c.write(RAM + 0x100 + 28, b'\x5a' * 4)
                    ret = c.call(b.COPY, (RAM, RAM + 0x100))
                    got = bytes(c.u.mem_read(RAM + 0x100, 28))
                    assert ret == RAM + 0x100
                    assert bytes(c.u.mem_read(RAM + 0xfc, 4)) == b'\xa5' * 4
                    assert bytes(c.u.mem_read(RAM + 0x11c, 4)) == b'\x5a' * 4
                    want = want_stock
                    if res == 0 and prop == 0:
                        want = want_stock[:20] + normal
                    assert got == want, (mode, prop, got.hex(), want.hex())
                    changed += got != want_stock
                    cases.append(dict(mode=list(mode), property=prop,
                                      maximum_mbps=struct.unpack_from('<I', got, 20)[0] / 1e6,
                                      average_mbps=struct.unpack_from('<I', got, 24)[0] / 1e6))
    report = dict(artifact=b.sha(image), cases=len(cases), overridden=changed,
                  rule='4K and 0x151c == 0 -> 144/120; everything else identical to the stock reader',
                  results=cases, camera_verified=False, recording_started=None, video_recorded=False,
                  scope='isolated mode-row reader only; no recording-start, sensor, encoder or SD test',
                  next_test='emulator/recording_lab.py')
    out = b.ROOT / 'reports/safe-s8-verification.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('artifact', 'cases', 'overridden')}))


if __name__ == '__main__':
    sys.exit(main())
