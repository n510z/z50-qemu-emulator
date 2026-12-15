"""QEMU S157: trace the startup window handler 0x101fe95c (ctx 0xc2387bc0) with the model boot frames;
where does it go after setting 0x3400 = 1, and who should close the window (result 0xc18bd0e0, flag 0x200)."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s158-battery.json')
POINTS = {0x101f93de: 'battery_info_received', 0x101660f4: 'ready_bit', 0x10165edc: 'mode', 0x10058928: 'ch4_receiver', 0x101f920a: 'svc_flags', 0x101f924a: 'svc_msg13', 0x101f8f12: 'svc_process13', 0x101f8b28: 'svc_result_fn', 0x101f8b70: 'svc_result1', 0x101f8ba8: 'svc_result2', 0x101f91a6: 'svc_state_cmp', 0x1027a5ce: 'window_closed', 0x1005d4e0: 'power_sm'}
rep = dict(hits=[])
s = Session('probe-s158-battery', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
counts = {}
t0 = time.monotonic()
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    r.command('Z2,c18bd0e0,4')
    deadline = time.monotonic() + 70
    while time.monotonic() < deadline and len(rep['hits']) < 120:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            packet = r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        pc = int(regs['r15'], 16)
        if 'watch' in packet:
            name, kind = 'result_write', 'z2,c18bd0e0,4'
        elif pc in POINTS:
            name, kind = POINTS[pc], f'z1,{pc:x},2'
        else:
            continue
        counts[name] = counts.get(name, 0) + 1
        if counts[name] <= 5:
            rec = dict(t=round(time.monotonic() - t0, 1), name=name, pc=regs['r15'], r0=regs['r0'], r1=regs['r1'],
                       r2=regs['r2'], lr=regs['r14'], ctx=r.memory(0xc2387bc0, 0x50).hex(),
                       result=r.memory(0xc18bd0e0, 4).hex())
            rep['hits'].append(rec)
            print({k: v for k, v in rec.items() if k != 'ctx'}, rec['ctx'][:48], flush=True)
        r.command(kind)
        r.send('s'); r.sock.settimeout(10); r.receive()
        if counts[name] < 30:
            r.command('Z' + kind[1:])
    rep['end'] = dict(power=list(z50_input.power_state(s)), ctx=r.memory(0xc2387bc0, 0xa0).hex(), counts=counts, lcd=z50_input.lcd(s), battery=r.memory(0xc2358338, 0x48).hex(), provenance=s.provenance)
    print(rep['end'], flush=True)
finally:
    s.close()
OUT.write_text(json.dumps(rep, indent=1, default=str) + '\n', encoding='utf-8')

