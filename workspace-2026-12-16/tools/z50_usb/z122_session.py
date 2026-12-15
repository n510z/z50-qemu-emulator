"""S122 camera session: identify, USB record with LV frames, fetch movie, measure band/grid.

  z122.py id
  z122.py rec --label NAME [--seconds 6] [--arm pathA|none] [--size-w 3248]
  z122.py measure FILE.MOV
"""
import argparse
import hashlib
import json
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(r'Z:\proshivka\emulator')
sys.path[:0] = [str(ROOT / 'tools/z50_usb'), str(ROOT / 'tools')]
from z50_ptp import WpdCamera  # noqa: E402
from z50_debug import DebugClient  # noqa: E402
from z50_probe import decode_events  # noqa: E402
import z50_params as prm  # noqa: E402

OUT = ROOT / 'reports' / 'usb-captures' / 's122-sessions'
S120 = ROOT / 'output/open-gate-s120/EG1630VR.BIN'
S122 = ROOT / 'output/open-gate-s122/EG1630VW.BIN'
BASE = 0x10020000
CHUNK = 8 * 1024 * 1024


def log(folder, rep, k, v):
    rep.setdefault('steps', []).append([round(time.time(), 2), k, v])
    (folder / 'report.json').write_text(json.dumps(rep, indent=1, default=str), encoding='utf8')
    print(k, v, flush=True)


def rom_ok(client):
    out = {}
    for name, path in (('S122', S122), ('S123', ROOT / 'output/open-gate-s123/EG1630VX.BIN'),
                       ('S124', ROOT / 'output/open-gate-s124/EG1630VY.BIN')):
        img = path.read_bytes()
        out[name] = all(b''.join(client.words(a) for a in range(at, at + n, 16)) == img[at - BASE:at - BASE + n]
                        for at, n in ((0x104f4420, 16), (0x1136b1b0, 16), (0x1136d2b8, 16), (0x11369490, 16)))
    return out


def events(camera):
    data, resp = camera.read(0x90c7)
    return [(hex(c), hex(p)) for c, p in decode_events(data)] if resp[0] == 0x2001 else hex(resp[0])


def lv(camera, path):
    data, resp = camera.read(0x9203)
    soi = data.find(b'\xff\xd8\xff')
    if resp[0] == 0x2001 and soi >= 0:
        path.write_bytes(data[soi:])
        return len(data) - soi
    return hex(resp[0])


def fetch(camera, handle, folder):
    """Keep incomplete transfers as .partial; never present a truncated MOV as complete."""
    info, resp = camera.read(0x1008, (handle,))
    if resp[0] != 0x2001:
        return dict(complete=False, error=hex(resp[0]))
    if len(info) < 53:
        return dict(complete=False, error='Short ObjectInfo')
    size = struct.unpack_from('<I', info, 8)[0]
    n = info[52]
    if len(info) < 53 + 2 * n:
        return dict(complete=False, error='Truncated ObjectInfo filename')
    name = info[53:53 + 2 * n].decode('utf-16-le').rstrip('\0')
    if size in (0, 0xffffffff):
        return dict(name=name, size=size, complete=False, error='Exact object size unavailable')
    basename = name.replace('\\', '/').rsplit('/', 1)[-1]
    if not basename or basename in ('.', '..') or ':' in basename:
        return dict(name=name, size=size, complete=False, error='Invalid object filename')
    path = folder / basename
    partial = path.with_name(path.name + '.partial')
    if path.exists() or partial.exists():
        return dict(name=name, size=size, complete=False, error='Refusing to overwrite existing transfer')
    fetched, digest, error = 0, hashlib.sha256(), None
    try:
        with partial.open('xb') as output:
            while fetched < size:
                wanted = min(CHUNK, size - fetched)
                chunk, resp = camera.read(0x101b, (handle, fetched, wanted))
                if resp[0] != 0x2001:
                    raise OSError(f'GetPartialObject returned {resp[0]:#x} at {fetched}')
                if not chunk or len(chunk) > wanted:
                    raise OSError(f'Invalid chunk length {len(chunk)} at {fetched}, requested {wanted}')
                output.write(chunk)
                digest.update(chunk)
                fetched += len(chunk)
        if partial.stat().st_size != size:
            raise OSError('Downloaded size differs from ObjectInfo')
        partial.rename(path)
    except Exception as exc:
        error = f'{type(exc).__name__}: {exc}'
    result = dict(name=name, size=size, fetched=fetched, complete=error is None,
                  path=str(path if error is None else partial), sha256=digest.hexdigest())
    if error:
        result['error'] = error
    return result


