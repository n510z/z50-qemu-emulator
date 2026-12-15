"""QEMU: power-on UI step 0x1027abbc (sets gate byte 0xc181d75c via 0x104175d6 unless screen id == 0xac)
and the sender 0x1027a6a4 -> 0x10289a54 (0x05040016 -> APPCTL 0x02000002)."""
import json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-a364b-s156.json')
POINTS = {a: f'p{a:x}' for a in (0x1027a4d4, 0x1027a4da, 0x1027a4e0, 0x1027a4e4, 0x1027a4e8, 0x1027a4f4, 0x1027a4fa, 0x1027a502, 0x1027a50a, 0x1027a514, 0x1027a51a, 0x1027a51e, 0x1027a522, 0x1027a55c, 0x1027a566, 0x1027a588, 0x102799e2, 0x10279a76)}
hits = []
s = Session('probe-a364b', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    counts = {p: 0 for p in POINTS}
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and len(hits) < 200:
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
        counts[pc] += 1
        rec = dict(t=round(120 - (deadline - time.monotonic()), 1), name=POINTS[pc], r0=regs['r0'], r1=regs['r1'],
                   r4=regs['r4'], lr=regs['r14'], gate=r.memory(0xc181d75c, 1).hex())
        if pc == 0x1027ac02:
            rec['obj_4'] = hex(struct.unpack('<I', r.memory(int(regs['r4'], 16) + 4, 4))[0])
        hits.append(rec)
        print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        if counts[pc] < 2:
            r.send('s'); r.sock.settimeout(10); r.receive()
            r.command(f'Z1,{pc:x},2')
    hits.append(dict(end=True, gate=r.memory(0xc181d75c, 4).hex(), e508=r.memory(0xc181e508, 0x20).hex()))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1) + '\n', encoding='utf-8')



