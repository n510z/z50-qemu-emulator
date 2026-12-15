"""QEMU: boot WO with camera status, run N s after kernel start, dump regions (same as camera cam_read.py)."""
import json, sys
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/emulator/emulator')
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
from session_z50 import Session      # noqa: E402
import z50_input                     # noqa: E402

FW = Path(r'Z:/proshivka/mv10/apps/out/usbw/EG1630WO.BIN')
OUT = Path(sys.argv[1])
REGIONS = [tuple(int(x, 16) for x in a.split(':')) for a in sys.argv[2:]]
s = Session('probe-dump', firmware=FW, device_env=z50_input.camera_status_env())
out = {}
try:
    s.run_to(0x10035708, seconds=240)
    s.run_for(40)
    for a, n in REGIONS:
        d = s.remote.memory(a, n)
        out[hex(a)] = d.hex()
        print(hex(a), ' '.join(d[i:i + 4][::-1].hex() for i in range(0, len(d), 4)), flush=True)
finally:
    s.close()
OUT.write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
