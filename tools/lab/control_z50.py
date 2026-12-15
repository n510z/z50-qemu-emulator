# SPDX-License-Identifier: GPL-2.0-or-later
"""Virtual menu keys through native Z50 APIs, with QEMU frames and audit trail.

This is service-level input, not a model of the physical button MCU. 'probe'
runs the separate bounded recording lab and never claims a video was recorded.
"""
from pathlib import Path
import argparse
import json
import struct
from session_z50 import Session
from boot_z50 import IMAGES, resolve_image
from recording_lab import RecordingLab, load_image
import z50_addresses as a

# Quality-page ROM event table: 0x247 -> cursor -1; 0x248 -> cursor +1;
# 0x270 -> selected row setter. Left/right are deliberately not guessed.
KEYS = {'up': 0x247, 'down': 0x248, 'ok': 0x270}
SERVICE_ACTIONS = {'mode_movie_1080p': (0x1041e100, [0x491, 1]), 'mode_movie_4k': (0x1041e100, [0x491, 2]), 'rec_start': (0x10255f4a, [1]), 'rec_stop': (0x10255f4a, [0])}


def status(session):
    r = session.remote
    return {'quality_property_151c': int.from_bytes(r.memory(0xc24df40c, 4), 'little'),
            'sdhci_present_state': hex(int.from_bytes(r.memory(0x2a100024, 4), 'little')),
            'recorder_config_hex': r.memory(0xc288fe10, 0x54).hex(),
            'recording_started': None, 'sensor_emulated': False}


def press(session, key):
    before = status(session)
    if key == 'menu':
        session.input(a.OPEN_MENU, [a.MENU_OBJECT, 1], seconds=10)
    elif key == 'quality':
        session.input(0x1041cada, [2, a.QUALITY_PAGE], seconds=10)
    elif key in KEYS:
        session.input(a.MENU_EVENT, [KEYS[key]], seconds=10)
    elif key == 'high':
        session.input(a.QUALITY_SET_HIGH, [], seconds=10)
    elif key == 'normal':
        session.input(a.QUALITY_SET_NORMAL, [], seconds=10)
    elif key in SERVICE_ACTIONS:
        fn, fn_args = SERVICE_ACTIONS[key]
        session.input(fn, fn_args, seconds=10)
    elif key != 'status':
        raise ValueError('Keys: menu quality up down ok high normal status probe quit')
    if key != 'status':
        session.run_for(0.3)
    item = {'virtual_key': key, **status(session)}
    item['input_transport'] = 'debugger_service_call'
    item['physical_mcu_key'] = False
    item['property_changed'] = before['quality_property_151c'] != item['quality_property_151c']
    item['input_effect_verified'] = None
    if key in ('normal','high'):
        item['input_effect_verified'] = item['quality_property_151c'] == int(key=='high')
    if (session.graphics/'gui-latest.ppm').exists():
        item['frame'] = str(session.frame(f'{len(session.audit):03d}-{key}'))
    session.audit.append(item)
    session.write_audit()
    print(json.dumps(item), flush=True)
    return item


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', choices=IMAGES, default='stock')
    p.add_argument('--firmware', type=Path)
    p.add_argument('--sd-image', type=Path)
    p.add_argument('--sensor-raw', type=Path)
    p.add_argument('--preview-pattern', action='store_true')
    p.add_argument('--prefix', default='virtual-controls')
    p.add_argument('--keys', default='menu,status')
    p.add_argument('--interactive', action='store_true')
    args = p.parse_args()
    session = Session(args.prefix, args.image, args.firmware, args.sd_image, args.preview_pattern, args.sensor_raw)
    failed = False
    try:
        session.run_to(a.INIT_CHECKPOINT, seconds=20)
        for key in args.keys.split(','):
            if key.strip():
                failed |= press(session, key.strip())['input_effect_verified'] is False
        if args.interactive:
            print('menu quality up down ok high normal status probe quit')
            while True:
                key = input('Z50> ').strip().lower()
                if key == 'quit':
                    break
                if key == 'probe':
                    path, _, _ = resolve_image(args.image, args.firmware)
                    lab = RecordingLab(load_image(path))
                    print(json.dumps([lab.run(requested=q) for q in (1, 0)], indent=2))
                else:
                    failed |= press(session, key)['input_effect_verified'] is False
    finally:
        session.close()
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
