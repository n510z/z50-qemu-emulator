"""S84 live video parameters over USB (FEE5 writes, FEE2 read-back). Movie mode only.

A parameter set is derived from an EG image (e.g. output/open-gate-s114/EG1630VL.BIN): its 4K T1/T2
records, size-table entries and ISP row 5, plus the buffer stride/width/height for its width.
Overrides: --width/--in-width/--b/--stride/--height/--size-from-width. The magic is written last;
disarm clears it and restores the ISP row 5 from the --from image (the row lives in RAM and is not
gated by the magic).

S115 П2 coherent plan (beat-free 3248): --width 3248 --in-width 5278 --b 826 keeps the camera-proven
13/8 filter banks and makes the resizer output width equal the encoder width, so the IMP1 cascade
runs 1:1 instead of resampling 3446->3248 (the measured 13-16 px grid). b=826 sits on the camera-fit
4/9 line b = round(492 + (4000-W)*4/9) (exact at 4000/492, 3968/506, 3446/738, 3440/741) and is a
hypothesis until the camera run; the acceptance window at 3446 was 738..1392, so 850..900 is the
safe sweep start if 826 stalls.

  z50_params.py show   [--from IMG]          print the set (no camera)
  z50_params.py arm    --from IMG [...]      write P + ISP row 5, verify, set magic
  z50_params.py disarm [--from IMG]          magic 0, ISP row 5 = --from image
  z50_params.py read                         dump P header and hit counters
"""
import argparse, json, struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[2]
BASE = 0x10020000
S84 = ROOT/'output/open-gate-s84/EG1630UR.BIN'
P, P_MAGIC = 0xd038c000, 0x314d5250
OFF = dict(flags=4, stride=8, width=0xa, height=0xc, hit_t1=0x14, hit_t2=0x18, hit_size=0x1c, hit_buf=0x20,
           t1=0x100, t2=0x300, size1=0x400, size2=0x404, tiles=0x28, hit_tiles=0x2c, unit=0x420, hit_unit=0x30, imp_rect=0x34, hit_imp_rect=0x38, quarter=0x3c, hit_quarter=0x40)
T1_STOCK, T1_LEN, T2_STOCK, T2_LEN = 0x1136d14c, 0x178, 0x1136e0c8, 0x94
SIZE_ENTRIES = (0x1136b1b4, 0x1136b1c0)
ISP_ROW5_EG, ISP_ROW5_RAM = 0x11e07e64, 0xc18fa850
UNIT_RECORD, UNIT_LEN = 0x11304f00, 0x1c      # table 0x11304ec8 index 2: 4K record width of unit 0x2020 (+0x18)
FLAG_T1, FLAG_T2, FLAG_SIZE, FLAG_BUF, FLAG_TILES, FLAG_UNIT, FLAG_RECT, FLAG_QUARTER = 1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80      # tiles: S85+, unit 0x2020: S87+, IMP rect: S88+, buffers 0x22/0x24: S89+


def region(image, at, n):
    return image[at-BASE:at-BASE+n]


def predicted_b(width):
    """Camera-fit 4/9 line: b = round(492 + (4000-W)*4/9) = (20432 - 4*W)/9.
    Exact at all four camera line points; hypothesis for new widths."""
    num = 20432 - 4*width
    return num // 9 if num > 0 else None


