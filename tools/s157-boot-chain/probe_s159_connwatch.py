"""QEMU S159: who writes the lens status block 0xc18bfbf8 (byte 0 = 'lens attached', read by 0x1015dbf8)?
Watchpoint armed from reset (before the kernel), not only after kernel start. Camera: byte 0 = 1."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s159-connwatch.json')
hits = []
s = Session('probe-s159-connwatch', firmware=FW, device_env={**z50_input.camera_status_env(), 'Z50_ORIENTATION_VARIANT': '1', 'Z50_ORIENTATION_MODEL': '1', 'Z50_EXMCU_LENS_ACK': '1'})
r = s.remote
try:
    assert r.command('Z2,c18bfbf8,4') == 'OK'
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline and len(hits) < 60:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        hits.append(dict(t=round(150 - (deadline - time.monotonic()), 1), packet=packet[:40], pc=regs['r15'],
                         lr=regs['r14'], r0=regs['r0'], r1=regs['r1'], r2=regs['r2'],
                         val=r.memory(0xc18bfbf8, 4).hex(), stack=r.memory(int(regs['r13'], 16), 0x40).hex()))
        print(hits[-1], flush=True)
        r.command('z2,c18bfbf8,4')
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command('Z2,c18bfbf8,4')
    hits.append(dict(final=r.memory(0xc18dd598, 0x60).hex(), provenance=s.provenance))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1, default=str) + '\n', encoding='utf-8')

