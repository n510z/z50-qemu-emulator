"""QEMU: power-on screen 0xc1824df8 sub-state (+0x74) and the events routed to it (0x10464e80 obj, event, arg)."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-substate-s156.json')
OBJ = 0xc1824df8
POINTS = {0x10464e80: 'dispatch', 0x10464e6a: 'set_substate', 0x1027a364: 'start_1027a364', 0x1027a6a4: 'sender_fn',
          0x1027abbc: 'ui_power_step'}
hits = []
s = Session('probe-substate', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    deadline = time.monotonic() + 150
    other = 0
    while time.monotonic() < deadline and len(hits) < 200 and other < 5000:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        pc = int(regs['r15'], 16)
        if pc in POINTS:
            r0 = int(regs['r0'], 16)
            if pc in (0x10464e80, 0x10464e6a) and r0 != OBJ:
                other += 1
            else:
                rec = dict(t=round(150 - (deadline - time.monotonic()), 1), name=POINTS[pc], r0=regs['r0'],
                           r1=regs['r1'], r2=regs['r2'], lr=regs['r14'], substate=r.memory(OBJ + 0x74, 1).hex())
                hits.append(rec)
                print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command(f'Z1,{pc:x},2')
    hits.append(dict(end=True, other_objects=other, substate=r.memory(OBJ + 0x74, 1).hex(),
                     gate=r.memory(0xc181d75c, 1).hex()))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1) + '\n', encoding='utf-8')
