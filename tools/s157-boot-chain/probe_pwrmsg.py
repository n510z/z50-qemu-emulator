"""QEMU: messages reaching the power module handler 0x1023ec84 (msg+0x10 code, +0x14 arg) and the
state struct 0xc2084428 (+4 top state, +8 inner state, +0x28/+0x40 mode bytes) after each one."""
import json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-pwrmsg-s156.json')
HANDLER, SM = 0x1023ec84, 0xc2084428
POINTS = {HANDLER: 'handler', 0x1023ee74: 'can_leave_0', 0x1023f534: 'inner_sm'}
hits = []
s = Session('probe-pwrmsg', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
def sm():
    b = r.memory(SM, 0x48)
    return dict(top=b[4], inner=b[8], flags=hex(struct.unpack_from('<I', b, 0xc)[0]), m28=b[0x28], m40=b[0x40])
try:
    s.run_to(0x10035708, seconds=240)
    hits.append(dict(at='kernel_start', sm=sm()))
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline and len(hits) < 150:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        pc = int(regs['r15'], 16)
        if pc not in POINTS:
            continue
        rec = dict(t=round(150 - (deadline - time.monotonic()), 1), name=POINTS[pc], lr=regs['r14'], sm=sm())
        if pc == HANDLER:
            msg = r.memory(int(regs['r0'], 16), 0x20)
            rec['msg'] = [hex(w) for w in struct.unpack('<8I', msg)]
        hits.append(rec)
        print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command(f'Z1,{pc:x},2')
    hits.append(dict(at='end', sm=sm(), power=list(z50_input.power_state(s))))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1, default=str) + '\n', encoding='utf-8')