def parameter_set(source, width=None, stride=None, height=2268, tiles=None, buffer_width=None,
                  keep_row5=False, size_source=None, t2_width=None, in_width=None, b=None,
                  size_from_width=False, size_height=2160):
    image = Path(source).read_bytes()
    sizes = Path(size_source).read_bytes() if size_source else image
    t1, t2 = bytearray(region(image, T1_STOCK, T1_LEN)), bytearray(region(image, T2_STOCK, T2_LEN))
    w = width or struct.unpack_from('<H', t1, 0x170)[0]
    row5 = bytearray(region(image, ISP_ROW5_EG, 32))
    # Output width lives in T1 +0x170, T2 +0x1a and ISP row 5 (input, two crops: margins kept); the filter stays as in the image.
    delta = w - struct.unpack_from('<H', t1, 0x170)[0]
    # t2_width bisects T1 +0x170 against T2 +0x1a; the two normally carry the same output width.
    struct.pack_into('<H', t1, 0x170, w); struct.pack_into('<H', t2, 0x1a, t2_width or w)
    # in_width: T1 +0x172 input columns consumed (Nikon keeps in_w = out_w*num/den;
    # 13/8 at 3248 consumes 5278 of the 5600 sensor columns).
    if in_width is not None:
        struct.pack_into('<H', t1, 0x172, in_width)
    # b: T2 +0x7c line-buffer parameter, width-coupled (camera: 492 at 4000, 738 at 3446).
    if b is not None:
        struct.pack_into('<H', t2, 0x7c, b)
    for off in () if keep_row5 else (0, 0x10, 0x18):
        struct.pack_into('<H', row5, off, struct.unpack_from('<H', row5, off)[0] + delta)
    # Pyramid buffers 0x22/0x24 are written by the resizer's second channel at T2 output / 4 and / 8
    # (S126): declaring T1/4 while T2 stays 4000 made unit 0x2020 read 861 px rows (pitch 3888) out of
    # 1000 px rows (pitch 4512) -> the 27.94-row grid of S94..S122.
    pw = t2_width or w
    bw = buffer_width or w      # bisect: buffer/IMP width apart from the resizer output width
    s = stride or (6000 if bw == 4000 else (bw*3//2+15) & ~15)
    unit = bytearray(region(image, UNIT_RECORD, UNIT_LEN))
    struct.pack_into('<H', unit, 0x18, bw)
    # +8/+0xc/+0x10 follow the width in every stock record: 0x3000 at 5600, 0x2249 at 4000, 0x1000 at 1866.
    struct.pack_into('<3I', unit, 8, *[round(0x3000*bw/5600)]*3)
    # The S84-lineage size stubs bypass the central table, so a source image may
    # still carry the stock 3840x2160 entries there; size_from_width derives the
    # coded pair instead of copying it.
    if size_from_width:
        size1 = size2 = struct.pack('<2H', bw, size_height)
    else:
        size1, size2 = region(sizes, SIZE_ENTRIES[0], 4), region(sizes, SIZE_ENTRIES[1], 4)
    return dict(source=str(source), width=bw, stride=s, height=height, t1=bytes(t1), t2=bytes(t2),
                size1=size1, size2=size2,
                isp_row5=bytes(row5),
                tiles=tiles, unit=bytes(unit), imp_rect=(bw-20) << 16 | 10,      # stock 3980 from x=10 at width 4000
                quarter=pw//4 | (pw//8) << 16,      # stock 1000/500 at T2 output width 4000
                flags=FLAG_T1 | FLAG_T2 | FLAG_SIZE | FLAG_BUF | FLAG_UNIT | FLAG_RECT | FLAG_QUARTER | (FLAG_TILES if tiles else 0))


def words(data):
    data = data + bytes(-len(data) % 4)
    return [struct.unpack_from('<I', data, i)[0] for i in range(0, len(data), 4)]


def plan(ps):
    """(address, value) writes in order; magic last."""
    out = [(P, 0), (P+OFF['flags'], 0)]
    out += [(P+OFF['t1']+4*i, v) for i, v in enumerate(words(ps['t1']))]
    out += [(P+OFF['t2']+4*i, v) for i, v in enumerate(words(ps['t2']))]
    out += [(P+OFF['size1'], words(ps['size1'])[0]), (P+OFF['size2'], words(ps['size2'])[0])]
    out += [(P+OFF['stride'], ps['stride'] | ps['width'] << 16), (P+OFF['height'], ps['height'])]
    out += [(P+OFF['unit']+4*i, v) for i, v in enumerate(words(ps['unit']))]
    out += [(P+OFF['imp_rect'], ps['imp_rect']), (P+OFF['quarter'], ps['quarter'])]
    out += [(P+OFF[k], 0) for k in ('hit_t1', 'hit_t2', 'hit_size', 'hit_buf', 'hit_tiles', 'hit_unit', 'hit_imp_rect', 'hit_quarter')]
    out += [(P+OFF['tiles'], (ps.get('tiles') or 0) | ps['width'] << 16)]
    out += [(ISP_ROW5_RAM+4*i, v) for i, v in enumerate(words(ps['isp_row5']))]
    out += [(P+OFF['flags'], ps['flags']), (P, P_MAGIC)]
    return out


def fee5(client, address, value):
    client.require_video()
    response = client.camera.send(0x94fd, (0xfee5, address, value & 0xffffffff, 0, 0))
    client._record(0x94fd, (0xfee5, address, value, 0, 0), response)
    p = client._response(response)
    if p[1] != address or p[2] != value & 0xffffffff:
        raise ValueError(f'FEE5 read-back mismatch at {address:#x}: {p}')


def arm(client, ps):
    for address, value in plan(ps):
        fee5(client, address, value)
    head = client.ram(P, 0x10)
    if struct.unpack_from('<I', head, 0)[0] != P_MAGIC:
        raise ValueError('Magic not set')
    t1_w = struct.unpack_from('<H', ps['t1'], 0x170)[0]
    t1_in = struct.unpack_from('<H', ps['t1'], 0x172)[0]
    t2_b = struct.unpack_from('<H', ps['t2'], 0x7c)[0]
    return dict(width=ps['width'], t1_out_w=t1_w, t1_in_w=t1_in, t2_b=t2_b,
                predicted_b=predicted_b(ps['width']),
                stride=ps['stride'], height=ps['height'], flags=ps['flags'], tiles=ps.get('tiles'), source=ps['source'],
                writes=len(plan(ps)))


def disarm(client, source=S84):
    fee5(client, P, 0)
    stock = Path(source).read_bytes()
    for i, v in enumerate(words(region(stock, ISP_ROW5_EG, 32))):
        fee5(client, ISP_ROW5_RAM+4*i, v)


def read(client):
    head = client.ram(P, 0x44)
    w = struct.unpack('<17I', head)
    return dict(magic=hex(w[0]), flags=w[1], stride=w[2] & 0xffff, width=w[2] >> 16, height=w[3] & 0xffff,
                hit_t1=w[5], hit_t2=w[6], hit_size=w[7], hit_buf=w[8], tiles=w[10] & 0xffff, tile_width=w[10] >> 16, hit_tiles=w[11], hit_unit=w[12], imp_rect=hex(w[13]), hit_imp_rect=w[14], quarter=hex(w[15]), hit_quarter=w[16],
                isp_row5=[struct.unpack_from('<H', client.ram(ISP_ROW5_RAM, 32), i)[0] for i in range(0, 32, 4)])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('show', 'arm', 'disarm', 'read'))
    p.add_argument('--from', dest='source', type=Path, default=S84)
    p.add_argument('--tiles', type=int, help='S85+: forced IMP tile count for this width')
    p.add_argument('--width', type=int); p.add_argument('--stride', type=int); p.add_argument('--height', type=int, default=2268)
    p.add_argument('--in-width', dest='in_width', type=int, help='T1 +0x172 input columns consumed (13/8 at W: W*13/8)')
    p.add_argument('--b', dest='b', type=int, help='T2 +0x7c line-buffer parameter (4/9 line: 826 at 3248)')
    p.add_argument('--size-from-width', dest='size_from_width', action='store_true',
                   help='derive the coded size-table entries from the width instead of copying the source table')
    a = p.parse_args()
    if a.action == 'show':
        ps = parameter_set(a.source, a.width, a.stride, a.height, tiles=a.tiles, in_width=a.in_width,
                           b=a.b, size_from_width=a.size_from_width)
        print(json.dumps({k: (v.hex() if isinstance(v, bytes) else v) for k, v in ps.items()}, indent=1)); return
    from z50_ptp import WpdCamera
    from z50_debug import DebugClient
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client = DebugClient(camera); client.ram_via_words = True; client.probe()
        if a.action == 'arm':
            ps = parameter_set(a.source, a.width, a.stride, a.height, tiles=a.tiles, in_width=a.in_width,
                               b=a.b, size_from_width=a.size_from_width)
            print(json.dumps(arm(client, ps)))
        elif a.action == 'disarm':
            disarm(client, a.source); print('disarmed')
        print(json.dumps(read(client)))


if __name__ == '__main__':
    main()
