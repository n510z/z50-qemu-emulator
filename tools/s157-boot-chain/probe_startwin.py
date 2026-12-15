"""QEMU: power-on startup window. Camera settings store injected at 0x1017f3ec (diagnostic input) and the
idle key frame sent; then: request 0x10410ccc -> 0x10204298 -> handler 0x101fe95c, result byte 0xc18bd0e0
(write watch), flag 0x200 to 0xc181180c (0x10419cb4 r0==0xc181180c), loop exit 0x1027a5ce."""
import json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import record_probe                  # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
DUMP = Path(r'Z:/proshivka/mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/emu-inputs/cam-settings-c24df000.bin')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-startwin-s156.json')
POINTS = {0x10410ccc: 'open_start_window', 0x101fe95c: 'start_window_handler', 0x1027a5ae: 'wait_loop_body',
          0x1027a5ce: 'loop_exit', 0x1027a604: 'set_setup_2', 0x10419cb4: 'set_flags'}
rep = dict(hits=[])
s = Session('probe-startwin', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
counts = {}


def watch(seconds):
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    r.command('Z2,c18bd0e0,4')
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and len(rep['hits']) < 150:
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
        keep = not (name == 'set_flags' and int(regs['r0'], 16) != 0xc181180c)
        counts[name] = counts.get(name, 0) + 1
        if keep and counts[name] <= 6:
            rec = dict(t=round(time.monotonic() - t0, 1), name=name, pc=regs['r15'], r0=regs['r0'], r1=regs['r1'],
                       lr=regs['r14'], result=r.memory(0xc18bd0e0, 4).hex())
            rep['hits'].append(rec)
            print(rec, flush=True)
        r.command(kind)
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command('Z' + kind[1:])
    for p in POINTS:
        r.command(f'z1,{p:x},2')
    r.command('z2,c18bd0e0,4')


try:
    s.run_to(0x1017f3ec, seconds=300)
    data = DUMP.read_bytes()
    for off in range(0, len(data), 0x400):
        record_probe.write(s, 0xc24df000 + off, data[off:off + 0x400])
    t0 = time.monotonic()
    watch(30)
    rep['key_frame'] = z50_input.release(s)
    watch(60)
    rep['end'] = dict(power=list(z50_input.power_state(s)), result=r.memory(0xc18bd0e0, 0x40).hex(),
                      setup=r.memory(0xc181d75c, 0x10).hex(), counts=counts)
    print(rep['end'], flush=True)
finally:
    s.close()
OUT.write_text(json.dumps(rep, indent=1, default=str) + '\n', encoding='utf-8')
