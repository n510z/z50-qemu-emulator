"""QEMU: event-flag bits posted to the power-on screen task (0x10419cb4 r0 == flag obj 0xc1821804, r1 bits)
and the screen's handlers, with optional setup byte 0xc181d75c+9 = 2 written at the setup check 0x1027a51e."""
import json, socket, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import record_probe                  # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
inject = len(sys.argv) > 1 and sys.argv[1] == 'inject'
OUT = Path(rf'Z:/proshivka/emulator/reports/probe-flags-{"inject" if inject else "plain"}-s156.json')
FLAGOBJ = 0xc1821804
POINTS = {0x10419cb4: 'set_flags', 0x10279950: 'flags_to_events', 0x1027abbc: 'event3_power_step',
          0x1027a6a4: 'event11_sender', 0x10289a54: 'send_05040016', 0x1027a55c: 'a364_return'}
hits = []
s = Session('probe-flags', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
try:
    s.run_to(0x10035708, seconds=240)
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    if inject:
        r.command('Z1,1027a51e,2')
    deadline = time.monotonic() + 150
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
        if pc == 0x1027a51e and inject:
            record_probe.write(s, 0xc181d75c + 9, b'\x02')
            hits.append(dict(t=round(150 - (deadline - time.monotonic()), 1), name='inject_setup_byte_2'))
            r.command('z1,1027a51e,2')
            continue
        if pc not in POINTS:
            continue
        keep = not (pc == 0x10419cb4 and int(regs['r0'], 16) != FLAGOBJ)
        if keep:
            rec = dict(t=round(150 - (deadline - time.monotonic()), 1), name=POINTS[pc], r0=regs['r0'],
                       r1=regs['r1'], lr=regs['r14'], gate=r.memory(0xc181d75c, 1).hex(),
                       e508_14=r.memory(0xc181e508 + 0x14, 4)[::-1].hex(), substate=r.memory(0xc1824df8 + 0x74, 1).hex())
            hits.append(rec)
            print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command(f'Z1,{pc:x},2')
    hits.append(dict(end=True, power=list(z50_input.power_state(s)),
                     ctx28=r.memory(0xc18bea74 + 0x28, 4)[::-1].hex(), d75c=r.memory(0xc181d75c, 0x10).hex()))
finally:
    s.close()
OUT.write_text(json.dumps(hits, indent=1) + '\n', encoding='utf-8')
