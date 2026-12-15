"""QEMU: who writes 0xc181d75c..+0xc after kernel start (the struct holding the setup byte +9 and the
date fields +4..+0xb)? Write watchpoints; record pc/lr/r0-r3 and the bytes after each store."""
import json, socket, sys
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-d75c-writer-s156.json')
WATCH = (0xc181d75c, 0xc181d760, 0xc181d764)
hits = []
s = Session('probe-d75c', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for a in WATCH:
        r.command(f'Z2,{a:x},4')
    for _ in range(40):
        r.send('c')
        r.sock.settimeout(90)
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            hits.append(dict(timeout=True))
            break
        regs = r.registers()
        for a in WATCH:
            r.command(f'z2,{a:x},4')
        r.send('s'); r.sock.settimeout(10); r.receive()
        rec = dict(packet=packet[:48], pc=regs['r15'], lr=regs['r14'], r=[regs[f'r{i}'] for i in range(4)],
                   after=r.memory(0xc181d75c, 0x10).hex())
        hits.append(rec)
        print(rec, flush=True)
        for a in WATCH:
            r.command(f'Z2,{a:x},4')
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1) + '\n', encoding='utf-8')
