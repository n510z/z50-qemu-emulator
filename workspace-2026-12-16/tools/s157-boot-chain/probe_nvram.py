"""QEMU hypothesis test (diagnostic input, not a model): the settings restore 0x101db632(item 0xf) fails
in QEMU, so 0x100c5000 resets the store to defaults. Replace the store 0xc24df000..+0x54000 with the
camera dump right after that (0x1017f3ec), optionally also send the idle key frame, and watch the chain."""
import json, socket, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import record_probe                  # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
DUMP = Path(r'Z:/proshivka/mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/emu-inputs/cam-settings-c24df000.bin')
key = 'key' in sys.argv
OUT = Path(rf'Z:/proshivka/emulator/reports/probe-nvram-{"key" if key else "nokey"}-s156.json')
POINTS = {0x1027a51e: 'setup_check', 0x1027a566: 'setup_wizard_path', 0x1027a52e: 'setup_done_path',
          0x1027abbc: 'event3_power_step', 0x10289a54: 'send_05040016', 0x10165edc: 'set_pending_mask',
          0x10169e16: 'init_1a0c', 0x1005e48c: 'post_02000003'}
rep = dict(key=key, hits=[])
s = Session('probe-nvram', firmware=FW, device_env=z50_input.camera_status_env())
r = s.remote


def watch(seconds):
    for p in POINTS:
        r.command(f'Z1,{p:x},2')
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and len(rep['hits']) < 80:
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
        rec = dict(name=POINTS[pc], r0=regs['r0'], r1=regs['r1'], lr=regs['r14'],
                   setup=r.memory(0xc181d75c, 0x10).hex(), s1a0c=r.memory(0xc24dfbd8, 4)[::-1].hex())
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
               setup=r.memory(0xc181d75c, 0x10).hex(), s1a0c=r.memory(0xc24dfbd8, 4)[::-1].hex(),
               version=r.memory(0xc24e04ac, 4)[::-1].hex(), frames=len(list(s.graphics.glob('*'))))
    rep.setdefault('states', []).append(rec)
    print(rec, flush=True)


try:
    s.run_to(0x1017f3ec, seconds=300)
    state('after_restore_fail')
    data = DUMP.read_bytes()
    for off in range(0, len(data), 0x400):
        record_probe.write(s, 0xc24df000 + off, data[off:off + 0x400])
    state('after_camera_store')
    watch(40)
    state('t40')
    if key:
        rep['key_frame'] = z50_input.release(s)
        watch(60)
        state('after_key')
    s.run_for(20)
    state('end')
finally:
    s.close()
OUT.write_text(json.dumps(rep, indent=1, default=str) + '\n', encoding='utf-8')
