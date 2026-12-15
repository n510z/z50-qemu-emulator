# SPDX-License-Identifier: GPL-2.0-or-later
"""Open the live QEMU LCD and operate camera keys. Close the window to stop QEMU."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading

from boot_z50 import make_output
from boot_z50 import ROOT


class DeviceCounts:
    """Consume complete log lines once. A long session can log hundreds of MB."""
    def __init__(self):
        self.offset = self.dma = self.h264 = 0

    def update(self, path):
        with path.open('rb') as src:
            if path.stat().st_size < self.offset:
                self.offset = self.dma = self.h264 = 0
            src.seek(self.offset)
            for line in src:
                if not line.endswith(b'\n'):
                    break
                self.dma += line.count(b'Z50_FRAME_DMA ')
                if line.startswith(b'Z50_H264_STREAM '):
                    self.h264 = 0
                elif line.startswith(b'Z50_H264_ENCODE '):
                    # The model logs frame 0 and every 30th frame, not every AU.
                    frame = re.search(rb'\bframe=(\d+)', line)
                    self.h264 = int(frame[1]) + 1 if frame else self.h264 + 1
                elif line.startswith(b'Z50_H264_STOP '):
                    final = re.search(rb'\bframes=(\d+)', line)
                    if final:
                        self.h264 = int(final[1])
                self.offset += len(line)


def status_text(remote, pwr, lcd_info, counts):
    """C2.60. LCD geometry alone cannot identify the sensor crop or MOV size."""
    def read(addr, size=4):
        return int.from_bytes(remote.memory(addr, size), 'little')

    size = int(lcd_info.get('live_size', '0'), 16)
    lcd = f'{size & 0xffff}x{size >> 16}' if int(lcd_info.get('live_on', '0'), 16) else 'off'
    svc, cap = read(0xc18c05f9, 1), read(0xc18db25c, 1)
    ready, lock = read(0xc18c0658), read(0xc182c8dc)
    err = read(0xc24dfb0c)
    card = read(0xc18e70c0, 1)
    mask = read(0xc18e70c4)
    sd = 'OK' if card == 1 and not mask else (f'{mask:x}' if mask else 'wait')
    prep = read(0xc18c0609, 1)
    return (f'Power {pwr} | LCD {lcd} | OSD {lcd_info.get("osd_on")} | '
            f'S15 {svc} Cap {cap} Ready {ready} Lock {lock} | '
            f'SD {sd} Prep {prep} DMA {counts.dma} H264 {counts.h264}' + (f' | Err {err:08x}' if err else ''))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sd-image', type=Path, required=True)
    parser.add_argument('--save-card', type=Path, help='Keep guest writes in a new copy of the supplied card')
    parser.add_argument('--firmware', type=Path, default=ROOT/'firmware/extracted/z50-eg-stock.bin')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--sensor-image', type=Path)
    source.add_argument('--frame-image', type=Path, help='Scene for the full-resolution RAW frame device')
    source.add_argument('--frame-video', help="Moving video file, frame folder, or 'synthetic' Open Gate test chart")
    parser.add_argument('--h264-model', action='store_true', help='Enable EXPEED 6 H.264 encoder model (0x24070000, IRQ 110)')
    parser.add_argument('--h264-all-intra', action='store_true', help='Encode every frame as IDR when H.264 model is enabled')
    parser.add_argument('--lcd-live-bridge', action='store_true', help='Bridge virtual sensor/video frames into LCD live layer')
    parser.add_argument('--disp-lut-model', action='store_true', help='Emulate JDSDISP3A LCH View-LUT (LTBLASET 0x201444C0)')
    parser.add_argument('--copy-fill-model', action='store_true', help='Enable XDMAC fixed-source OCRAM fill (Z50_COPY_FILL_MODEL=1) for MOVFS_R')
    parser.add_argument('--mipu-lut-model', action='store_true', help='Emulate EXPEED 6 MIPU 15-bit multibit Color & Tone LUT (0x20380000)')
    parser.add_argument('--mipu-lut-file', type=Path, help='Load a 3D .cube or .mipulut preset into EXPEED 6 MIPU 15-bit Real-LUT')
    parser.add_argument('--live-view', action='store_true',
                        help='S179 Live View experiment with paired TG, virtual lens and EXMCU keys')
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument('--iip-row-input', action='store_true',
                        help='S182 experimental Live View timing with a writable SD copy')
    timing.add_argument('--iip-stream', action='store_true',
                        help='S184 experimental WI stream with a writable SD copy (use --ftz --icount-shift 5)')
    parser.add_argument('--paced-ftz', action='store_true',
                        help='Enable 10 Hz video preparation and H.264 input flow control with --ftz --iip-stream')
    parser.add_argument('--encode-input', action='store_true',
                        help='Use the WI IIP video windows and x264 for REC with --ftz --iip-stream')
    parser.add_argument('--iip-grid', action='store_true', help='Require a supported WI movie grid during REC')
    parser.add_argument('--lv-diagnostics', action='store_true',
                        help='Experimental Live View interrupts and fixed ISP statistics replay')
    parser.add_argument('--usb-idle', action='store_true',
                        help='Model disconnected USB controller startup (no host or transfers)')
    spi3 = parser.add_mutually_exclusive_group()
    spi3.add_argument('--virtual-lens', action='store_true',
                      help='Hot-plug a virtual 50 mm f/2.8 lens after 42 virtual seconds on stock C2.60, 17.5 otherwise')
    spi3.add_argument('--ftz', action='store_true',
                      help='Experimental FTZ + 18-35 mm lens profile (partial S177 replay)')
    spi3.add_argument('--spi3-idle', action='store_true',
                        help='Model SPI3 reset status and clearing pending IRQs, without data transfer')
    parser.add_argument('--selector', choices=('photo', 'movie'), default='movie',
                        help='Initial EXMCU shooting selector')
    dial = parser.add_mutually_exclusive_group()
    dial.add_argument('--mode-dial', type=str.upper, choices=('P','S','A','M','AUTO'),
                      help='Exposure mode on the physical dial (default M)')
    dial.add_argument('--key-word8', type=int, choices=(0,1,2,3,10), help='Raw exposure dial code')
    parser.add_argument('--icount-shift', type=int, choices=range(7), default=6,
                        help='QEMU virtual ns per instruction = 2 ** shift; 6 preserves boot timing')
    parser.add_argument('--no-full-battery', action='store_true', help='Keep stock low-battery MCU frame instead of 4-bar AC power')
    parser.add_argument('--initial-frame', type=Path, help='Show a labeled saved screen during startup')
    args = parser.parse_args()
    if args.iip_grid:
        args.encode_input = True
    if args.encode_input:
        if args.icount_shift != 5 or args.frame_image or args.sensor_image:
            parser.error('--encode-input requires --icount-shift 5 and a video source')
        args.paced_ftz = args.h264_model = True
    if args.paced_ftz and not (args.iip_stream and args.ftz):
        parser.error('--paced-ftz requires --iip-stream and --ftz')
    scratch_preview = args.iip_row_input or args.iip_stream
    if scratch_preview:
        args.live_view = True
        if not args.sd_image:
            parser.error('IIP timing profiles require an SD image')
    if args.live_view:
        if args.spi3_idle:
            parser.error('--live-view needs a virtual lens')
        args.virtual_lens = not args.ftz
        if not (args.frame_image or args.frame_video):
            if args.sensor_image:
                parser.error('--live-view requires a frame source')
            args.frame_video = 'synthetic'
    wish = shutil.which('wish') or Path('C:/msys64/mingw64/bin/wish.exe')
    if not Path(wish).is_file():
        parser.error('Tk wish executable is required for the LCD window')
    out = make_output('live-lcd')
    session = before = window = scratch_card = None
    try:
        window = subprocess.Popen([str(wish), str(Path(__file__).with_name('lcd_window.tcl')),
                                   str(out/'graphics/gui-latest.ppm'), str(args.initial_frame or '')],
                                  stdout=subprocess.PIPE, text=True,
                                  env={**os.environ, 'PATH': str(Path(wish).parent)+os.pathsep+os.environ['PATH']})
        from boot_health import calibration_nor
        from camera_console import copy_capture_card
        import fat_list
        from session_z50 import Session
        import z50_input
        env = z50_input.shooting_env(full_battery=not args.no_full_battery,
                                     initial_key_ms=1900 if args.iip_stream else None,
                                     selector=args.selector, key_word8=args.key_word8, mode_dial=args.mode_dial)
        if args.lv_diagnostics:
            env.update(z50_input.lv_diagnostic_env())
            print('Experimental Live View with fixed ISP statistics replay', flush=True)
        if args.live_view:
            env.update(z50_input.live_view_env())
            env['Z50_EXMCU_KEY_FILE'] = str((out/'key-pairs.bin').resolve())
            if args.iip_row_input:
                env.update(Z50_IIP_FE_SYNC='1', Z50_IIP_ROW_INPUT='1')
                print('Experimental IIP row timing. MENU can stall capture. REC is unverified.', flush=True)
            elif args.iip_stream:
                env.update(Z50_IIP_FE_SYNC='1', Z50_IMP_STREAM='1',
                           Z50_IIP_CH1_LATENCY='1', Z50_IDMAC_ERROR_IRQ='1',
                           Z50_AUDIO_DMA='1', Z50_H264_STREAM='1', Z50_H264_FPS='15',
                           Z50_H264_PREVIEW='1', Z50_JPEG_MODEL='1')
                if args.paced_ftz:
                    env.update(Z50_H264_FLOW='1', Z50_PPC_PREROLL_NS='100000000')
                if args.encode_input:
                    env.update(Z50_LV_CPU_SHIFT='3', Z50_H264_SERIAL_BANKS='1', Z50_M3_IPCU='1',
                               Z50_H264_X264='1', Z50_IIP_VIDEO_DMA='1', Z50_AUDIO_FHD60_PACE='1')
                    if args.iip_grid:
                        env['Z50_IIP_GRID'] = '1'
                    print('Experimental IIP to x264. M3 transport only, no AF computation. '
                          'LCD bridge and JPEG previews are separate.', flush=True)
                print('Experimental WI stream with virtual RTC and silent audio. '
                      'Wait for Prep 3 before stopping, then Prep 0 before closing.', flush=True)
            print('Experimental Live View, fixed ISP statistics. Wait for Ready 3 and Lock 0.', flush=True)
        if args.usb_idle:
            env['Z50_USB_IDLE_MODEL'] = '1'
        if args.virtual_lens or args.ftz:
            import hashlib
            from boot_z50 import IMAGES
            with args.firmware.open('rb') as firmware:
                stock = hashlib.sha256(firmware.read()).hexdigest() == IMAGES['stock'][1]
            attach_ms = None
            if args.live_view and not stock:
                attach_ms = 10000 if args.iip_stream and args.ftz else 25000
            z50_input.attach_virtual_lens(env, stock=stock, attach_ms=attach_ms)
            if args.ftz:
                env['Z50_LENS_PROFILE'] = 'ftz'
            if args.lv_diagnostics:
                env['Z50_PPC_FRAME_EDGE'] = '1'
        if args.iip_stream:
            # Clean WI profile uses UTC, independently of the host time zone.
            z50_input.attach_rtc(env, datetime.now(timezone.utc).replace(tzinfo=None))
        if args.spi3_idle:
            env['Z50_SPI3_IDLE_MODEL'] = '1'
        env.update(calibration_nor()[0])
        before = copy_capture_card(args.sd_image, args.save_card) if args.save_card else None
        card = args.save_card or args.sd_image
        if scratch_preview and not args.save_card:
            import tempfile
            scratch_card = tempfile.TemporaryDirectory(prefix='z50-ui-card-')
            card = Path(scratch_card.name) / 'sd.img'
            shutil.copyfile(args.sd_image, card)
        session = Session('live-lcd', firmware=args.firmware, sd_image=card,
                          sd_writable=scratch_card is not None,
                          sensor_image=args.sensor_image, frame_image=args.frame_image,
                          frame_video=args.frame_video, h264_model=args.h264_model,
                          h264_all_intra=args.h264_all_intra, lcd_live_bridge=args.lcd_live_bridge,
                          disp_lut_model=args.disp_lut_model, copy_fill_model=args.copy_fill_model,
                          mipu_lut_model=args.mipu_lut_model, mipu_lut_file=args.mipu_lut_file,
                          device_env=env, output=out, icount_shift=args.icount_shift)
        pending = queue.Queue()
        def read_keys():
            for line in window.stdout:
                pending.put(line.strip())
        threading.Thread(target=read_keys, daemon=True).start()
        print(session.out, flush=True)
        ready_file = session.graphics/'input-ready'
        status_file = session.graphics/'status.txt'
        ready = False
        counts = DeviceCounts()
        ticks = 0
        while window.poll() is None:
            session.run_for(.2 if ready else 1)
            ticks += 1
            pwr = z50_input.power_state(session)[0]
            active = (session.graphics/'gui-latest.ppm').is_file() and pwr == 4
            if active != ready:
                if active:
                    ready_file.touch()
                else:
                    ready_file.unlink(missing_ok=True)
                ready = active
            if ticks % 5 == 0:
                try:
                    lcd_info = z50_input.lcd(session)
                    counts.update(session.out/'devices.log')
                    status_file.write_text(status_text(session.remote, pwr, lcd_info, counts),
                                           encoding='utf-8')
                except Exception:
                    pass
            if pending.empty():
                continue
            key = pending.get()
            if not ready:
                continue
            if key.startswith('tap '):
                _, x, y = key.split()
                initialized, (w, h) = z50_input.touch_ready(session)
                if initialized and 0 <= int(x) < 720 and 0 <= int(y) < 480:
                    print(json.dumps(z50_input.tap(session, int(x)*w//720, int(y)*h//480)), flush=True)
            elif key.startswith('dial '):
                try:
                    _, which, delta = key.split()
                    result = z50_input.turn(session, which, int(delta), live=True)
                except ValueError as exc:
                    print(json.dumps(dict(rejected=key, error=str(exc))), flush=True)
                    continue
                print(json.dumps(result), flush=True)
            elif args.live_view and key in z50_input.MCU_KEYS:
                print(json.dumps(z50_input.queue_mcu_key(env, key)), flush=True)
            elif key in z50_input.KEYS:
                print(json.dumps(z50_input.live_key(session, key)), flush=True)
    finally:
        if window and window.poll() is None:
            window.terminate()
            window.wait()
        try:
            if session is not None and before is not None:
                session.commit_card_snapshot(args.save_card)
        finally:
            try:
                if session is not None:
                    session.close()
            finally:
                if scratch_card is not None:
                    scratch_card.cleanup()
        if session is not None and before is not None:
            entries = [e for e in fat_list.entries(args.save_card) if e not in before]
            report = dict(card=str(args.save_card.resolve()), new_or_changed_entries=entries)
            (session.out/'card.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
