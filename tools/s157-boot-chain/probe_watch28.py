"""QEMU: who writes ctx 0xc18bea74 after .data init (+0x00/+0x08/+0x28/+0x30; camera 0x01000002/2/0/0,
QEMU 0/5/0xf/0x15)? Write watchpoints set at kernel start, stepped over on every hit."""
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-watch-c18bea74-s156.json')
WATCH = (0xc18bea74, 0xc18bea7c, 0xc18bea9c, 0xc18beaa4)
hits = []
s = Session('probe-watch28', firmware=FW, device_env=z50_input.camera_status_env())
try:
    s.run_to(0x10035708, seconds=240)           # kernel start: .data already copied
    for addr in WATCH:
        s.remote.command(f'Z2,{addr:x},4')
    for _ in range(60):
        s.remote.send('c')
        s.remote.sock.settimeout(120)
        try:
            packet = s.remote.receive()
        except socket.timeout:
            s.remote.sock.sendall(b'\x03')
            s.remote.sock.settimeout(5)
            s.remote.receive()
            hits.append(dict(timeout=True))
            break
        regs = s.remote.registers()
        # step over the store with the watchpoints removed, then read the stored value
        for addr in WATCH:
            s.remote.command(f'z2,{addr:x},4')
        s.remote.send('s')
        s.remote.sock.settimeout(10)
        s.remote.receive()
        word = s.remote.memory(0xc18bea74, 0x40)
        val = lambda o: word[o:o + 4][::-1].hex()
        hits.append(dict(packet=packet[:48], pc=regs['r15'], lr=regs['r14'],
                         r=[regs[f'r{i}'] for i in range(8)],
                         after=dict(p00=val(0), p08=val(8), p28=val(0x28), p30=val(0x30))))
        print(hits[-1], flush=True)
        for addr in WATCH:
            s.remote.command(f'Z2,{addr:x},4')
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1, default=str) + '\n', encoding='utf-8')
