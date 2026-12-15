"""QEMU: APPCTL requests 0x040000xx (0x1005da10 r1 code, r2 data; 0x10331860 r0 code) and
0x0502010x notifications (0x1005d426 r1) from boot on. Camera: 0x04000016 -> APPCTL 0x02000002."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-req04-s156.json')
POINTS = {0x1005da10: ('req04', 'r1', 'r2'), 0x10331860: ('req1033', 'r0', 'r2'), 0x1005d426: ('notify05', 'r1', 'r2')}
hits = []
s = Session('probe-req04', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and len(hits) < 300:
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
        name, a, b = POINTS[pc]
        hits.append(dict(t=round(120 - (deadline - time.monotonic()), 1), name=name, code=regs[a], data=regs[b], lr=regs['r14']))
        print(hits[-1], flush=True)
        r.command(f'z1,{pc:x},2')
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command(f'Z1,{pc:x},2')
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1) + '\n', encoding='utf-8')
