"""QEMU probe: with the camera power-on MCU status, does the firmware reach the init that sets setting 0x1a0c
(0x10169e16 -> setter at 0x1016a21e) and what are the setting and its context afterwards?"""
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-1a0c-s156.json')
report = {}
mode = sys.argv[1] if len(sys.argv) > 1 else 'state'
s = Session(f'probe-1a0c-{mode}', firmware=FW, device_env=z50_input.camera_status_env())
try:
    if mode == 'reach':
        for name, address in (('callerA_101fab98', 0x101fab98), ('callerB_101fe3f8', 0x101fe3f8),
                              ('init_10169e16', 0x10169e16), ('set_1a0c_1016a21e', 0x1016a21e)):
            try:
                s.run_to(address, seconds=120)
                report[name] = dict(reached=True, regs={k: s.remote.registers()[k] for k in ('r0', 'r1', 'r2', 'r14', 'r15')})
            except Exception as e:
                report[name] = dict(reached=False, error=str(e)[:200])
                break
    else:
        s.run_to(0x100531bc, seconds=240)
        s.run_for(25)
        report['power_state'] = list(z50_input.power_state(s))
        report['setting_1a0c'] = z50_input._call(s, 0x10172412, [0x1a0c])
        report['setting_158e'] = z50_input._call(s, 0x10172412, [0x158e])
        ctx = s.remote.memory(0xc18bea74, 0x80)
        report['ctx_c18bea74'] = {hex(o): hex(struct.unpack_from('<I', ctx, o)[0]) for o in range(0, 0x80, 4)}
        report['appctl_138'] = hex(struct.unpack('<I', s.remote.memory(0xc181b090 + 0x138, 4))[0])
finally:
    s.close()
OUT.with_name(OUT.stem + f'-{mode}.json').write_text(json.dumps(report, indent=1, default=str) + '\n', encoding='utf-8')
print(json.dumps(report, indent=1, default=str))
