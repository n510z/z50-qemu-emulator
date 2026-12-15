# SPDX-License-Identifier: GPL-2.0-or-later
"""Record a genuine Nikon Z50 .MOV clip onto a virtual FAT32 SD card via real firmware.

Runs unmodified Nikon Z50 C2.60 (or Open Gate S144) ARM firmware in QEMU and drives
its native DCF allocator (0x1026e9b9), MOVS_RM pool/session setup (0x1026dbd7,
0x1026dd09, 0x1027649b, 0x10294b89), MOVS_RM prepare/push/stop/metadata/finalize
APIs (0x1026cf3f, 0x102772ef, 0x1026cf95, 0x1026cf9f, 0x1026cfb7), EXPEED 6 H.264
encoder model (0x24070000, IRQ 110), and MOVFS_R FAT32 container writer.

Honest boundary: this invokes the firmware's native recording control APIs directly
after full RTOS boot; autonomous physical REC-button capture from APPLV is tracked
separately. No host code creates or patches the .MOV file.
"""
import argparse
import json
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

import boot_health
import fat_list
import record_probe
import z50_input
from boot_z50 import ROOT
from session_z50 import Session, sd_copy, discard_sd_copy


def call02(session, fn, args, **kw):
    """Invoke a native firmware function on CPU thread 02 via 0x10172d3e."""
    original = session.run_to

    def run_to(address, seconds=20, **kw2):
        for _ in range(30):
            for _ in range(16):
                original(record_probe.CALL_SITES['02'], seconds, **kw2)
                if 'thread:02;' in session.packet:
                    return
            session.run_for(0.2)
        raise RuntimeError('Thread 02 never reached 0x10172d3e')

    session.run_to = run_to
    try:
        res = session.input(fn, args, **kw)
    finally:
        del session.run_to
    return int(res['registers']['r0'], 16), res.get('observations', [])


def write_chunked(session, addr, data, chunk=1536):
    mv = memoryview(data)
    for off in range(0, len(data), chunk):
        part = bytes(mv[off:off + chunk])
        reply = session.remote.command(f'M{addr + off:x},{len(part):x}:{part.hex()}')
        if reply != 'OK':
            raise RuntimeError(f'GDB M write failed at 0x{addr + off:x}: {reply!r}')


