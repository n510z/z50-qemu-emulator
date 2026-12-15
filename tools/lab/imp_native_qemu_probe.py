# SPDX-License-Identifier: GPL-3.0-or-later
"""TZ v10 item 1, A-tier: run the native IMP configuration writers in QEMU.

Native firmware functions executed on the real S70R bytes inside QEMU (A):
  0x100bc20a  tile split (descriptor {type=2, +4 width}, dual flag, out record)
  0x10111050  size writer (ctx{+4 unit}, message {0,0,W,H} LE u16) -> +0x48
  0x10111126  tile writer (ctx, record {flag,n,overlap,first,mid,last})
  0x1011102e  dual-mode setup (ctx{+4 unit}, value) -> +0x20
Their register effects land in the v10 IMP model (Z50_IMP_MODEL=1) and are
compared with live camera USB dumps (S70R 4K record: 0x20380048=0x0fa008dc,
+0xbc=6, +0xc0=40, +0xc4/c8/cc=736/736/720, +0x20=0x3fffbfff; FHD record
0x074a0422 with 2 tiles 992/954).

Not claimed (D): the dual IMP job service 0x100e215c/0x100e1718/0x100e19f2
end-to-end - its live initialization depends on service queues this probe
does not fabricate; the hardware error path waits for the S77 journal.
"""
import argparse
import json
import struct
from pathlib import Path

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]

SPLIT, SIZE_WR, TILE_WR, DUAL_WR = 0x100bc20a, 0x10111050, 0x10111126, 0x1011102e
SCRATCH, REC = 0xd0394000, 0xd0394200

# Live camera values (reports/usb-captures/s70r-compare-1080-4k30.txt,
# s71-vs-s70r-4k-full.txt): 4K record dual, FHD record single.
CAMERA = {
    '4k': dict(size_word=0x0fa008dc, tiles=(6, 40, 736, 736, 720), dual=0x3fffbfff),
    'fhd': dict(size_word=0x074a0422, tiles=(2, 40, 992, 0, 954)),
}


def call(s, fn, args, seconds=30):
    return record_probe.call_on(s, '02', fn, args, seconds=seconds)[0]


def write_bytes(s, addr, data):
    record_probe.write(s, addr, data)

