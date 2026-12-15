"""QEMU: who fills the settings value store (0xc24df338..) at boot, and its content after boot.
Write watchpoints on 0x1a0c (0xc24dfbd8), 0x158e (0xc24df5f4), first value 0xc24df338, from reset."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-settings-s156.json')
DUMP = Path(r'Z:/proshivka/emulator/reports/qemu-settings-c24df000-s156.bin')
WATCH = (0xc24dfbd8, 0xc24df5f4, 0xc24df338)
rep = dict(hits=[])
s = Session('probe-settings', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)       # MMU on, RAM mapped
    for a in WATCH:
        rep.setdefault('z2', []).append(r.command(f'Z2,{a:x},4'))
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and len(rep['hits']) < 40:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        for a in WATCH:
            r.command(f'z2,{a:x},4')
        r.send('s'); r.sock.settimeout(10); r.receive()
        rec = dict(packet=packet[:48], pc=regs['r15'], lr=regs['r14'], r=[regs[f'r{i}'] for i in range(4)],
                   v1a0c=r.memory(0xc24dfbd8, 4)[::-1].hex())
        rep['hits'].append(rec)
        print(rec, flush=True)
        for a in WATCH:
            r.command(f'Z2,{a:x},4')
    for a in WATCH:
        r.command(f'z2,{a:x},4')
    data = bytearray()
    while len(data) < 0x54000:
        data += r.memory(0xc24df000 + len(data), 0x800)
    DUMP.write_bytes(bytes(data))
    rep['dump'] = str(DUMP)
finally:
    s.close()
OUT.write_text(json.dumps(rep, indent=1) + '\n', encoding='utf-8')
