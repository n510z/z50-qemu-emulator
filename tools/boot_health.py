# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe autonomous C2.60 boot with the camera MCU profile, without guest writes.

Exit 0 means the observed power/readiness/display milestones passed. It does
not establish working menu input, live sensor frames or movie recording.
"""
import argparse
import hashlib
import json
import struct
import time
from pathlib import Path

from session_z50 import Session
import z50_input

ROOT = Path(__file__).resolve().parents[1]


def calibration_status(raw):
    """Predict C2.60 0x1012060c's version check, not whole-block validity."""
    if len(raw) != 2:
        raise ValueError('Calibration version requires exactly two bytes')
    version = (raw[0] << 4) | (raw[1] >> 4)
    error = 0x400 if version < 9 else 0 if version == 0x23 else 0x200
    return dict(raw=raw.hex(), version=version, predicted_native_error=error,
                version_accepted=error == 0, full_calibration_verified=False)


def nor_inputs(manifest_path, item=None):
    """Resolve portable partition files; never trust stale env paths in a manifest."""
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    spec, evidence, ranges = [], [], []
    for entry in manifest['partitions']:
        if item is not None and entry.get('item') != item:
            continue
        path = (manifest_path.parent / entry['file']).resolve()
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry['sha256'] or len(data) != int(entry['size'], 0):
            raise ValueError(f'NOR partition size/hash mismatch: {path}')
        base = int(entry['base'], 0)
        end = base + len(data)
        if not data or base < 0x12220000 or end > 0x14000000:
            raise ValueError(f'NOR partition outside supported data area: {path}')
        if any(base < hi and lo < end for lo, hi in ranges):
            raise ValueError(f'Overlapping NOR partition: {path}')
        if ';' in str(path):
            raise ValueError('NOR paths cannot contain the specification delimiter ;')
        ranges.append((base,end))
        spec.append(f'{base:x}:{path}')
        evidence.append(dict(path=str(path),base=hex(base),bytes=len(data),sha256=digest))
    if not spec:
        raise ValueError('NOR manifest contains no partitions')
    return {'Z50_NOR_FLASH':'1','Z50_NOR_IMAGE':';'.join(spec)}, dict(
        manifest=str(manifest_path),scope=manifest.get('scope'),partitions=evidence)


def calibration_nor():
    return nor_inputs(ROOT / 'emulator/hardware-inputs/nor-s159/nor-partitions.json', item='0x3b')


def snapshot(session):
    r = session.remote
    def word(address):
        return struct.unpack('<I', r.memory(address, 4))[0]
    # The allocator may place item 0x3b elsewhere than the camera's c9700000.
    # Follow the same pointer as the stock checker, without touching MMIO.
    calibration_base = word(0xc18faf48)
    if 0xc0000000 <= calibration_base <= 0xcff1ffea:
        calibration = calibration_status(r.memory(calibration_base + 0xe0014, 2))
    else:
        calibration = dict(version_accepted=False, predicted_native_error=None,
                           full_calibration_verified=False, reason='buffer_not_initialized')
    calibration['buffer_address'] = hex(calibration_base)
    return dict(power=z50_input.power_state(session)[0],
                battery_result=r.memory(0xc18bd0e0, 1)[0],
                settings_restored=word(0xc24e0170),
                pending_mask=word(0xc18bea9c),
                initialization_ready=word(0xc24dfbd8),
                calibration=calibration,
                setup_state=r.memory(0xc181d765, 1)[0],
                display_state_raw=r.memory(0xc1d698fc, 20).hex(),
                lcd=z50_input.lcd(session))


