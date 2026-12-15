#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""emurec — «эмулятор показывает кадр → на хосте появляется видео-файл».

Зачем: кодер H.264 в эмуляторе Z50 — заглушка (qemu/nikon-z50-v6-models.h: z50_v6_h264_synthesize_access_unit
просто return 0), поэтому штатная запись MOV невозможна. Но scanout ЖК уже отдаёт кадры наружу файлом
Z50_FRAME_DIR/gui-latest.ppm. Этот скрипт ловит эти кадры и кодирует их в MP4 через PyAV (libx264).
Так open gate / новые режимы можно отлаживать по видеофайлу.

Режимы:
  --selftest N          синтетика → MP4 → декодировать обратно → сверить (проверка инструмента)
  --watch FILE          следить за файлом кадра (PPM/PGM/PNG/BMP; или raw при --width/--height/--pixfmt);
                        каждое изменение = новый кадр
  --seq 'dir/f_*.png'   пронумерованная последовательность
  --pipe                сырые кадры из stdin (--width --height --pixfmt rgb24|bgr24|gray|yuv420p...)
Общее: --out FILE.mp4 --fps N --crf N --preset NAME --scale WxH --max-frames N --seconds S
Надёжность завершения (обычный MP4 пишется оглавлением только при нормальном закрытии; процесс, снятый
через terminate()/TaskKill, оставляет нечитаемый файл — так погиб один из первых прогонов 24.11):
  --frag                фрагментированный MP4: читается в любой момент, даже после аварийной остановки
  --idle S              (для --watch) закончить самому, если новых кадров не было S секунд

Запуск: python -I -X utf8 emurec.py --selftest 30
        python -I -X utf8 emurec.py --watch out/gui-latest.ppm --fps 10 --seconds 20
        python -I -X utf8 emurec.py --watch gui-latest.ppm --idle 20 --frag --out take.mp4