def read_reg(s, addr):
    return int.from_bytes(s.remote.memory(addr, 4), 'little')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=ROOT/'output/usb-debug-s70r/EG1630UC.BIN')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    report = dict(firmware=str(a.firmware), scope='native IMP config writers vs camera dumps',
                  job_service_run=False, error_path_modeled=False, passed=False)
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img',
                device_env={'Z50_IMP_MODEL': '1'})
    report['directory'] = str(s.out)
    try:
        s.run_to(0x100531bc, seconds=240)
        s.run_for(1)
        report['provenance'] = s.provenance
        checks = []

        for mode, unit, dual_flag in (('4k', 0, 1), ('fhd', 0, 0)):
            cam = CAMERA[mode]
            width, height = cam['size_word'] >> 16, cam['size_word'] & 0xffff
            base = 0x20380000 + unit * 0x40000

            # 1. tile split -> {first, mid, last, overlap, n}
            write_bytes(s, SCRATCH, bytes([2]) + bytes(3))
            write_bytes(s, SCRATCH + 4, width.to_bytes(2, 'little'))
            call(s, SPLIT, [SCRATCH, dual_flag, REC])
            raw = s.remote.memory(REC, 9)
            got_split = (int.from_bytes(raw[0:2], 'little'), int.from_bytes(raw[2:4], 'little'),
                         int.from_bytes(raw[4:6], 'little'), int.from_bytes(raw[6:8], 'little'), raw[8])
            want_split = (cam['tiles'][2], cam['tiles'][3], cam['tiles'][4], 40, cam['tiles'][0])
            checks.append(dict(check=f'{mode}.tile_split', got=list(got_split), want=list(want_split),
                               ok=got_split == want_split))

            # 2. size writer -> +0x48
            write_bytes(s, SCRATCH, bytes(4) + bytes([unit]) + bytes(3))
            write_bytes(s, REC, (0).to_bytes(4, 'little') + width.to_bytes(2, 'little')
                        + height.to_bytes(2, 'little'))
            call(s, SIZE_WR, [SCRATCH, REC])
            got = read_reg(s, base + 0x48)
            checks.append(dict(check=f'{mode}.size_0x48', got=hex(got),
                               want=hex(cam['size_word']), ok=got == cam['size_word']))

            # 3. tile writer -> +0xb8/+0xbc/+0xc0/+0xc4/+0xc8/+0xcc
            n, overlap, first, mid, last = cam['tiles']
            rec = bytes([1, 0]) + overlap.to_bytes(2, 'little') + first.to_bytes(2, 'little') \
                + mid.to_bytes(2, 'little') + last.to_bytes(2, 'little') + bytes([n, 0])
            write_bytes(s, SCRATCH, bytes(4) + bytes([unit]) + bytes(3))
            write_bytes(s, REC, rec)
            call(s, TILE_WR, [SCRATCH, REC])
            got_tiles = [read_reg(s, base + off) for off in (0xb8, 0xbc, 0xc0, 0xc4, 0xc8, 0xcc)]
            want_tiles = [1, n, overlap, first, mid, last]
            checks.append(dict(check=f'{mode}.tile_regs', got=got_tiles, want=want_tiles,
                               ok=got_tiles == want_tiles))

            # 4. dual setup -> +0x20 (only meaningful in the 4K dual case)
            write_bytes(s, SCRATCH, bytes(4) + bytes([unit]) + bytes(3))
            call(s, DUAL_WR, [SCRATCH, cam['dual'] if dual_flag else 0])
            got_dual = read_reg(s, base + 0x20)
            want_dual = cam['dual'] if dual_flag else 0
            checks.append(dict(check=f'{mode}.dual_0x20', got=hex(got_dual), want=hex(want_dual),
                               ok=got_dual == want_dual))

        # 5. TZ v10 A-tier completion: native IMP config APPLY through the
        #    real service helper 0x100e281a(ctx, cfg0) - the function that
        #    setup 0x100e215c calls before run 0x100e1718. cfg0 fields follow
        #    the camera geometry (Unicorn-verified writer layout); the QEMU
        #    boot provides the live RAM objects a bare Unicorn run lacks.
        write_bytes(s, SCRATCH, bytes(4) + bytes([0]) + bytes(3))
        cfg = bytearray(0x60)
        struct.pack_into('<2B4H2B', cfg, 0x10, 1, 0, 40, 736, 736, 720, 6, 0)
        struct.pack_into('<6B', cfg, 0x1c, 1, 0, 0, 0, 1, 0)
        cfg[0x26] = cfg[0x27] = 1
        struct.pack_into('<4H', cfg, 0x2c, 4000, 2268, 4000, 2268)
        write_bytes(s, SCRATCH + 0x100, bytes(cfg))
        applied = call(s, 0x100e281a, [SCRATCH, SCRATCH + 0x100], seconds=20)
        got_tiles_apply = [read_reg(s, 0x20380000 + off) for off in (0xb8, 0xbc, 0xc0, 0xc4, 0xc8, 0xcc)]
        got_size_apply = read_reg(s, 0x20380000 + 0x48)
        checks.append(dict(
            check='native_config_apply',
            returned=applied,
            tiles=got_tiles_apply,
            tiles_want=[1, 6, 40, 736, 736, 720],
            size=hex(got_size_apply), size_want=hex(0x0fa008dc),
            ok=got_tiles_apply == [1, 6, 40, 736, 736, 720]
            and got_size_apply == 0x0fa008dc))
        report['checks'] = checks
        report['job_service_config_apply'] = 'native 0x100e281a executed; setup 0x100e215c and run 0x100e1718 need the live IMPMIPU message queue (D)'
        report['outcome'] = 'completed'
    except Exception as exc:
        report['outcome'], report['error'] = 'emulation_error', repr(exc)[:400]
    finally:
        s.close()
    report['guest_faults'] = guest_fault_evidence(s.out)
    report['passed'] = (report.get('outcome') == 'completed'
                        and len(report.get('checks', [])) == 9
                        and all(c['ok'] for c in report.get('checks', []))
                        and not report['guest_faults'].get('exceptions')
                        and s.provenance.get('source_matches_build_manifest')
                        and s.provenance.get('binary_matches_build_manifest'))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({k: report.get(k) for k in ('passed', 'outcome', 'error',
                                                 'failed_checks')}))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
