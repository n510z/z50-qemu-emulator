"""Bounded S131 baseline acquisition for S132 research. No memory writes.

--record explicitly makes a short ordinary camera recording. ROM identity is
selected-range matching, NOT a full installed-image hash. No FEE5/arming is used.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from z50_debug import DebugClient, save_report
from z50_ptp import WpdCamera
import z50_record_capture as capture

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'output/open-gate-s131/EG1630W3.BIN'
SHA = '3899500741aac544bbf758b13d662df1431860b7d0313d7bd127fcc1ec88ddb7'
# Source/stride and output geometry only; no speculative peripheral sweeps.
LCD = [(f'lcd_{a:x}', a, n, 'words') for a, n in (
    (0x20144200, 0x70), (0x20144400, 0x10), (0x20145600, 0x20),
    (0x20146200, 0x20), (0x20146500, 0x10))]
SCALER = [('scaler_source', 0xc18b65f0, 0x60, 'ram'),
          ('scaler_coefficients', 0xc18b6630, 0x20, 'ram'),
          ('scaler_destination', 0xc18b69c8, 0x60, 'ram')]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--record', action='store_true')
    p.add_argument('--firmware', choices=('s131', 's132', 's133'), default='s131')
    a = p.parse_args()
    out = a.out.resolve()
    if not out.is_relative_to(ROOT) or out.exists():
        p.error('A new workspace output directory is required')
    source_path, expected_sha = SOURCE, SHA
    if a.firmware == 's132':
        source_path = ROOT/'output/open-gate-s132-r1-experimental/EG1630W4.BIN'
        expected_sha = '6d5700933af3d25ad46db6fd2f653c0d1e80847b56135bcf6ebd5afaea83f859'
    elif a.firmware == 's133':
        source_path = ROOT/'output/open-gate-s133-experimental/EG1630W5.BIN'
        expected_sha = '320148bfaf2adbb53cbef82730294baab6e8799d299f8430325e8405f6a9318d'
    source = source_path.read_bytes()
    if hashlib.sha256(source).hexdigest() != expected_sha:
        raise ValueError('Local selected image hash mismatch')
    out.mkdir(parents=True)
    identity = dict(scope='selected_rom_ranges', local_sha256=expected_sha, full_installed_hash=False,
                    memory_writes=False, blocks=[])
    with WpdCamera(require_vid='vid_04b0&pid_0444') as cam:
        c = DebugClient(cam)
        identity['debugger'] = c.probe()
        identity['properties_before'] = capture.props(c)
        for address in (0x100d97c0, 0x10115570, 0x10266c70, 0x1136d210, 0x1136d260, 0x1136d2b0,
                        0x1136e0d0, 0x1136e140, 0x11e15b30):
            data = c.words(address)
            expected = source[address-0x10020000:address-0x10020000+16]
            identity['blocks'].append(dict(address=hex(address), hex=data.hex(), match=data == expected))
        identity['match'] = all(x['match'] for x in identity['blocks'])
        identity['transactions'] = c.audit
    save_report(out/'identity.json', identity)
    if not identity['match']:
        raise ValueError('Installed ROM does not match selected image ranges')
    DebugClient.extra_ranges = ((0x20144200, 0x20144270), (0x20145600, 0x20145620),
                                (0x20144400, 0x20144410), (0x20146200, 0x20146220), (0x20146500, 0x20146510))
    capture.QUICK = list(capture.QUICK) + LCD + SCALER
    sys.argv = [sys.argv[0], '--label', 's132-s131-baseline', '--ram-via-words',
                '--out', str(out/'capture'), '--at', '1', '3']
    sys.argv += ['--app-mode'] if a.record else ['--no-record']
    try:
        return capture.main()
    finally:
        if a.record:
            cleanup = dict(outcome='in_progress', steps=[])
            try:
                with WpdCamera(require_vid='vid_04b0&pid_0444') as cam:
                    c = DebugClient(cam)
                    before = identity['properties_before']
                    if before.get('0xd1a2') == 0 and c.property(0xd1a2) == 1:
                        response = cam.send(0x9202)
                        cleanup['steps'].append(dict(operation='EndLiveView', response=hex(response[0])))
                        if response[0] != 0x2001:
                            raise RuntimeError('EndLiveView failed')
                    app_mode = before.get('0xd1f0')
                    if app_mode in (0, 1) and c.property(0xd1f0) != app_mode:
                        response = cam.write(0x1016, (0xd1f0,), bytes([app_mode]))
                        cleanup['steps'].append(dict(operation='restore_D1F0', value=app_mode, response=hex(response[0])))
                        if response[0] != 0x2001:
                            raise RuntimeError('Application mode restore failed')
                    cleanup['properties_after'] = capture.props(c)
                    cleanup['outcome'] = 'done'
            except Exception as exc:
                cleanup.update(outcome='error', error=repr(exc))
            save_report(out/'cleanup.json', cleanup)
            if cleanup['outcome'] != 'done':
                raise RuntimeError('Capture cleanup failed; see cleanup.json')


if __name__ == '__main__':
    raise SystemExit(main())
