# SPDX-License-Identifier: GPL-2.0-or-later
"""S110 ЭМ-3: virtual camera console over a live QEMU boot.

A scripted REPL driving the REAL firmware through debugger-native calls:

  dial_main N / dial_sub N   signed detents through the original 48-byte
                             control report (submit 0x101acb5a; detent
                             offsets +0x10/+0x14 per the upstream z6
                             controller write-up and our disassembly of the
                             same submit function -- [ГИПОТЕЗА] until a
                             setting change is observed)
  read ID                    setting value via the native getter 0x10172412
  fee1                       FEE1 identity through the real S70R operation
                             wrapper (wire params captured at SEND_RESP)
  frame NAME                 save the current LCD/GUI render as PNG
  flags                      control-manager event flags word

S154 (paths proven on a camera over USB, see z50_input.py):
  key NAME [NAME..]          press and release (up down left right ok menu half ...)
  press NAME [NAME..]        hold; release   back to the camera's idle key frame
  turn main|sub N            dial detents (word 4 = main/rear, word 5 = sub/front) [K]
  tap X Y                    touch on the 720x480 panel through the service publisher/log
  state                      key codec output, key store, touch log count
  lcd                        LCD controller registers of the camera layout

Everything is the original firmware: no settings or RAM variables are
written directly. dial events use a zeroed report (all keys released).
"""
import argparse
import json
import shutil
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'tools'))

from session_z50 import Session          # noqa: E402
import record_probe                       # noqa: E402
import z50_input                          # noqa: E402
import fat_list                           # noqa: E402

SETTING_GET = 0x10172412
CTRL_SUBMIT = 0x101acb5a                  # dial/control report submit (Z50)
REPORT_BUF = 0xd0395300                   # 48-byte control report scratch
MGR_FLAGS_PTR = 0x101acc00                # literal loaded by the key publisher at 0x101acb68

RECORD_KEY_POINTS = {pc: record_probe.POINTS[pc] for pc in (
    0x1026e104, 0x1026cf3e, 0x1026cb6e, 0x1026cc36, 0x1026cc4a,
    0x10276caa, 0x1028948a, 0x10277276)}
RECORD_KEY_POINTS.update(record_probe.RECORDER_POINTS)
RECORD_KEY_POINTS.update({
    0x101acc96: 'key publisher: signal worker',
    0x101aca5a: 'key worker: receive events',
    0x101ac8ac: 'key worker: compare current and previous word 1',
    0x101acb08: 'key worker: call subscriber in r1',
    0x10090eb6: 'keys: route input to current application',
    0x10090f0a: 'keys: deliver input to application',
    0x10090f12: 'keys: queue first pending input',
    0x1013bfcc: 'capture: handle movie operation',
    0x101454c2: 'capture: check movie preparation state',
    0x101454cc: 'capture: source eligibility returned',
    0x101454d6: 'capture: check source flag',
    0x10145500: 'capture: retain allocated image information',
    0x1013bc28: 'capture: build movie descriptor',
    0x10256a0a: 'recorder: receive mode and movie descriptor',
    0x10255b9c: 'recorder: check retained movie descriptor in r1',
})


