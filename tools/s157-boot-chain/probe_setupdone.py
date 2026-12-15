"""QEMU hypothesis test: the power-on screen waits in the first-run setup loop because the restored
setup byte 0xc181d75c+9 is the .data default 1 (camera: 2). Write the camera value at kernel start
(diagnostic input, not a model) and see whether boot continues: power state, pending mask, 0x1a0c, frames."""
import json, struct, sys
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import record_probe                  # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
mode = sys.argv[1] if len(sys.argv) > 1 else 'byte'
OUT = Path(rf'Z:/proshivka/emulator/reports/probe-setupdone-{mode}-s156.json')
CAMERA_D75C = bytes.fromhex('01000000' '05060621' '04020900' '00000000' '00000000')   # camera read, LE words
s = Session(f'probe-setupdone-{mode}', firmware=FW, device_env=z50_input.camera_status_env())
rep = dict(mode=mode, out=str(s.out))
try:
    s.run_to(0x10035708, seconds=240)
    s.run_to(0x1027a51e, seconds=120)          # power-on screen, right before the setup-mode check
    rep['before'] = s.remote.memory(0xc181d75c, 0x14).hex()
    if mode == 'byte':
        record_probe.write(s, 0xc181d75c + 9, b'\x02')
    elif mode == 'block':
        record_probe.write(s, 0xc181d75c + 4, CAMERA_D75C[4:12])
    rep['written'] = s.remote.memory(0xc181d75c, 0x14).hex()
    for t in (20, 20, 20):
        s.run_for(t)
        ctx = s.remote.memory(0xc18bea74, 0x40)
        rep.setdefault('samples', []).append(dict(
            power=list(z50_input.power_state(s)), d75c=s.remote.memory(0xc181d75c, 0x14).hex(),
            ctx28=hex(struct.unpack_from('<I', ctx, 0x28)[0]), ctx08=hex(struct.unpack_from('<I', ctx, 8)[0]),
            screen_substate=s.remote.memory(0xc1824df8 + 0x74, 1).hex(),
            frames=sorted(p.name for p in s.graphics.glob('*'))[-5:]))
        print(rep['samples'][-1], flush=True)
    rep['setting_1a0c'] = z50_input._call(s, 0x10172412, [0x1a0c])
finally:
    s.close()
OUT.write_text(json.dumps(rep, indent=1) + '\n', encoding='utf-8')
print(json.dumps(rep, indent=1))

