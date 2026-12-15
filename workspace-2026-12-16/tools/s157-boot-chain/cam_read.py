"""Read camera RAM regions over USB (FEE2): cam_read.py out.json addr:len [addr:len ...]"""
import json, sys
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
import z50_remote as zr  # noqa: E402
cam = zr.WpdCamera()
out = {}
for arg in sys.argv[2:]:
    a, n = (int(x, 16) for x in arg.split(':'))
    try:
        data = zr.read_ram(cam, a, n)
        out[hex(a)] = data.hex()
        print(hex(a), ' '.join(data[i:i + 4][::-1].hex() for i in range(0, len(data), 4)))
    except Exception as e:
        out[hex(a)] = f'error {type(e).__name__}: {e}'
        print(hex(a), out[hex(a)])
open(sys.argv[1], 'w').write(json.dumps(out, indent=1))
