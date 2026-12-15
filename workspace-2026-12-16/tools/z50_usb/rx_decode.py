"""rx_decode.py — восстановить кадры ExMCU из лога keymap_scan (область rx).

Кадр по 0xc1d6c9a4: [0] семейство, [1] канал, [2:4] длина, [8] id команды,
[12] счётчик (по модели nikon-z50-display.c z50_exmcu_packet). Печатает
изменения заголовка кадра по времени и сводку (семейство,id) → число.
"""
import collections
import json
import struct
import sys

FRAME = 0xc1d6c9a4
path = sys.argv[1]
since = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
mem = {}
last = None
counts = collections.Counter()
first_seen = {}
for line in open(path, encoding="utf-8"):
    j = json.loads(line)
    if j["kind"] == "baseline":
        mem = {int(k, 16): int(v, 16) for k, v in j["words"].items()}
    elif j["kind"] == "change":
        mem[int(j["addr"], 16)] = int(j["new"], 16)
    elif j["kind"] == "pass":
        raw = b"".join(struct.pack("<I", mem.get(a, 0)) for a in range(FRAME & ~3, (FRAME & ~3) + 0x40, 4))
        f = raw[FRAME & 3:]
        key = (f[0], f[1], struct.unpack_from("<H", f, 2)[0], f[8])
        hdr = (key, f[12], f[:24].hex())
        if hdr != last:
            counts[key[0], key[3]] += 1
            first_seen.setdefault((key[0], key[3]), j["t"])
            if j["t"] >= since:
                print(f"{j['t']:8.2f}  fam={f[0]:2} ch={f[1]} len={key[2]:3} id={f[8]:3} seq={f[12]:3}  {f[:24].hex()}")
            last = hdr
print("\n(fam,id): count  first_t")
for k, v in sorted(counts.items()):
    print(f"  {k}: {v}  t={first_seen[k]}")
