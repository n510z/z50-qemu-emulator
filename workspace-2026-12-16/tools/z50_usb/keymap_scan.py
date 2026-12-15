"""keymap_scan.py — read-only широкий сканер RAM для поиска состояния кнопок (S70R, FEE2).

Циклически читает несколько областей состояния ExMCU/семейства 1 и пишет каждое
изменение слова (JSON-строки) с меткой времени. D1A6 (видеорежим) проверяется
раз за проход (а не на каждое чтение) — вдвое быстрее; при D1A6 != 1 — стоп.
Ничего не пишет в камеру. Стоп-файл STOP в каталоге или --seconds.
"""
import argparse
import json
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

from z50_ptp import WpdCamera
from z50_debug import DebugClient, in_range, WORD_RANGES

REGIONS = (
    ("f1copy", 0xc2972200, 0x200),   # вокруг копии снимка 0xc29722cc (группа флагов 0xc2972274)
    ("dec", 0xc2554b00, 0x100),      # буфер декодера id7 0xc2554b74
    ("f1state", 0xc18fb100, 0x100),  # состояние семейства 1 (0xc18fb160 / 0xc18fb1ac)
    ("msgpkg", 0xc18da480, 0x80),    # упаковка сообщения 0xc18da498 + кодек-таблица 0xc18da4d0
)


class FastClient(DebugClient):
    def words_nogate(self, address):
        if address & 3 or not in_range(address, 16, WORD_RANGES):
            raise ValueError("bad address")
        args = (0xfee2, address, 0, 0, 0)
        return struct.pack("<4I", *self._response(self.camera.send(0x94fd, args))[1:])


def snapshot(c):
    if c.property(0xd1a6) != 1:
        raise RuntimeError("camera left movie mode (D1A6 != 1): stop")
    out = {}
    for _, base, size in REGIONS:
        for a in range(base, base + size, 16):
            for j, w in enumerate(struct.unpack("<4I", c.words_nogate(a))):
                out[a + 4 * j] = w
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seconds", type=float, default=1800)
    p.add_argument("--region", action="append", default=[],
                   help="name:base:size (hex), заменяет набор областей по умолчанию")
    a = p.parse_args()
    global REGIONS
    if a.region:
        REGIONS = tuple((n, int(b, 16), int(s, 16)) for n, b, s in (r.split(":") for r in a.region))
    a.out.mkdir(parents=True, exist_ok=True)
    log = (a.out / "changes.jsonl").open("a", encoding="utf-8")
    t0 = time.monotonic()
    with WpdCamera(require_vid="vid_04b0&pid_0444") as cam:
        c = FastClient(cam)
        ident = c.probe()
        prev = snapshot(c)
        log.write(json.dumps(dict(t=0.0, wall=datetime.now().isoformat(timespec="milliseconds"),
                                  kind="baseline", debugger=ident,
                                  words={hex(k): hex(v) for k, v in prev.items()})) + "\n")
        passes = 0
        while time.monotonic() - t0 < a.seconds and not (a.out / "STOP").exists():
            cur = snapshot(c)
            passes += 1
            wall = datetime.now().isoformat(timespec="milliseconds")
            t = round(time.monotonic() - t0, 3)
            for addr, v in cur.items():
                if v != prev[addr]:
                    log.write(json.dumps(dict(t=t, wall=wall, kind="change", addr=hex(addr),
                                              old=hex(prev[addr]), new=hex(v))) + "\n")
            log.write(json.dumps(dict(t=t, wall=wall, kind="pass", n=passes)) + "\n")
            log.flush()
            prev = cur
    log.write(json.dumps(dict(t=round(time.monotonic() - t0, 3), kind="end")) + "\n")
    log.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