class Console:
    def __init__(self, session):
        self.s = session
        self.log = []

    def cmd(self, line):
        parts = line.split()
        if not parts:
            return None
        op = parts[0].lower()
        if op in ('dial_main', 'dial_sub'):
            detents = int(parts[1], 0)
            return self.dial(parts[0], detents)
        if op == 'read':
            return self.read_setting(int(parts[1], 0))
        if op == 'flags':
            return self.flags()
        if op == 'key':
            pressed = z50_input.press(self.s, parts[1:])
            return dict(pressed=pressed, released=z50_input.release(self.s))
        if op == 'press':
            return z50_input.press(self.s, parts[1:])
        if op == 'live_key':
            return z50_input.live_key(self.s, parts[1])
        if op == 'release':
            return z50_input.release(self.s)
        if op == 'turn':
            return z50_input.turn(self.s, parts[1], int(parts[2], 0))
        if op == 'tap':
            return z50_input.tap(self.s, int(parts[1], 0), int(parts[2], 0))
        if op == 'state':
            return z50_input.state(self.s)
        if op == 'lcd':
            return z50_input.lcd(self.s)
        if op == 'trace_rec_key':
            hits = []
            def capture(remote, regs):
                hit = record_probe.capture(remote, regs)
                hit['stage'] = RECORD_KEY_POINTS[int(regs['r15'], 16)]
                hits.append(hit)
                return hit
            keys = {'press': ['rec'], 'release': []}[parts[1]]
            words = z50_input.key_words(keys)
            _, copied = z50_input.submit_state(self.s, words, observe=tuple(RECORD_KEY_POINTS), capture=capture)
            return dict(copied=copied == words, hits=hits)
        if op == 'observe_rec':
            seconds = float(parts[1])
            if not 0 < seconds <= 300:
                raise ValueError('observe_rec takes a duration of up to 300 seconds')
            hits = record_probe.observe(self.s, seconds, RECORD_KEY_POINTS)
            return dict(hits=hits, control_stage_address=hex(record_probe.CONTROL_STAGE),
                        control_stage=self.s.remote.memory(record_probe.CONTROL_STAGE, 1)[0])
        if op == 'power':
            state, previous, obj = z50_input.power_state(self.s)
            return dict(state=state, previous=previous, state_object=hex(obj))
        if op == 'capture_status':
            r = self.s.remote
            return dict(power=z50_input.power_state(self.s)[0], keys=self.flags(),
                        movie_selector=int.from_bytes(r.memory(0xc24df5f4, 4), 'little'),
                        card_slot=r.memory(0xc18e70ec, 1)[0],
                        recorder_snapshot_valid=r.memory(record_probe.SNAPSHOT + 0x50, 1)[0],
                        capture_frame_code=r.memory(0xc18c05fb, 1)[0],
                        movie_prepare_state=r.memory(0xc18c0609, 1)[0],
                        movie_source_kind=r.memory(0xc18c060a, 1)[0],
                        movie_source=hex(int.from_bytes(r.memory(0xc18c06c8, 4), 'little')),
                        retained_movie_descriptor=hex(int.from_bytes(r.memory(0xc288ff60, 4), 'little')),
                        control_stage=r.memory(record_probe.CONTROL_STAGE, 1)[0])
        if op == 'probe_movie':
            # Diagnostic entry above MRAP_M. C2.60 builds the descriptor from its
            # capture context and submits it via 0x10387444(mode, descriptor).
            fn = {'prepare': 0x1013bfcd, 'start': 0x1013bc29, 'stop': 0x10256a21}[parts[1]]
            if z50_input.power_state(self.s)[0] != 4:
                raise ValueError('The movie probe requires camera power state 4')
            if parts[1] == 'start':
                status = self.cmd('capture_status')
                # 1013bc7c..86 passes this pointer to 101baa9c on the type-0 path.
                if status['movie_source_kind'] == 0 and status['movie_source'] == '0x0':
                    return dict(error='Capture service has no type-0 source buffer',
                                status=status)
            points = dict(RECORD_KEY_POINTS)
            points.pop(fn & ~1, None)
            points.update({0x1013bc38: 'capture: state update returned',
                           0x1013bc40: 'capture: pipeline allocation returned',
                           0x1013bc86: 'capture: source setup returned',
                           0x1013be32: 'capture: configure movie pipeline',
                           0x1013be4e: 'capture: movie descriptor ready'})
            hits = []
            def capture(remote, regs):
                item = record_probe.capture(remote, regs)
                item['stage'] = points[int(regs['r15'], 16)]
                hits.append(item)
                return item
            result = dict(diagnostic_guest_call=hex(fn), hits=hits)
            try:
                args, options = [], {}
                if parts[1] == 'prepare':
                    # Native dispatch 1013bfcc selects operation by byte 9.
                    # Operation 1, source type 0, arms the per-frame producer.
                    args = [('scratch', 0)]
                    options['payload'] = bytes(9) + bytes([1]) + bytes(6)
                    result['capture_operation'] = 1
                r0, _ = record_probe.call_on(self.s, '02', fn, args, **options, seconds=45,
                                              observe=tuple(points), capture=capture)
                result['r0'] = hex(r0)
            except RuntimeError as exc:
                result['error'] = str(exc)[:200]
            return result
        if op == 'wait_power':
            expected, timeout = int(parts[1]), float(parts[2])
            if not 0 < timeout <= 1200:
                raise ValueError('wait_power takes a state and a deadline of up to 1200 seconds')
            deadline = time.monotonic() + timeout
            changes = []
            while True:
                state = z50_input.power_state(self.s)[0]
                if not changes or changes[-1] != state:
                    changes.append(state)
                if state == expected:
                    return dict(states=changes, reached=state)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return dict(states=changes, error=f'State {expected} was not reached')
                self.s.run_for(min(2, remaining))
        if op == 'wait':
            self.s.run_for(float(parts[1]))
            return dict(waited=float(parts[1]))
        if op == 'wait_lcd':
            timeout = float(parts[1])
            if not 0 < timeout <= 1200:
                raise ValueError('wait_lcd takes a deadline of up to 1200 seconds')
            deadline = time.monotonic() + timeout
            from PIL import Image
            source = self.s.graphics / 'gui-latest.ppm'
            transitions = []
            while time.monotonic() < deadline:
                power = z50_input.power_state(self.s)[0]
                if not transitions or transitions[-1] != power:
                    transitions.append(power)
                if source.exists() and power == 4:
                    with Image.open(source) as screen:
                        if screen.getbbox():
                            return dict(size=screen.size, power=4, states=transitions)
                self.s.run_for(min(1, max(0, deadline-time.monotonic())))
            return dict(error='No visible LCD frame in power state 4', states=transitions,
                        status=self.cmd('capture_status'))
        if op == 'frame':
            target = self.s.frame(parts[1])
            return dict(frame=str(target))
        return dict(error='unknown command', line=line)

    def dial(self, which, detents):
        """Zeroed 48-byte report + one signed detent, submitted through the
        original firmware path. [ГИПОТЕЗА] offsets +0x10 main / +0x14 sub."""
        report = bytearray(48)
        off = 0x10 if which == 'dial_main' else 0x14
        struct.pack_into('<i', report, off, detents)
        record_probe.write(self.s, REPORT_BUF, bytes(report))
        r0 = record_probe.call_on(self.s, '02', CTRL_SUBMIT, [REPORT_BUF])[0]
        flags = self.flags()
        out = dict(command=which, detents=detents, submit_ret=r0,
                   hypothesis='detent offsets +0x10/+0x14 (z6 lineage, same submit fn)')
        out.update(flags or {})
        return out

    def read_setting(self, setting_id):
        value = record_probe.call_on(self.s, '02', SETTING_GET,
                                     [setting_id, 0, 0, 0])[0]
        return dict(setting=hex(setting_id), value=value)

    def flags(self):
        try:
            mgr = struct.unpack('<I', self.s.remote.memory(MGR_FLAGS_PTR, 4))[0]
            subscriber = struct.unpack('<I', self.s.remote.memory(mgr, 4))[0]
            pending, inhibited = struct.unpack('<II', self.s.remote.memory(mgr + 0x10, 8))
            return dict(mgr=hex(mgr), event_flags=hex(pending), dispatch_inhibit=inhibited,
                        subscriber=hex(subscriber))
        except Exception as e:
            return dict(flags_error=str(e)[:80])