def milestones(state):
    # Missing observations must never become successful zero defaults.
    lcd = state.get('lcd', {})
    return dict(settings_restored=state.get('settings_restored') == 1,
                battery_ready=state.get('battery_result') == 1,
                startup_window_completed=state.get('setup_state') == 2,
                subsystems_ready=state.get('pending_mask') == 0,
                initialization_ready=state.get('initialization_ready') == 1,
                calibration_version_accepted=state.get('calibration', {}).get('version_accepted') is True,
                power_on=state.get('power') == 4,
                osd_configured=lcd.get('osd_on') not in (None, '0x0') and
                               lcd.get('osd_size') not in (None, '0x0'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True, help='Decoded Z50 C2.60 EG image')
    sensor = parser.add_mutually_exclusive_group()
    sensor.add_argument('--sensor-image', type=Path, help='Repeat a photo through the experimental RAW ingress')
    sensor.add_argument('--frame-image', type=Path, help='Feed a photo into the full-size sensor and resizer DMA model')
    parser.add_argument('--sd-image', type=Path, help='Attach a card with disposable QEMU snapshot writes')
    parser.add_argument('--seconds', type=float, default=60,
                        help='WALL seconds to observe after the init checkpoint (old mode; host load matters)')
    parser.add_argument('--virtual-seconds', type=float,
                        help='S163: observe this many guest VIRTUAL seconds instead (independent of host load)')
    parser.add_argument('--sample-virtual', type=float, default=5,
                        help='Virtual seconds between samples in --virtual-seconds mode (also the pause period)')
    parser.add_argument('--wall-limit', type=float, default=7200,
                        help='Abort a virtual-time run after this many wall seconds in total')
    parser.add_argument('--orientation-model', action=argparse.BooleanOptionalAction, default=True,
                        help='Enable the experimental MMA8452Q-compatible static +X gravity source')
    parser.add_argument('--lens-ack', action='store_true',
                        help='Enable the MCU channel 0x0d lens acknowledgment (camera reply shape, no lens data)')
    parser.add_argument('--paired-tg', action='store_true',
                        help='Experimental paired TG IRQ 87 events without a frame image (docs/POWER-INPUT-SENSOR-RU.md: '
                             'clears the sensor-setup notification index 8; pixel timing not established)')
    nor = parser.add_mutually_exclusive_group()
    nor.add_argument('--calibration-nor', action='store_true',
                     help='Load only the camera-derived calibration partition (item 0x3b)')
    nor.add_argument('--nor-partitions', type=Path,
                        help='Partition manifest from tools/build_nor_partitions.py; validates input hashes')
    parser.add_argument('--output', type=Path, default=ROOT / 'reports/boot-health.json')
    args = parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('--seconds must be in (0, 600]')
    virtual = args.virtual_seconds is not None
    if virtual and not (0 < args.virtual_seconds <= 3600 and 0.1 <= args.sample_virtual <= 60):
        parser.error('--virtual-seconds must be in (0, 3600], --sample-virtual in [0.1, 60]')
    report = dict(passed=False, guest_writes=False, internal_function_calls=False,
                  live_view_verified=False, recording_verified=False, menu_input_verified=False,
                  scope='Autonomous boot milestones only; MCU frames include reconstructed camera data',
                  samples=[])
    session = None
    try:
        device_env = z50_input.camera_status_env()
        if args.orientation_model:
            device_env['Z50_ORIENTATION_MODEL'] = '1'
        else:
            device_env.pop('Z50_ORIENTATION_MODEL', None)
        if args.lens_ack:
            device_env['Z50_EXMCU_LENS_ACK'] = '1'
        if args.nor_partitions or args.calibration_nor:
            nor_env, report['nor_inputs'] = (calibration_nor() if args.calibration_nor
                                             else nor_inputs(args.nor_partitions))
            device_env.update(nor_env)
        if virtual:
            device_env['Z50_VPAUSE_MS'] = str(int(round(args.sample_virtual * 1000)))
        if args.frame_image or args.paired_tg:
            device_env.update(Z50_TG_PERIODIC_TEST='1', Z50_TG_PAIRED_TEST='1')
        session = Session('boot-health', firmware=args.firmware, device_env=device_env,
                          sensor_image=args.sensor_image, frame_image=args.frame_image, sd_image=args.sd_image)
        report.update(provenance=session.provenance, directory=str(session.out),
                      time_mode='virtual' if virtual else 'wall')
        wall0 = time.monotonic()
        session.run_to(0x10035708, seconds=240)
        start = time.monotonic()
        if virtual:
            report['checkpoint_virtual_ms'] = session.vclock_ms
            vstart = session.vclock_ms
        def more():
            if virtual:
                if time.monotonic() - wall0 > args.wall_limit:
                    raise RuntimeError(f'wall limit {args.wall_limit} s reached at virtual {session.vclock_ms} ms')
                return session.vclock_ms - vstart < args.virtual_seconds * 1000 - 1
            return time.monotonic() - start < args.seconds
        while more():
            if virtual:
                session.run_virtual(args.sample_virtual)
            else:
                session.run_for(min(5, args.seconds - (time.monotonic() - start)))
            state = snapshot(session)
            state['elapsed_seconds'] = round(time.monotonic() - start, 3)
            if virtual:
                state['virtual_ms'] = session.vclock_ms
                state['virtual_since_checkpoint_s'] = round((session.vclock_ms - vstart) / 1000, 3)
            report['samples'].append(state)
            report['milestones'] = milestones(state)
            print(json.dumps(state), flush=True)
        report['passed'] = all(report['milestones'].values())
        report['outcome'] = 'boot_milestones_passed' if report['passed'] else 'boot_incomplete'
        report['unmet'] = [name for name, ok in report['milestones'].items() if not ok]
    except Exception as exc:
        report.update(outcome='emulation_error', error=f'{type(exc).__name__}: {exc}', passed=False)
    finally:
        if session is not None:
            try:
                session.close()
                for event in session.audit:
                    if 'sensor_evidence' in event:
                        report['sensor_evidence'] = event['sensor_evidence']
                frame = session.out / 'last-observed.png'
                if frame.is_file():
                    report['display_frame'] = str(frame)
            except Exception as exc:
                report.update(outcome='emulation_error', close_error=str(exc), passed=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: report.get(k) for k in ('passed', 'outcome', 'unmet', 'error')}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
