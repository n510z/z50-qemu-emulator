"""Bulk read a camera RAM range over USB (FEE0 chunks, fallback FEE2 words): cam_dump.py addr len out.bin"""
import hashlib, sys
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
import z50_remote as zr  # noqa: E402
a, n, out = int(sys.argv[1], 16), int(sys.argv[2], 16), sys.argv[3]
cam = zr.WpdCamera()
data = bytearray()
CH = 0x4000
while len(data) < n:
    k = min(CH, n - len(data))
    data += zr.read_ram(cam, a + len(data), k)
open(out, 'wb').write(data)
print(hex(a), hex(len(data)), hashlib.sha256(data).hexdigest())
