# SPDX-License-Identifier: GPL-2.0-or-later
"""Native shooting screen -> REC key, without fixtures: why the firmware forbids movie recording in QEMU.

Boots the selected EG with the camera MCU profile (as boot_health.py), waits until the firmware itself has drawn
its shooting screen (LCD OSD layer configured), then:
  1. saves the LCD frame and reads the movie-record prohibit mask the firmware reports as PTP property 0xD0A4
     (native builder 0x1034fb54, called once through the debugger: a read of firmware state, no guest write);
  2. pulses the REC key through the stock MCU key path (z50_input.live_key, family-2 handler 0x101acc7b);
  3. runs on, saves the LCD frame again, reads the mask again, and lists new files on a disposable SD copy.
The REC key result is evidence of what the firmware decided; a refused start is a correct outcome, never a stub.
Mask bits (libgphoto2 ptp2 Nikon MovRecProhibitCondition; bits 0-3 come from the card state 0x1038743c):
  0 no card, 1 card error, 2 card not formatted, 3 card full, 9 data not yet recorded, 10 already recording,
  11 card protected, 12 enlarged live view, 13 live view selector, 14 not in application mode (PTP), 16 other.
Usage (project root): python emulator/rec_ui_probe.py --firmware EG.BIN [--sd-image IMG] [--calibration-nor]
"""
import argparse
import json
import shutil
import time
from pathlib import Path

from PIL import Image

from session_z50 import Session, sd_copy, discard_sd_copy
import boot_health
import fat_list
import record_probe
import z50_input

ROOT = Path(__file__).resolve().parents[1]
PROHIBIT_MASK = 0x1034fb54
BITS = {0: 'no card', 1: 'card error', 2: 'card not formatted', 3: 'card full', 9: 'data not yet recorded',
        10: 'already recording', 11: 'card protected', 12: 'enlarged live view', 13: 'live view selector',
        14: 'not in application mode (PTP only)', 16: 'other (0x2013 mode)'}


def decode(mask):
    return [BITS.get(b, f'bit {b}') for b in range(32) if mask >> b & 1]


def frame(session, name):
    src = session.out / 'graphics' / 'gui-latest.ppm'
    if not src.is_file():
        return None
    dst = session.out / f'{name}.png'
    Image.open(src).save(dst)
    return str(dst)


def mask_now(session):
    value = record_probe.call_on(session, '02', PROHIBIT_MASK | 1, [], seconds=30)[0] & 0xffffffff
    return dict(value=hex(value), reasons=decode(value))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--sd-image', type=Path)
    p.add_argument('--calibration-nor', action='store_true')
    p.add_argument('--paired-tg', action='store_true', help='experimental paired TG IRQ 87 events (as boot_health)')
    p.add_argument('--full-battery', action='store_true', help='report 4-bar AC power (9000 mV) via battery_info_body')
    p.add_argument('--tft-normal', action='store_true', help='set TFTTILT GPIO 0x5f (0x04282018 bit 2) = 1 (normal monitor, exit self-portrait mode)')
    p.add_argument('--h264-model', action='store_true', help='enable EXPEED 6 H.264 encoder model (0x24070000, IRQ 110)')
    p.add_argument('--frame-video', help="optional moving video source (.mp4, dir, or 'synthetic')")
    p.add_argument('--lcd-live-bridge', action='store_true', help='bridge virtual video frames into LCD live layer')
    p.add_argument('--disp-lut-model', action='store_true', help='emulate JDSDISP3A LCH View-LUT')
    p.add_argument('--settle', type=float, default=15, help='seconds after the OSD layer before the first frame')
    p.add_argument('--wait', type=float, default=120, help='max seconds until the OSD layer is configured')
    p.add_argument('--after', type=float, default=15, help='seconds to run after the REC key')
    p.add_argument('--output', type=Path, default=ROOT / 'reports/rec-ui-probe.json')
    a = p.parse_args()
    env = z50_input.camera_status_env(full_battery=a.full_battery)
    env['Z50_EXMCU_LENS_ACK'] = '1'
    if a.tft_normal:
        env['Z50_TFT_TILT_NORMAL'] = '1'
    if a.lcd_live_bridge:
        env['Z50_LCD_SCANOUT_TEST'] = '1'
    report = dict(firmware=str(a.firmware), guest_writes='key frames through the stock MCU path only',
                  internal_function_calls=[hex(PROHIBIT_MASK) + ' (read of the prohibit mask)'],
                  full_battery=a.full_battery, tft_normal=a.tft_normal, h264_model=a.h264_model,
                  recording_verified=False)
    if a.calibration_nor:
        nor_env, report['nor_inputs'] = boot_health.calibration_nor()
        env.update(nor_env)
    if a.paired_tg:
        env.update(Z50_TG_PERIODIC_TEST='1', Z50_TG_PAIRED_TEST='1')
    card = sd_copy(a.sd_image, 'rec-ui') if a.sd_image else None
    before = fat_list.entries(card) if card else None
    session = Session('rec-ui', firmware=a.firmware, device_env=env, sd_image=card, sd_writable=bool(card),
                      frame_video=a.frame_video, h264_model=a.h264_model,
                      lcd_live_bridge=a.lcd_live_bridge, disp_lut_model=a.disp_lut_model)
    report.update(directory=str(session.out), provenance=session.provenance)
    try:
        session.run_to(0x10035708, seconds=240)
        start = time.monotonic()
        lcd = {}
        while time.monotonic() - start < a.wait:
            session.run_for(5)
            lcd = z50_input.lcd(session)
            if lcd.get('osd_on') not in (None, '0x0') and lcd.get('osd_size') not in (None, '0x0'):
                break
        session.run_for(a.settle)
        report['osd_configured'] = lcd.get('osd_size') not in (None, '0x0')
        report['before'] = dict(state=boot_health.snapshot(session), frame=frame(session, 'screen-before'),
                                prohibit=mask_now(session))
        report['rec_key'] = z50_input.live_key(session, 'rec')
        session.run_for(a.after)
        report['after'] = dict(state=boot_health.snapshot(session), frame=frame(session, 'screen-after-rec'),
                               prohibit=mask_now(session))
        report['outcome'] = 'completed'
    except Exception as e:                      # report, never hide
        report.update(outcome='emulation_error', error=str(e))
    finally:
        session.close()
    if card:
        report['card_files_created'] = [e for e in fat_list.entries(card) if e not in before]
        report['sd_copy'] = discard_sd_copy(card)
    a.output.write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
    for stage in ('before', 'after'):
        if stage in report:
            print(stage, report[stage]['prohibit'], report[stage]['frame'])
    print(json.dumps({k: report.get(k) for k in ('outcome', 'error', 'osd_configured', 'card_files_created')},
                     default=str))


if __name__ == '__main__':
    main()
