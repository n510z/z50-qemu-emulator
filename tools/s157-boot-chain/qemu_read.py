"""Boot the camera profile in QEMU (no debugger writes), wait N wall seconds after kernel start, read RAM.
qemu_read.py OUT.json SECONDS addr:len [addr:len ...]   (hex, like cam_read.py; extra env via Z50_EXTRA=K=V,K=V)
Output layout matches cam_read.py so QEMU and camera reads can be diffed."""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(os.environ.get('Z50_FW', r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN'))
out, seconds, specs = Path(sys.argv[1]), float(sys.argv[2]), sys.argv[3:]
env = {**z50_input.camera_status_env(), 'Z50_ORIENTATION_VARIANT': '1', 'Z50_ORIENTATION_MODEL': '1'}
for item in filter(None, os.environ.get('Z50_EXTRA', '').split(',')):
    k, v = item.split('=', 1)
    env[k] = v
s = Session('qemu-read', firmware=FW, device_env=env)
r = s.remote
result = {}
try:
    s.run_to(0x10035708, seconds=240)
    r.send('c')
    time.sleep(seconds)
    r.sock.sendall(b'\x03'); r.sock.settimeout(10); r.receive()
    for spec in specs:
        a, n = (int(x, 16) for x in spec.split(':'))
        data = r.memory(a, n)
        result[hex(a)] = data.hex()
        print(hex(a), ' '.join(data[i:i + 4][::-1].hex() for i in range(0, len(data), 4)), flush=True)
    result['_provenance'] = s.provenance
    result['_devices_log'] = str(s.out / 'devices.log')
finally:
    s.close()
out.write_text(json.dumps(result, indent=1, default=str) + '\n', encoding='utf-8')
