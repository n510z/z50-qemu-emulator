"""Execute S131's actual display descriptor writer, offline; never touches USB.

This proves MMIO programming and validation only, not hardware scaling or scanout.
The 0x10241706/0x10242186 addresses in the inherited Z30 map are not Z50 entry points.
"""
import hashlib
import json
from pathlib import Path
import struct

from unicorn import UC_HOOK_MEM_WRITE
from z50_native import Context, RAM

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'output/open-gate-s131/EG1630W3.BIN'
SHA = '3899500741aac544bbf758b13d662df1431860b7d0313d7bd127fcc1ec88ddb7'
SOURCE_WRITER = 0x10266c76
TIMING_WRITER = 0x102676f6


def source_case(blob, width, stride):
    c = Context(blob)
    c.map(0x20140000, 0xc000)
    c.write(RAM, struct.pack('<2I', 0x142, 0x4000))
    descriptor = bytearray(28)
    descriptor[0], descriptor[3] = 4, 3
    struct.pack_into('<6H', descriptor, 8, width, 480, stride, stride, 0, 0)
    c.write(RAM + 0x100, descriptor)
    writes = []
    def trace(u, access, address, size, value, data):
        if 0x20140000 <= address < 0x2014c000:
            writes.append(dict(address=hex(address), size=size, value=hex(value)))
    c.u.hook_add(UC_HOOK_MEM_WRITE, trace)
    result = c.call(SOURCE_WRITER, (RAM, RAM + 0x100))
    return dict(width=width, stride=stride, return_value=result, writes=writes,
                source_size=hex(c.read_word(0x20144204)),
                y_stride=c.read_word(0x20144240),
                uv_stride=c.read_word(0x20144250))


def run():
    blob = SOURCE.read_bytes()
    if hashlib.sha256(blob).hexdigest() != SHA:
        raise ValueError('Exact S131 required')
    cases = [source_case(blob, w, s) for w, s in ((720, 768), (600, 768), (601, 768), (720, 767))]
    for case in cases[:2]:
        assert case['return_value'] == 0
        assert case['source_size'] == hex((480 << 16) | case['width'])
        assert case['y_stride'] == case['uv_stride'] == 768
        assert len(case['writes']) == 7
        assert all(int(x['address'], 16) < 0x20144700 for x in case['writes'])
    for case in cases[2:]:
        assert case['return_value'] == 1 and not case['writes']
    return dict(source_sha256=SHA, source_writer=hex(SOURCE_WRITER),
                output_timing_writer=hex(TIMING_WRITER), cases=cases,
                evidence='Native S131 Thumb code including its original validator; fixture supplies descriptor and MMIO RAM.',
                limitations='No pixel engine, IRQ, bus timing or scale behavior modeled. Accepted 600-wide source does NOT prove stretching to 720.',
                conclusion='Source width and memory stride are independent. 720x480 NV12 with stride768 is accepted by native Z50 code.')


if __name__ == '__main__':
    result = run()
    out = ROOT / 'reports/s132/native-display.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(output=str(out), cases=len(result['cases']), outcome='passed')))