"""
import argparse
import glob
import hashlib
import os
import sys
import time
from fractions import Fraction

try:
    import av
    from av.video.frame import VideoFrame
except Exception as e:  # pragma: no cover
    print("PyAV не импортируется:", e, file=sys.stderr)
    raise

FRAG_OPTS = {"movflags": "frag_keyframe+empty_moov+default_base_moof"}  # MP4, читаемый в любой момент


def parse_size(s):
    if not s:
        return None
    w, h = s.lower().split("x")
    return int(w), int(h)


def make_writer(path, size, fps, crf, preset, frag=False):
    fps = max(1, int(round(fps)))  # PyAV требует целую частоту (argparse даёт float)
    container = av.open(path, "w", options=dict(FRAG_OPTS) if frag else None)
    stream = container.add_stream("libx264", rate=fps)
    stream.width, stream.height = size
    stream.pix_fmt = "yuv420p"
    stream.options = {"crf": str(crf), "preset": preset}
    stream.time_base = Fraction(1, fps)
    return container, stream


def load_image(path, size):
    """PPM/PGM/PNG/BMP → RGB-кадр размера size (с полями, без искажения пропорций)."""
    from PIL import Image

    for attempt in range(5):  # эмулятор может дописывать файл в момент чтения
        try:
            with open(path, "rb") as f:
                data = f.read()
            img = Image.open(__import__("io").BytesIO(data))
            img.load()
            break
        except Exception:
            time.sleep(0.01)
    else:
        return None
    img = img.convert("RGB")
    return fit(img, size)


def fit(img, size):
    from PIL import Image

    if img.size == size:
        return img
    w, h = size
    scale = min(w / img.size[0], h / img.size[1])
    nw, nh = max(2, int(round(img.size[0] * scale))), max(2, int(round(img.size[1] * scale)))
    canvas = Image.new("RGB", size, (0, 0, 0))
    canvas.paste(img.resize((nw, nh), Image.BILINEAR), ((w - nw) // 2, (h - nh) // 2))
    return canvas


def to_av_frame(img):
    if img.size[0] % 2 or img.size[1] % 2:  # yuv420p требует чётных размеров
        img = img.crop((0, 0, img.size[0] & ~1, img.size[1] & ~1))
    arr = img.tobytes()
    w, h = img.size
    return VideoFrame.from_ndarray(__import__("numpy").frombuffer(arr, dtype="uint8").reshape(h, w, 3), format="rgb24")


def free_name(out):
    """Ничего не удаляем и не перезаписываем: существующему файлу добавляем суффикс времени."""
    if not os.path.exists(out):
        return out
    stem, ext = os.path.splitext(out)
    return f"{stem}-{int(time.time())}{ext}"


def selftest(n, out, crf, preset, frag=False):
    """Синтетические кадры → файл → декодирование → сверка числа кадров и размера."""
    from PIL import Image, ImageDraw
    from numpy import array

    size = (720, 480)
    out = free_name(out)
    container, stream = make_writer(out, size, 30, crf, preset, frag)
    for i in range(n):
        img = Image.new("RGB", size, (20 * (i % 12), 255 - 10 * i, 128))
        d = ImageDraw.Draw(img)
        d.rectangle([i * 20, 40, i * 20 + 120, 440], fill=(255, 255, 0))
        d.text((30, 30), f"frame {i:04d}", fill=(255, 255, 255))
        for pkt in stream.encode(to_av_frame(img)):
            container.mux(pkt)
    for pkt in stream.encode(None):
        container.mux(pkt)
    container.close()

    dec = av.open(out)
    st = dec.streams.video[0]
    got, first_mean, last_mean = 0, None, None
    for fr in dec.decode(st):
        got += 1
        m = float(array(fr.to_ndarray(format="rgb24"))[:, :, 0].mean())  # красный канал растёт по кадрам
        if first_mean is None:
            first_mean = m
        last_mean = m
    dec.close()
    ok = got == n and (st.width, st.height) == size and first_mean is not None and last_mean > first_mean
    print(f"selftest{' (frag)' if frag else ''}: записано {n}, декодировано {got}, размер {st.width}x{st.height}, "
          f"R-среднее первый {first_mean:.1f} / последний {last_mean:.1f}, файл {os.path.getsize(out)} Б → "
          + ("OK" if ok else "FAIL"))
    return 0 if ok else 1


def record(frames, out, size, fps, crf, preset, max_frames, seconds, label, frag=False, segment=0.0):
    """segment > 0 — каждые segment секунд текущий файл закрывается и открывается следующий (…-part001.mp4 и т.д.):
    закрытые части — полноценные файлы; при аварийном завершении теряется только текущая часть."""
    base = free_name(out)
    stem, ext = os.path.splitext(base)

    def open_part(k):
        path = base if k == 0 else f"{stem}-part{k:03d}{ext}"
        container, stream = make_writer(path, size, fps, crf, preset, frag)
        return path, container, stream

    def close_part():
        for pkt in stream.encode(None):
            container.mux(pkt)
        container.close()
        print(f"{label}: файл {path} закрыт ({n} кадров всего)", flush=True)

    part, path, container, stream = 0, *open_part(0)
    n, t0, skipped, seg_t0 = 0, time.time(), 0, time.time()
    try:
        for item in frames:
            img = item() if callable(item) else item
            if img is None:
                skipped += 1
                continue
            if segment and time.time() - seg_t0 >= segment:
                close_part()
                part += 1
                path, container, stream = open_part(part)
                seg_t0 = time.time()
            for pkt in stream.encode(to_av_frame(fit(img, size))):
                container.mux(pkt)
            n += 1
            if n % 50 == 0:
                print(f"{label}: {n} кадров, {time.time() - t0:.1f} с", flush=True)
            if max_frames and n >= max_frames:
                break
    except KeyboardInterrupt:
        print("остановлено пользователем")
    finally:
        close_part()
    print(f"{label}: файлов {part + 1}, кадров {n}, пропущено (нечитаемые) {skipped}, {n / fps:.2f} с видео при {fps} к/с")
    return 0


def watch(path, poll, seconds=0.0, idle=0.0):
    """Генератор: выдаёт кадр при каждом изменении СОДЕРЖИМОГО файла.
    seconds > 0 — закончить через указанное время, даже если кадров больше нет.
    idle > 0 — закончить, если новых кадров не было idle секунд (эмулятор остановился).
    Почему не mtime/размер: на этой ФС (NTFS, Python 3.12) ключ «mtime+размер» дал и повторы, и пропуски
    (в пробе: 26 событий на 20 кадров), а содержимое — ровно 20 из 20 (isledovania\\...\\emu-video, 24.11)."""
    t0 = time.time()
    stop_at = t0 + seconds if seconds else None
    idle_at = t0 + idle if idle else None
    last = None
    while True:
        now = time.time()
        if stop_at is not None and now >= stop_at:
            return
        if idle_at is not None and now >= idle_at:
            return
        data = read_bytes(path)
        if data:
            fp = (len(data), hashlib.blake2b(data, digest_size=16).digest())
            if fp != last:
                last = fp
                if idle:
                    idle_at = time.time() + idle
                yield lambda d=data: decode(d, SIZE)  # SIZE ставится в main()
                continue  # сразу смотреть дальше, без паузы
        time.sleep(poll)


def read_bytes(path, attempts=5):
    """Байты файла; несколько попыток — эмулятор может держать файл открытым в момент чтения."""
    for _ in range(attempts):
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            time.sleep(0.01)
    return None


def decode(data, size):
    """Байты PPM/PGM/PNG/BMP → RGB-кадр размера size; None, если файл прочитан наполовину."""
    import io
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        return None
    return fit(img.convert("RGB"), size)


def raw_pipe(width, height, pixfmt):
    """Сырые кадры из stdin фиксированного размера."""
    import numpy as np
    from PIL import Image

    nch = {"rgb24": 3, "bgr24": 3, "gray": 1, "rgba": 4}[pixfmt]
    mode = {"rgb24": "RGB", "bgr24": "RGB", "gray": "L", "rgba": "RGBA"}[pixfmt]
    need = width * height * nch
    src = sys.stdin.buffer
    while True:
        buf = src.read(need)
        if len(buf) < need:
            return
        arr = np.frombuffer(buf, dtype="uint8").reshape(height, width, nch)
        if pixfmt == "bgr24":
            arr = arr[:, :, ::-1]
        yield Image.frombytes(mode, (width, height), arr.tobytes())


def main():
    global SIZE
    ap = argparse.ArgumentParser(description="запись кадров эмулятора в видео-файл (PyAV/libx264)")
    ap.add_argument("--selftest", type=int, metavar="N", help="проверка инструмента на N синтетических кадрах")
    ap.add_argument("--watch", metavar="FILE", help="файл, который эмулятор перезаписывает (gui-latest.ppm)")
    ap.add_argument("--seq", metavar="GLOB", help="пронумерованные кадры, например 'out/f_*.png'")
    ap.add_argument("--pipe", action="store_true", help="сырые кадры из stdin")
    ap.add_argument("--width", type=int, help="ширина raw-кадра (или выходного видео)")
    ap.add_argument("--height", type=int, help="высота raw-кадра (или выходного видео)")
    ap.add_argument("--pixfmt", default="rgb24", choices=["rgb24", "bgr24", "gray", "rgba"])
    ap.add_argument("--out", default="emurec.mp4")
    ap.add_argument("--fps", type=float, default=10.0)
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--preset", default="veryfast")
    ap.add_argument("--scale", metavar="WxH", help="размер выходного видео (по умолчанию 720x480)")
    ap.add_argument("--poll", type=float, default=0.002, help="пауза опроса файла, с")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--seconds", type=float, default=0.0)
    ap.add_argument("--idle", type=float, default=0.0,
                    help="закончить, если новых кадров не было столько секунд (только --watch)")
    ap.add_argument("--frag", action="store_true",
                    help="фрагментированный MP4: читается даже если рекордер убит до завершения")
    ap.add_argument("--segment", type=float, default=0.0, metavar="S",
                    help="закрывать файл и открывать новый каждые S секунд (…-part001.mp4): при аварии теряется только текущая часть")
    a = ap.parse_args()
    size = parse_size(a.scale) or (a.width and a.height and (a.width, a.height)) or (720, 480)
    if a.selftest:
        return selftest(a.selftest, a.out, a.crf, a.preset, a.frag)
    SIZE = size
    if a.watch:
        return record(watch(a.watch, a.poll, a.seconds, a.idle), a.out, size, a.fps, a.crf, a.preset, a.max_frames,
                      a.seconds, "watch", a.frag, a.segment)
    if a.seq:
        names = sorted(glob.glob(a.seq))
        print(f"последовательность: {len(names)} файлов")
        return record((load_image(n, size) for n in names), a.out, size, a.fps, a.crf, a.preset, a.max_frames,
                      a.seconds, "seq", a.frag, a.segment)
    if a.pipe:
        if not (a.width and a.height):
            print("--pipe требует --width и --height", file=sys.stderr)
            return 2
        return record(raw_pipe(a.width, a.height, a.pixfmt), a.out, size, a.fps, a.crf, a.preset, a.max_frames,
                      a.seconds, "pipe", a.frag, a.segment)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