def write_nv12_colorbars(session, y_addr, uv_addr, width, height):
    bars = [
        (235, 128, 128),  # White
        (210,  16, 146),  # Yellow
        (170, 166,  16),  # Cyan
        (145,  54,  34),  # Green
        (106, 202, 222),  # Magenta
        ( 81,  90, 240),  # Red
        ( 41, 240, 110),  # Blue
        ( 16, 128, 128),  # Black
    ]
    bw = width // len(bars)
    y_row = bytearray(width)
    uv_row = bytearray(width)
    for idx, (yv, uv, vv) in enumerate(bars):
        x0 = idx * bw
        x1 = width if idx == len(bars) - 1 else (idx + 1) * bw
        y_row[x0:x1] = bytes([yv]) * (x1 - x0)
        for x in range(x0, x1, 2):
            uv_row[x] = uv
            uv_row[x + 1] = vv
    y_band = bytearray(width)
    for x in range(width):
        y_band[x] = 235 if ((x // 64) % 2 == 0) else 20
    y_plane = bytearray(width * height)
    for row in range(height):
        src = y_band if (80 <= row < 120 or height - 120 <= row < height - 80) else y_row
        y_plane[row * width:(row + 1) * width] = src
    uv_plane = bytes(uv_row) * (height // 2)
    write_chunked(session, y_addr, y_plane)
    write_chunked(session, uv_addr, uv_plane)


def record_mov(firmware, sd_image, out_mov, width=1920, height=1080, native_mode=(1, 2, 0),
               menu_quality=0, opengate_magic=False, frames=15, compact=False, colorbars=True, out_dir=None):
    sd_work = sd_copy(sd_image, 'rec-mov')
    before = fat_list.entries(sd_work)
    env = z50_input.shooting_env(full_battery=True, tft_normal=True)
    env.update(boot_health.calibration_nor()[0])
    env.update({
        'Z50_IMP_MODEL': '1',
        'Z50_SDES_MODEL': '1',
        'Z50_EXMCU_SERIAL_IDLE_TEST': '1',
        'Z50_EXMCU_CAPTURE_SYNC_TEST': '1',
        'Z50_TIMER_CLOCK0_HZ': '50000000',
        'Z50_SD_WRITE_BUSY_US': '200',
    })
    if compact:
        env['Z50_H264_COMPACT'] = '1'

    session = Session('rec-mov', firmware=firmware, sd_image=sd_work, sd_writable=True,
                      frame_video='synthetic', h264_model=True, lcd_live_bridge=True,
                      copy_fill_model=True, device_env=env, output=out_dir)
    h264_lines = []
    try:
        session.run_to(0x10035708, seconds=180)
        for _ in range(25):
            session.run_for(2.5)
            if z50_input.power_state(session)[0] == 4:
                break
        session.run_for(2.0)

        if opengate_magic:
            record_probe.write(session, 0xd0395ec4, struct.pack('<I', 0x3154474f))
        if menu_quality:
            record_probe.write(session, record_probe.MENU_QUALITY_B04, menu_quality.to_bytes(4, 'little'))
            record_probe.write(session, record_probe.PROPERTY_151C, menu_quality.to_bytes(4, 'little'))

        y_addr, uv_addr = 0xeb000000, 0xeb800000
        if colorbars and not compact:
            write_nv12_colorbars(session, y_addr, uv_addr, width, height)

        buf, _ = call02(session, record_probe.MALLOC, [0x100, 0], seconds=30)
        blob = bytearray(0x100)
        struct.pack_into('<HBBBBBBH', blob, 0x70, 2026, 12, 10, 12, 0, 0, 0, 0)
        struct.pack_into('<IIII', blob, 0x80, buf, buf + 0x20, 1, buf + 0x70)
        record_probe.write(session, buf, bytes(blob))
        r_dcf, _ = call02(session, 0x1026e9b9, [buf + 0x80], seconds=30)
        if r_dcf != 1:
            raise RuntimeError(f'DCF allocator 0x1026e9b9 failed: r0={r_dcf}')
        dcf_handle, real_path_ptr = struct.unpack_from('<II', session.remote.memory(buf + 0x80, 0x40), 0x10)
        real_path = session.remote.memory(real_path_ptr, 48).split(b'\0')[0].decode('ascii', 'replace')

        call02(session, 0x1026dbd7, [dcf_handle, 0, 0], seconds=30)
        call02(session, 0x1026dd09, [], seconds=30)
        call02(session, 0x1027649b, [2, 0xe0000000, 0x02400000], seconds=30)
        call02(session, 0x1027649b, [3, 0xe4000000, 0x01000000], seconds=30)
        call02(session, 0x1027649b, [4, 0xe5000000, 0x05800000], seconds=30)
        call02(session, 0x10294b89, [1, buf + 0xc0], seconds=30)

        fs_vtable = session.remote.memory(0xc2895b64, 0x18)
        desc = bytearray(0x1c)
        struct.pack_into('<HH', desc, 0x02, width, width)
        struct.pack_into('<HHH', desc, 0x0a, width, height, 0)
        struct.pack_into('<II', desc, 0x14, y_addr, uv_addr)
        desc_buf, _ = call02(session, record_probe.MALLOC, [0x1c, 0], seconds=30)
        record_probe.write(session, desc_buf, bytes(desc))

        req = bytearray(record_probe.control_request(native_mode, 1500000, real_path_ptr))
        req[0x04:0x1c] = fs_vtable
        struct.pack_into('<QII', req, 0x48, 0x80000000, 0x8000, 0)
        call02(session, 0x1026cf3f, [('scratch', 0)], payload=bytes(req), seconds=30)
        for _ in range(100):
            if (session.remote.memory(record_probe.CONTROL_STAGE, 1)[0] == 1
                    and session.remote.memory(0xc180a7c4, 1)[0] != 0):
                break
            session.run_for(0.05)

        remaining = max(1, frames)
        while remaining > 0:
            batch = min(45, remaining)
            call02(session, 0x102772ef, [('scratch', 0)],
                   payload=struct.pack('<III', desc_buf, 1, batch - 1), seconds=30)
            session.run_for(max(2.0, batch * 0.12))
            remaining -= batch

        call02(session, 0x1026cf95, [], seconds=30)
        for _ in range(80):
            if session.remote.memory(record_probe.CONTROL_STAGE, 1)[0] == 2:
                break
            session.run_for(0.5)
        call02(session, 0x1026cf9f, [('scratch', 0)], payload=bytes(16), seconds=30)
        session.run_for(1.5)
        call02(session, 0x1026cfb7, [], seconds=30)
        for _ in range(60):
            if session.remote.memory(record_probe.CONTROL_STAGE, 1)[0] == 0:
                break
            session.run_for(0.5)
        session.run_for(3.0)
        stage_bytes = session.remote.memory(record_probe.CONTROL_STAGE, 8)
        dev = (session.out / 'devices.log').read_text(errors='replace')
        h264_lines = [l for l in dev.splitlines() if 'Z50_H264' in l]
    finally:
        session.close()

    try:
        after = fat_list.entries(sd_work)
        created = [e for e in after if e not in before]
        guest_path = '/' + real_path.split(':', 1)[-1].lstrip('\\').replace('\\', '/')
        mov_bytes = fat_list.read_file(sd_work, guest_path)
        out_mov = Path(out_mov)
        out_mov.parent.mkdir(parents=True, exist_ok=True)
        out_mov.write_bytes(mov_bytes)
    finally:
        discard_sd_copy(sd_work, keep=False)

    return {
        'firmware': str(firmware),
        'guest_path': real_path,
        'output_mov': str(out_mov),
        'size_bytes': len(mov_bytes),
        'control_stage_hex': stage_bytes.hex(),
        'h264_events': h264_lines,
        'sd_entries_created': created,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, default=Path(r'Z:\proshivka\mv10\apps\out\usbw\EG1630WO.BIN'))
    p.add_argument('--sd-image', type=Path, default=Path(r'C:\tmp\sd-4gb.img'))
    p.add_argument('--output', type=Path, required=True, help='Where to extract the firmware-written .MOV')
    p.add_argument('--preset', choices=['1080p-colorbars', '4k-compact', 'opengate-s144'], default='1080p-colorbars')
    p.add_argument('--frames', type=int, default=15)
    args = p.parse_args()

    if args.preset == 'opengate-s144':
        fw = args.firmware
        if fw == Path(r'Z:\proshivka\mv10\apps\out\usbw\EG1630WO.BIN'):
            fw = ROOT / 'output/open-gate-s144/EG1630WE.BIN'
        info = record_mov(fw, args.sd_image, args.output, width=3216, height=2160,
                          native_mode=(0, 2, 1), menu_quality=1, opengate_magic=True,
                          frames=max(args.frames, 30), compact=True, colorbars=False)
    elif args.preset == '4k-compact':
        info = record_mov(args.firmware, args.sd_image, args.output, width=3840, height=2160,
                          native_mode=(0, 2, 0), menu_quality=0, frames=max(args.frames, 30),
                          compact=True, colorbars=False)
    else:
        info = record_mov(args.firmware, args.sd_image, args.output, width=1920, height=1080,
                          native_mode=(1, 2, 0), menu_quality=0, frames=args.frames,
                          compact=False, colorbars=True)

    print(json.dumps(info, indent=2))
    if shutil.which('ffprobe'):
        subprocess.run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', str(args.output)], check=True)


if __name__ == '__main__':
    main()