def log_prm(client, folder, rep, stage):
    """Record applied-hook evidence before cleanup; a failed read is not zero hits."""
    try:
        state = prm.read(client)
    except Exception as exc:
        state = dict(read_error=f'{type(exc).__name__}: {exc}')
    log(folder, rep, stage, state)


def pathA_set(size_w):
    """S120 capture chain (T1 7/5 4000, T2 13/8 b492, buffers/unit/rect/quarter stock) + size accessor W x 2160."""
    ps = prm.parameter_set(S120, keep_row5=True)
    ps['size1'] = ps['size2'] = struct.pack('<2H', size_w, 2160)
    return ps


def rec(a):
    folder = a.output / f'{datetime.now():%Y%m%d-%H%M%S-%f}-{a.label}'
    folder.mkdir(parents=True)
    rep = dict(label=a.label, arm=a.arm)
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client = DebugClient(camera)
        client.ram_via_words = True
        log(folder, rep, 'identify', client.probe())
        log(folder, rep, 'D1A6/D0A0/D0A4', [client.property(c) for c in (0xd1a6, 0xd0a0, 0xd0a4)])
        log(folder, rep, 'rom_s122', rom_ok(client))
        log(folder, rep, 'events_flush', events(camera))
        size0 = client.property(0xd0a0)
        if a.rearm:
            # NikonFirmwarePatch / S96 rearm: geometry changed under a running 4K LV is not set up again.
            # Arm at 1080p, then enter 4K so the mode setup runs with the live parameters.
            if client.property(0xd1f0) != 1:
                log(folder, rep, 'D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
            log(folder, rep, 'size_1080p', hex(camera.write(0x1016, (0xd0a0,), bytes([7]))[0]))
            time.sleep(2)
            log(folder, rep, 'D0A0', client.property(0xd0a0))
        if a.arm != 'none':
            # Uninitialised P reads 0x55555555 and the S101/S105/S106 stubs act on any non-zero word:
            # Clear every inherited optional override, including synthetic ISP completion.
            # A nonzero S93 P+0x7ec would otherwise inject a stop status while PRM1 is armed.
            prm.fee5(client, prm.P, 0)
            for off in (0x6e0, 0x7e0, 0x7e4, 0x7e8, 0x7ec, 0x7f4, 0x900,
                        0xa00, 0xa04, 0xa10, 0xbe0, 0xbe4, 0xbe8, 0xbec, 0xbf0, 0xbf4, 0xbf8, 0xbfc):
                prm.fee5(client, prm.P + off, 0)
            log(folder, rep, 'optional_overrides_disabled', True)
            if a.enc_w:
                prm.fee5(client, prm.P + 0xbe0, a.enc_w)
                prm.fee5(client, prm.P + 0xbe4, 2160)
        if a.arm == 'pathA':
            log(folder, rep, 'arm', prm.arm(client, pathA_set(a.size_w)))
        elif a.arm == 'width':
            ps = prm.parameter_set(S122, width=a.t1_w, t2_width=4000, buffer_width=4000, keep_row5=True)
            ps['flags'] = prm.FLAG_T1 | prm.FLAG_QUARTER
            log(folder, rep, 'arm', prm.arm(client, ps))
        elif a.arm == 'self':
            ps = prm.parameter_set(S122, keep_row5=True)
            if a.t1_file:
                ps['t1'] = Path(a.t1_file).read_bytes()
                rep['t1_file'] = a.t1_file
            ps['flags'] = prm.FLAG_T1
            log(folder, rep, 'arm', prm.arm(client, ps))
        log(folder, rep, 'prm', prm.read(client))
        if a.rearm:
            log(folder, rep, 'EndLiveView_rearm', hex(camera.send(0x9202)[0]))
            time.sleep(1)
            log(folder, rep, 'size_4k', hex(camera.write(0x1016, (0xd0a0,), bytes([size0 if size0 in (0, 1, 2) else 0]))[0]))
            time.sleep(2)
            log(folder, rep, 'D0A0', client.property(0xd0a0))
        if client.property(0xd1f0) != 1:
            log(folder, rep, 'D1F0', hex(camera.write(0x1016, (0xd1f0,), b'\x01')[0]))
        log(folder, rep, 'StartLiveView', hex(camera.send(0x9201)[0]))
        time.sleep(2.0)
        if a.arm != 'none':
            log_prm(client, folder, rep, 'prm_before_record')
        log(folder, rep, 'D0A4_before', client.property(0xd0a4))
        log(folder, rep, 'lv_preview', lv(camera, folder / 'lv-preview.jpg'))
        code, params = camera.send(0x920a)
        t0 = time.monotonic()
        log(folder, rep, 'StartMovieRecord', hex(code))
        handle = None
        if code != 0x2001:
            log(folder, rep, 'refused_state', dict(D0A4=client.property(0xd0a4), events=events(camera)))
            if a.arm != 'none':
                log_prm(client, folder, rep, 'prm_record_refused')
        if code == 0x2001:
            try:
                time.sleep(2)
                if not a.no_lv:
                    log(folder, rep, 'lv_rec', lv(camera, folder / 'lv-rec.jpg'))
                regs = {hex(x): client.words(x).hex() for x in (0x20069540, 0x20069e00, 0x20069e10, 0x20069e70, 0x20069ed0, 0x20380040, 0x2038040c, 0x203c040c, 0x20068210)}
                log(folder, rep, 'regs_rec', regs)
                imp = {hex(x): client.words(x).hex() for x in (0x20380360, 0x203c0360, 0x20380010, 0x203c0010)}
                imp.update({'svc': client.ram(0xc180afc0, 0x60).hex(), 'state': client.ram(0xc1801ce0, 0x10).hex()})
                log(folder, rep, 'imp_rec', imp)
                time.sleep(1)
                log(folder, rep, 'line_count_1s', client.words(0x20069540).hex())
                if a.arm != 'none':
                    log_prm(client, folder, rep, 'prm_during_record')
                time.sleep(max(0, a.seconds - (time.monotonic() - t0)))
            finally:
                code, _ = camera.send(0x920b)
                log(folder, rep, 'EndMovieRecord', [hex(code), round(time.monotonic() - t0, 2)])
            for _ in range(10):
                time.sleep(1.5)
                ev = events(camera)
                log(folder, rep, 'events', ev)
                added = [p for c, p in ev if c == '0x4002'] if isinstance(ev, list) else []
                if added:
                    handle = int(added[0], 16)
                    break
        if a.arm != 'none':
            log_prm(client, folder, rep, 'prm_before_disarm')
            prm.disarm(client, S122)
            log(folder, rep, 'disarm', prm.read(client))
        log(folder, rep, 'D0A4_after', client.property(0xd0a4))
        log(folder, rep, 'EndLiveView', hex(camera.send(0x9202)[0]))
        time.sleep(2)
        if handle:
            log(folder, rep, 'fetch', fetch(camera, handle, folder))
        time.sleep(3)
    mov = next(folder.glob('*.MOV'), None)
    if mov:
        log(folder, rep, 'measure', measure(mov, folder))
    print(json.dumps(dict(folder=str(folder))))


def amp(r, period):
    import numpy as np
    r = r - np.convolve(np.pad(r, 40, mode='edge'), np.ones(81) / 81, 'valid')
    n = len(r); t = np.arange(n); w = np.hanning(n)
    return float(2 * abs((r * w * np.exp(-2j * np.pi * t / period)).sum()) / w.sum())


def measure(path, folder=None):
    import av
    import numpy as np
    from PIL import Image
    c = av.open(str(path))
    v = c.streams.video[0]
    acc, k, first, sar = None, 0, None, str(v.codec_context.sample_aspect_ratio)
    for f in c.decode(v):
        x = f.to_ndarray(format='gray').astype(float)
        if first is None:
            first = f.to_ndarray(format='rgb24')
        acc = x if acc is None else acc + x
        k += 1
        if k == 30:
            break
    a = acc / k
    H, W = a.shape
    rows = a[H // 10:H * 9 // 10]
    p28 = max((amp(rows[:, W // 10:W * 2 // 3].mean(axis=1), p), p) for p in np.arange(26.5, 29.6, .1))
    cols = a[H // 10:H * 9 // 10, :].mean(axis=0)
    comb = max((amp(cols[W // 10:W * 9 // 10], p), p) for p in np.arange(12, 30.1, .2))
    # right band: neighbour-column correlation of the frame, last 120 columns vs centre
    g = first.mean(axis=2)

    def corr(x0, x1):
        aa, bb = g[:, x0:x1 - 1].ravel(), g[:, x0 + 1:x1].ravel()
        return round(float(np.corrcoef(aa, bb)[0, 1]), 3)
    c2 = av.open(str(path))
    prev, distinct, total = None, 0, 0
    for f in c2.decode(c2.streams.video[0]):
        x = f.to_ndarray(format='gray')[::8, ::8].astype(np.int16)
        if prev is None or np.abs(x - prev).mean() > 0.6:
            distinct += 1
        prev, total = x, total + 1
    res0 = dict(distinct_frames=distinct, decoded_frames=total)
    res = dict(res0, width=W, height=H, frames=k, sar=sar, p28=round(p28[0], 3), p28_units='gray_code_values', p28_period=round(float(p28[1]), 2),
               col_ripple=round(comb[0], 3), col_period=round(float(comb[1]), 2),
               corr_centre=corr(W // 2, W // 2 + 120), corr_right=corr(W - 120, W),
               right_mean=round(float(g[:, -60:].mean()), 1), centre_mean=round(float(g[:, W // 2:W // 2 + 60].mean()), 1))
    if folder:
        Image.fromarray(first).resize((W // 4, H // 4)).save(folder / 'frame0-quarter.png')
        Image.fromarray(first[:, W - 400:]).resize((200, H // 2)).save(folder / 'frame0-right400.png')
    return res


def main():
    p = argparse.ArgumentParser()
    p.add_argument('cmd', choices=('id', 'rec', 'measure'))
    p.add_argument('file', nargs='?')
    p.add_argument('--label', default='test')
    p.add_argument('--output', type=Path, default=OUT)
    p.add_argument('--seconds', type=float, default=6)
    p.add_argument('--arm', default='none', choices=('none', 'pathA', 'self', 'width'))
    p.add_argument('--t1-w', type=int, default=3440)
    p.add_argument('--rearm', action='store_true', help='arm at 1080p, then enter 4K (mode setup sees the parameters)')
    p.add_argument('--no-lv',action='store_true', help='no GetLiveViewImage during recording')
    p.add_argument('--enc-w',type=int, default=0, help='P+0xbe0 encoder width (0 = stub default 3248)')
    p.add_argument('--t1-file', help='0x178-byte T1 type-8 record to arm (FLAG_T1 only)')
    p.add_argument('--size-w', type=int, default=3248)
    a = p.parse_args()
    if a.cmd == 'measure':
        print(json.dumps(measure(Path(a.file), Path(a.file).parent)))
    elif a.cmd == 'id':
        with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
            client = DebugClient(camera)
            client.ram_via_words = True
            print('identify', client.probe())
            print('D1A6/D0A0/D0A4/D1F0', [client.property(c) for c in (0xd1a6, 0xd0a0, 0xd0a4, 0xd1f0)])
            print('rom_s122', rom_ok(client))
            print('prm', prm.read(client))
    else:
        rec(a)


if __name__ == '__main__':
    main()
