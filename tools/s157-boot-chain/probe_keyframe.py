"""QEMU hypothesis test: the power-on screen needs (a) the restored setup byte 0xc181d75c+9 = 2 and
(b) an input-state notification (screen slot 5 0x10279ad5 via 0x10090eb6). Inject (a) at the setup
check, then submit the camera's idle key frame through the stock family-2 path, then watch the chain."""
import json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import record_probe                  # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
inject = 'noinject' not in sys.argv
OUT = Path(rf'Z:/proshivka/emulator/reports/probe-keyframe-{"inject" if inject else "noinject"}-s156.json')
POINTS = {0x10090eb6: 'input_notify', 0x10279ad4: 'slot5_input', 0x10279b5e: 'slot6', 0x1027abbc: 'event3_power_step',
          0x10289a54: 'send_05040016', 0x10165edc: 'set_pending_mask', 0x10169e16: 'init_1a0c', 0x1027a5ce: 'dialog_result', 0x1027a604: 'set_setup_2'}
rep = dict(inject=inject, hits=[])
s = Session('probe-keyframe', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote


def watch(seconds):
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and len(rep['hits']) < 120:
        r.send('c')
        r.sock.settimeout(max(.01, deadline - time.monotonic()))
        try:
            r.receive()
        except socket.timeout:
            r.sock.sendall(b'\x03'); r.sock.settimeout(5); r.receive()
            break
        regs = r.registers()
        pc = int(regs['r15'], 16)
        if pc not in POINTS:
            continue
        rec = dict(name=POINTS[pc], r0=regs['r0'], r1=regs['r1'], lr=regs['r14'], gate=r.memory(0xc181d75c, 1).hex())
        rep['hits'].append(rec)
        print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        r.send('s'); r.sock.settimeout(10); r.receive()
        r.command(f'Z1,{pc:x},2')
    for p in POINTS:
        r.command(f'z1,{p:x},2')


def state(tag):
    ctx = r.memory(0xc18bea74, 0x40)
    rec = dict(at=tag, power=list(z50_input.power_state(s)), ctx28=hex(struct.unpack_from('<I', ctx, 0x28)[0]),
               gate=r.memory(0xc181d75c, 0x10).hex(), substate=r.memory(0xc1824df8 + 0x74, 1).hex(),
               frames=len(list(s.graphics.glob('*'))))
    rep.setdefault('states', []).append(rec)
    print(rec, flush=True)


try:
    s.run_to(0x10035708, seconds=240)
    if inject:
        s.run_to(0x1027a51e, seconds=120)
        record_probe.write(s, 0xc181d75c + 9, b'\x02')
    s.run_for(10)
    state('before_key')
    rep['key'] = z50_input.release(s)
    print(rep['key'], flush=True)
    watch(60)
    state('after_key_60s')
    s.run_for(30)
    state('after_key_90s')
finally:
    s.close()
OUT.write_text(json.dumps(rep, indent=1, default=str) + '\n', encoding='utf-8')

