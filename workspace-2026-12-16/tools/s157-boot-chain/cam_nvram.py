"""Read-only USB dump of the camera's NVRAM item RAM buffers (descriptor table 0xc1889338, 28 B per item:
+0 id, +4 offset in parent, +8 RAM buffer, +0xc size, +0x14 backend, +0x18 parent). Parent items only
(sub-items live inside them). Writes <dir>/nvram-item-XX-<addr>.bin + nvram-items.json."""
import hashlib, json, struct, sys, time
from pathlib import Path
sys.path.insert(0, r'Z:/proshivka/mv10/apps/usb')
import z50_remote as zr  # noqa: E402

OUT = Path(r'Z:/proshivka/mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/emu-inputs/nvram')
OUT.mkdir(exist_ok=True)
desc = Path(r'Z:/proshivka/mv10/evidence/camera/SAPP-RESUME-R13-2026-11-18/emu-inputs/cam-nvram-items-c1889338.bin').read_bytes()
skip_big = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x200000
cam = zr.WpdCamera()
manifest = []
for i in range(0x3c):
    iid, off, buf, size, flag, backend, parent = struct.unpack_from('<7I', desc, i * 28)
    if not buf or not size or parent:
        continue
    rec = dict(item=iid, buffer=hex(buf), size=hex(size), backend=backend, flag=hex(flag))
    if not 0x80000000 <= buf < 0xd1000000 or buf + size > 0xd1000000:
        rec['skipped'] = 'outside USB read window'
    elif size > skip_big:
        rec['skipped'] = f'larger than {skip_big:#x}'
    else:
        t = time.monotonic()
        data = bytearray()
        while len(data) < size:
            data += zr.read_ram(cam, buf + len(data), min(0x4000, size - len(data)))
        name = f'nvram-item-{iid:02x}-{buf:08x}.bin'
        (OUT / name).write_bytes(data)
        rec.update(file=name, sha256=hashlib.sha256(data).hexdigest(), seconds=round(time.monotonic() - t, 1),
                   nonzero=sum(1 for b in data if b) , ff=data.count(0xff))
    manifest.append(rec)
    print(rec, flush=True)
(OUT / 'nvram-items.json').write_text(json.dumps(dict(source='camera WO via FEE0 read-only, 2026-11-18',
                                                      descriptor_table='0xc1889338', items=manifest), indent=1))
