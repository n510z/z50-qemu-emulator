"""QEMU: which links of the ctx+0x28 'pending' chain run after kernel start?
0x1006c024 -> 0x10203ae0(mode) -> b.w 0x10165edc (sets +0x28=0xf/6) ; bits cleared by 0x101660f4(bit):
1 @0x10201318, 2 @0x10064xxx, 4 @0x10084xxx, 8 @0x101663c8 ; 0x10169e16 (sets 0x1a0c) needs +0x28==0."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s159-bit2.json')
POINTS = {0x100655b4: 'dispatch', 0x10063fc4: 'post_command', 0x10064100: 'init_callback', 0x10065398: 'mode_callback', 0x1006547a: 'mode2_callback', 0x100643c8: 'bit2_start', 0x100644ca: 'bit2_alt', 0x101660f4: 'clear_bit'}
hits = []
s = Session('probe-s159-bit2', firmware=FW, device_env={**z50_input.camera_status_env(), 'Z50_ORIENTATION_VARIANT': '1', 'Z50_ORIENTATION_MODEL': '1'})
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    counts = {p: 0 for p in POINTS}
    deadline = time.monotonic() + 45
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
        hits.append(dict(t=round(45 - (deadline - time.monotonic()), 1), name=POINTS[pc], pc=hex(pc),
                         lr=regs['r14'], r0=regs['r0'], r1=regs['r1'], packet=packet[:32],
                         message=(r.memory(int(regs['r4'],16),0x20).hex() if pc == 0x100655b4 else None), r2=regs['r2'], bus=(r.memory(int(regs['r1'],16),24).hex() if pc == 0x10118a60 else None), ctx28=r.memory(0xc18bea74 + 0x28, 4)[::-1].hex()))
        print(hits[-1], flush=True)
        r.command(f'z1,{pc:x},2')
        if counts[pc] < 20:      # step off the breakpoint, then re-arm it
            r.send('s'); r.sock.settimeout(10); r.receive()
            r.command(f'Z1,{pc:x},2')
    ctx = r.memory(0xc18bea74, 0x40)
    hits.append(dict(final=dict(p00=ctx[0:4][::-1].hex(), p08=ctx[8:12][::-1].hex(), p28=ctx[0x28:0x2c][::-1].hex()),
                     power=list(z50_input.power_state(s)), d75c=r.memory(0xc181d75c, 0x14).hex(), e508=r.memory(0xc181e508, 0x20).hex(), screen=r.memory(0xc1824df8, 0xb0).hex(), orientation=r.memory(0xc1808efc, 0x34).hex(), orientation_data=r.memory(0xc1d49ac4, 0x240).hex(), lcd=z50_input.lcd(s), provenance=s.provenance))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1, default=str) + '\n', encoding='utf-8')