def copy_capture_card(card, target):
    before = fat_list.entries(card)
    target.parent.mkdir(parents=True, exist_ok=True)
    with card.open('rb') as source, target.open('xb') as output:
        try:
            shutil.copyfileobj(source, output, length=1024 * 1024)
        except OSError:
            output.close()
            target.unlink(missing_ok=True)
            raise
    return before


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path,
                   default=ROOT/'output/install-safe/EG1630SD.BIN')
    p.add_argument('--script', action='append', default=[],
                   help='command to run (repeatable); interactive REPL if empty')
    sensor = p.add_mutually_exclusive_group()
    sensor.add_argument('--sensor-image', type=Path, help='Source photo for the experimental RAW ingress')
    sensor.add_argument('--frame-image', type=Path, help='Source photo for the full-size RAW DMA transport')
    p.add_argument('--camera-status', action='store_true',
                   help='Use the boot-health camera MCU profile including bounded lens acknowledgments')
    p.add_argument('--calibration-nor', action='store_true',
                   help='Load the camera-derived calibration partition')
    p.add_argument('--sd-image', type=Path, default=ROOT/'emulator/.local/sd-lab.img')
    p.add_argument('--save-card', type=Path,
                   help='Keep guest SD writes in a new copy at this path')
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    report = dict(firmware=str(a.firmware), commands=[], passed=False)
    device_env = z50_input.shooting_env() if a.camera_status else {}
    if a.frame_image:
        device_env.update(Z50_TG_PERIODIC_TEST='1', Z50_TG_PAIRED_TEST='1')
    if a.calibration_nor:
        from boot_health import calibration_nor
        nor_env, report['nor_inputs'] = calibration_nor()
        device_env.update(nor_env)
    card = a.sd_image
    if a.save_card:
        before = copy_capture_card(card, a.save_card)
        card = a.save_card
        report['saved_card'] = str(card.resolve())
    s = Session(a.output.stem, firmware=a.firmware, sensor_image=a.sensor_image, frame_image=a.frame_image,
                device_env=device_env,
                sd_image=card)
    report['directory'] = str(s.out)
    try:
        s.run_to(0x10035708 if a.camera_status else 0x100531bc, seconds=240)
        s.run_for(1)
        report['provenance'] = s.provenance
        con = Console(s)
        for line in a.script:
            try:
                result = con.cmd(line)
                result = dict(result or {}, command=line)
            except Exception as e:
                result = dict(command=line, error=str(e)[:200])
            report['commands'].append(result)
            if s.audit and s.audit[-1].get('context_restored') is False:
                # A timed-out injected guest call can still own the task context.
                # Later inputs cannot be attributed to an independent user action.
                break
            if line.split()[:1] in (['wait_power'], ['wait_lcd']) and result.get('error'):
                break
        while not a.script:
            try:
                line = input('camera> ')
            except EOFError:
                break
            if line in ('quit', 'exit'):
                break
            result = con.cmd(line) or {}
            print(json.dumps(result, ensure_ascii=False))
            report['commands'].append(dict(result, command=line))
        report['outcome'] = 'completed'
    except Exception as e:
        report['outcome'], report['error'] = 'emulation_error', str(e)[:400]
    finally:
        try:
            if a.save_card:
                s.commit_card_snapshot(card)
        except (OSError, ValueError, EOFError, RuntimeError) as exc:
            report.update(outcome='card_commit_error', error=str(exc))
        finally:
            s.close()
    for event in s.audit:
        if 'sensor_evidence' in event:
            report['sensor_evidence'] = event['sensor_evidence']
    if a.save_card:
        try:
            report['new_or_changed_entries'] = [e for e in fat_list.entries(card) if e not in before]
        except (OSError, ValueError, struct.error) as exc:
            report.update(outcome='card_inspection_error', error=str(exc))
    report['passed'] = (report.get('outcome') == 'completed'
                        and report['commands']
                        and not any('error' in c and c.get('error') for c in report['commands']))
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1) + '\n', encoding='utf8')
    print(json.dumps({k: report.get(k) for k in ('passed', 'outcome', 'error')}))
    return 0 if report['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
