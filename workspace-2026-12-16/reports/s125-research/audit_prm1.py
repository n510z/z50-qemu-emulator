"""Offline evidence on the saved S122 image. No camera, QEMU or firmware writes."""
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'emulator')]
import test_open_gate_s89 as quarters
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
import unicorn.arm_const as rc

BASE, P, RET, STACK, DATA = 0x10020000, 0xd038c000, 0x30008000, 0x30000000, 0x30010000
image_path = ROOT / 'output/open-gate-s122/EG1630VW.BIN'
image = image_path.read_bytes()
manifest = json.loads(image_path.with_suffix('.json').read_text(encoding='utf-8'))


class CachedImage:
    def read_bytes(self):
        return image


out = dict(image=str(image_path), sha256=hashlib.sha256(image).hexdigest(),
           evidence='Native Unicorn helpers; not full recording or hardware evidence', quarter=[])
for requested in ((860, 430), (1000, 500)):
    p = quarters.params(*requested)
    d, h22, _ = quarters.run_22(CachedImage(), quarters.CASES['4k'], p)
    e, h24, _ = quarters.run_24(CachedImage(), quarters.CASES['4k'], p)
    row = dict(requested=requested, buffer22=struct.unpack_from('<3H', d, 2), hit22=h22,
               buffer24=struct.unpack_from('<3H', e, 2), eighth24=struct.unpack_from('<3H', e, 0x16), hit24=h24)
    assert row['buffer22'][0] == row['buffer24'][0] == 861 and h22 == h24 == 0
    out['quarter'].append(row)

# Test actual S105 wrapper bytes with a prefilled upstream mode record. The first
# BLX (upstream copy) is explicitly bypassed; the width guards themselves execute.
mode = struct.unpack_from('<I', image, 0x103543c8 - BASE)[0] & ~1
code = list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(image[mode-BASE:mode-BASE+128], mode))
upstream = next(i.address for i in code if i.mnemonic == 'blx')
out['mode'] = dict(entry=hex(mode), upstream_call_bypassed=hex(upstream), cases=[])
for original in (3840, 3248):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for addr, size in ((BASE, (len(image)+4095)&~4095), (P, 4096), (STACK, 0x10000), (DATA, 4096)):
        u.mem_map(addr, size)
    u.mem_write(BASE, image)
    u.mem_write(P, struct.pack('<I', 0x314d5250))
    u.mem_write(P+0xbe0, struct.pack('<2I', 3200, 2000))
    u.mem_write(DATA, struct.pack('<2H', original, 2160))
    u.reg_write(rc.UC_ARM_REG_SP, STACK+0x7000)
    u.reg_write(rc.UC_ARM_REG_LR, RET|1)
    u.reg_write(rc.UC_ARM_REG_R1, DATA)
    def bypass(uc, address, size, _):
        uc.reg_write(rc.UC_ARM_REG_PC, (address+size)|1)
    u.hook_add(UC_HOOK_CODE, bypass, begin=upstream, end=upstream)
    u.emu_start(mode|1, RET, count=150)
    actual = struct.unpack('<2H', u.mem_read(DATA, 4))
    assert actual == ((3200, 2000) if original == 3840 else (3248, 2160))
    out['mode']['cases'].append(dict(original=[original,2160], requested=[3200,2000], actual=actual))

out['archived_runs'] = []
for report in sorted((ROOT/'reports/s125-research/prior-s122').glob('*/report.json')):
    r = json.loads(report.read_text(encoding='utf-8'))
    steps = {item[1]:item[2] for item in r['steps']}
    disarm = steps.get('disarm', {})
    out['archived_runs'].append(dict(run=report.parent.name, arm=r['arm'],
        start=steps.get('StartMovieRecord'), after_disarm=disarm,
        fetch=steps.get('fetch'), regs=steps.get('regs_rec')))

target = ROOT/'reports/s125-research/prm1-native-audit.json'
with target.open('x', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(dict(report=str(target), quarter=out['quarter'], mode=out['mode']), ensure_ascii=False))
