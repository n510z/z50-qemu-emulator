"""QEMU S157 acceptance: camera_status_env() now has the MCU power-on frames (settings backup on channel 0x10,
idle key frame on channel 2) delivered by the device model. No debugger writes or calls; observation only."""
import json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(r'Z:/proshivka/emulator/reports/probe-s157-bootframes.json')
POINTS = {0x1008e93a: 'ch10_receiver', 0x10245fd6: 'key_decoder', 0x10279ad4: 'screen_slot5_input',
          0x1027a5ce: 'start_window_closed', 0x1027a604: 'set_setup_2', 0x1027abbc: 'event3_power_step',
          0x10289a54: 'send_05040016', 0x10165edc: 'set_pending_mask', 0x10169e16: 'init_1a0c',
          0x1005e48c: 'post_02000003', 0x1005d4e0: 'power_sm'}
rep = dict(hits=[])
s = Session('probe-s157', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote
counts = {}
t0 = time.monotonic()


def state(tag):
    ctx = r.memory(0xc18bea74, 0x40)
    rec = dict(at=tag, t=round(time.monotonic() - t0, 1), power=list(z50_input.power_state(s)),
               ctx28=hex(struct.unpack_from('<I', ctx, 0x28)[0]), ctx08=hex(struct.unpack_from('<I', ctx, 8)[0]),
               s3400=r.memory(0xc24e0170, 4)[::-1].hex(), s1a0c=r.memory(0xc24dfbd8, 4)[::-1].hex(),
               setup=r.memory(0xc181d75c, 0x10).hex(), keys=r.memory(0xc25565e8, 0x30).hex(),
               frames=len(list(s.graphics.glob('*'))))
    rep.setdefault('states', []).append(rec)
    print(rec, flush=True)


try:
    s.run_to(0x10035708, seconds=240)
    state('kernel_start')
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline and len(rep['hits']) < 150:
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
        name = POINTS[pc]
        counts[name] = counts.get(name, 0) + 1
        if counts[name] <= 5:
            rec = dict(t=round(time.monotonic() - t0, 1), name=name, r0=regs['r0'], r1=regs['r1'], r2=regs['r2'],
                       lr=regs['r14'], s3400=r.memory(0xc24e0170, 4)[::-1].hex())
            if name == 'ch10_receiver':
                rec['msg'] = r.memory(int(regs['r0'], 16), 8).hex()
            rep['hits'].append(rec)
            print(rec, flush=True)
        r.command(f'z1,{pc:x},2')
        r.send('s'); r.sock.settimeout(10); r.receive()
        if counts[name] < 40:
            r.command(f'Z1,{pc:x},2')
    for p in POINTS:
        r.command(f'z1,{p:x},2')
    state('end')
    rep['counts'] = counts
finally:
    s.close()
log = (s.out / 'devices.log').read_text(encoding='utf-8', errors='replace')
rep['boot_frame_log'] = [l for l in log.splitlines() if 'BOOT_FRAME' in l]
OUT.write_text(json.dumps(rep, indent=1, default=str) + '\n', encoding='utf-8')
print(rep['boot_frame_log'])
