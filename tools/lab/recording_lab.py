# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute Z50 recording helpers together; never equate a passed gate with a movie.

The card is a capacity fixture, the sensor is a declared boundary, and input is
a scripted menu/property fixture. Only explicitly listed RTOS calls are replaced.
Unmapped memory, instruction budgets and unsupported images fail closed.
"""
from pathlib import Path
import argparse
import binascii
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_z50 as b
from z50_native import Context, RAM, STACK, STOP
from verify_video_v2 import duration
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_INVALID, UcError
from unicorn.arm_const import *

PROPERTY = 0xc24df40c
MENU_QUALITY = 0xc24e9708   # storage of menu property 0xb04 (input of 0x1014cdb6)
TEXT_SLOTS = 0xc201d9c8
RECORDER = 0xc288fe10
START_STATE = 0xc1f76ec0
START_ENTRY = 0x1026cb6e
ACCEPT_BOUNDARY = 0x1026cc4a
REJECT_BOUNDARY = 0x1026cc36
# Values in the menu/configuration namespace differ from native row IDs.
MODES = {'4k30': (2, 4), '4k25': (2, 5), '4k24': (2, 6),
         '1080p60': (1, 2), '1080p50': (1, 3), '1080p30': (1, 4),
         '1080p25': (1, 5), '1080p24': (1, 6),
         '1080p120': (1, 0), '1080p100': (1, 1)}
REJECTIONS = {0x1026cbaa: 'state_64_and_69',
              0x1026cbe6: 'recordable_time_outside_start_range',
              0x1026cc02: 'special_fps_requires_resolution_1',
              0x1026cc0a: 'special_fps_state_69',
              0x1026cc44: 'state_6a_for_this_fps'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_image(path):
    """Require Z50 scatter layout, selector and valid EG CRC, not a file name."""
    data = Path(path).read_bytes()
    if not 31404090 <= len(data) <= 32 * 1024 * 1024:
        raise ValueError('Expected decoded Z50 C2.60 EG, not an update container')
    if binascii.crc_hqx(data, 0):
        raise ValueError('EG CRC mismatch')
    stock = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
    if sha(stock) != b.EG_SHA:
        raise ValueError('Stock reference fingerprint mismatch')
    for start, size in ((0, 64), (0x14000, 0x30), (b.INDEX-b.BASE, 0xe8)):
        if data[start:start+size] != stock[start:start+size]:
            raise ValueError(f'Unsupported Z50 layout at offset {start:#x}')
    return data


class RecordingLab:
    def __init__(self, image):
        self.image = image
        self.c = Context(image)
        self.calls = []
        self.faults = []
        self.c.map(PROPERTY, 4)
        self.c.map(MENU_QUALITY, 4)
        # UI text-slot table (SET_TEXT 0x10413658); zero = buffers not allocated,
        # so S13's early-label routine must skip without touching the UI.
        self.c.map(TEXT_SLOTS, 0x400)
        self.c.map(RECORDER, 0x54)
        self.c.map(START_STATE, 0x400)
        self.c.map(0xc237d000, 0x2000)
        self.c.map(0xd038c000, 0x1000)      # S84+ parameter block: zero = unarmed; S101 reads it on the mode record copy
        self.c.map(0xd0395000, 0x1000)      # S135 mode words 0xd0395ec0/ec4 (pool 0x1f RAM): zero = Open Gate
        self.hooks = []
        for addr in (0x10172f44, 0x10172f3e):
            self.hooks.append(self.c.u.hook_add(UC_HOOK_CODE, self._mutex, begin=addr, end=addr))
        self.hooks.append(self.c.u.hook_add(UC_HOOK_MEM_INVALID, self._fault))

    def _mutex(self, u, address, size, data):
        self.calls.append({'address': hex(address), 'kind': 'RTOS mutex fixture'})
        u.reg_write(UC_ARM_REG_R0, 1)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _fault(self, u, access, address, size, value, data):
        self.faults.append({'pc': hex(u.reg_read(UC_ARM_REG_PC)),
                            'address': hex(address), 'access': access, 'size': size})
        return False

    def quality(self, mode, requested):
        c = self.c
        events = []
        def sink(u, address, size, data):
            events.append({'property': c.read_word(u.reg_read(UC_ARM_REG_R1)),
                           'value': c.read_word(u.reg_read(UC_ARM_REG_R2))})
            u.reg_write(UC_ARM_REG_R0, 1)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        h = c.u.hook_add(UC_HOOK_CODE, sink, begin=0x10149ef0, end=0x10149ef0)
        try:
            # The menu stores the chosen value in 0xb04; 0x1014cdb6 derives 0x151c from it.
            c.word(MENU_QUALITY, requested)
            c.write(RAM, bytes(0x400))
            # +8 is the current 0x151c (domain {0,1}); flag +0 = 0 forces the write.
            current = 0 if requested else 1
            c.write(RAM+0x100, struct.pack('<10I', 0, requested, current, *MODES[mode], 0, 0, 0, 0, 0))
            c.call(0x1014cdb6, (RAM, RAM+0x100, RAM+0x200))
        finally:
            c.u.hook_del(h)
        if len(events) != 1 or events[0]['property'] != 0x151c:
            raise ValueError('Unexpected native property event')
        # Explicit event-delivery fixture, not execution of the RTOS/UI queue.
        c.word(PROPERTY, events[0]['value'])
        return events[0]['value']

    def config(self, mode, quality):
        c = self.c
        source = bytearray(0x54)
        source[0], source[1] = MODES[mode]
        source[2], source[5], source[0x50] = source[1], quality, 1
        c.write(RECORDER, source)
        c.write(RAM, b'\xa5'*16 + bytes(24) + b'\x5a'*16)
        c.call(0x10255532, (0, RAM+16))
        raw = bytes(c.u.mem_read(RAM, 56))
        if raw[:16] != b'\xa5'*16 or raw[-16:] != b'\x5a'*16:
            raise ValueError('Recorder config buffer overwritten')
        return raw[16:40]

    def start_gate(self, milliseconds, native_mode, state=None):
        c, u = self.c, self.c.u
        c.write(START_STATE, bytes(0x300))
        c.word(START_STATE+0x5c, milliseconds)
        c.write(START_STATE+0x66, bytes(native_mode))
        for offset, value in (state or {}).items():
            c.write(START_STATE+offset, bytes([value]))
        trace, reasons = [], []
        def observe(u, address, size, data):
            trace.append(hex(address))
            if address in REJECTIONS:
                reasons.append({'pc': hex(address), 'reason': REJECTIONS[address]})
            if address in (ACCEPT_BOUNDARY, REJECT_BOUNDARY):
                u.emu_stop()
        def lock(u, address, size, data):
            self.calls.append({'address': hex(address), 'kind': 'record-start lock fixture'})
            u.reg_write(UC_ARM_REG_R0, 1)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        hooks = [u.hook_add(UC_HOOK_CODE, observe, begin=START_ENTRY, end=0x1026cc7e),
                 u.hook_add(UC_HOOK_CODE, lock, begin=0x10463ace, end=0x10463ace)]
        try:
            u.reg_write(UC_ARM_REG_SP, STACK+0xf0000)
            u.reg_write(UC_ARM_REG_LR, STOP|1)
            u.emu_start(START_ENTRY|1, STOP, count=10000, timeout=2000000)
            pc = u.reg_read(UC_ARM_REG_PC)
            if pc not in (ACCEPT_BOUNDARY, REJECT_BOUNDARY):
                raise ValueError(f'Start path did not reach an audited boundary: {pc:#x}')
        finally:
            for h in hooks:
                u.hook_del(h)
        return {'status': 'rejected' if pc == REJECT_BOUNDARY else 'gate_passed',
                'pc': hex(pc), 'reasons': reasons, 'trace': trace,
                'recording_started': None, 'downstream_executed': False}

    def run(self, mode='4k30', requested=1, free_bytes=128*10**9, card_present=True):
        c = self.c
        self.calls.clear()
        self.faults.clear()
        result = {'mode': mode, 'requested_quality': requested,
                  'card': {'kind': 'capacity fixture', 'free_bytes': free_bytes, 'present': card_present},
                  'sensor': {'kind': 'unmodeled boundary', 'frames_delivered': 0},
                  'recording_started': None, 'movie_written': False}
        try:
            effective = self.quality(mode, requested)
            config = self.config(mode, effective)
            native = (config[4], config[5], config[12])
            c.write(RAM+0x2000, bytes(native))
            c.call(b.COPY, (RAM+0x2000, RAM+0x2100))
            row = bytes(c.u.mem_read(RAM+0x2100, 28))
            remaining = duration(c, *native, free=free_bytes, media_valid=int(card_present))
            # Execute the file-count reader with the actual recorder config.
            c.write(RAM+0x2000, config)
            c.write(RAM+0x2200, bytes(0x100))
            c.call(0x1026ee52, (0, RAM+0x2000, RAM+0x2200, RAM+0x2300))
            files = c.read_word(RAM+0x2300)
            # Execute the next native conversion of the row into encoder parameters.
            c.write(RAM+0x2400, bytes(0x100))
            c.write(RAM+0x2466, bytes(native))
            c.write(RAM+0x2600, bytes(0x20))
            c.call(0x10276bec, (RAM+0x2400, RAM+0x2600))
            encoder = bytes(c.u.mem_read(RAM+0x2600, 0x14))
            result.update(effective_property=effective, native_mode=list(native),
                          recorder_config_hex=config.hex(), mode_record_hex=row.hex(),
                          bitrate_max_average_mbps=[n/1e6 for n in struct.unpack_from('<2I', row, 20)],
                          encoder_parameters_hex=encoder.hex(),
                          encoder_max_average_mbps=[n/1e6 for n in struct.unpack_from('<2I', encoder, 8)],
                          recordable_ms=remaining, files_per_recording=files,
                          start=self.start_gate(remaining, native))
            result['verdict'] = 'native_start_rejected' if result['start']['status'] == 'rejected' else 'unknown_after_start_gate'
        except (UcError, AssertionError, ValueError) as exc:
            result.update(verdict='emulation_error', error=str(exc), faults=list(self.faults),
                          pc=hex(c.u.reg_read(UC_ARM_REG_PC)))
        result['substitutions'] = list(self.calls) + [
            {'address': '0x10149ef0', 'kind': 'capture property event, deliver value to RAM fixture'},
            {'kind': 'recorder configuration, card capacity and start state supplied by harness'}]
        return result


def quality_contract(cases):
    """Per mode: which recorder-config/encoder bytes change from HIGH to NORMAL.

    1080p is Nikon's working NORMAL path; a 4K mode is 'same_as_1080p' when its
    HIGH->NORMAL difference touches the same recorder-config bytes.
    """
    by = {}
    for r in cases:
        if 'recorder_config_hex' in r:
            by.setdefault(r['mode'], {})[r['requested_quality']] = r
    diff = lambda a, b_: [i for i, (x, y) in enumerate(zip(bytes.fromhex(a), bytes.fromhex(b_))) if x != y]
    out = {}
    for mode, pair in by.items():
        if set(pair) != {0, 1}:
            continue
        high, normal = pair[1], pair[0]
        out[mode] = {'config_bytes': diff(high['recorder_config_hex'], normal['recorder_config_hex']),
                     'encoder_bytes': diff(high['encoder_parameters_hex'], normal['encoder_parameters_hex']),
                     'native_high': high['native_mode'], 'native_normal': normal['native_mode'],
                     'mbps_high': high['encoder_max_average_mbps'], 'mbps_normal': normal['encoder_max_average_mbps']}
    reference = {tuple(v['config_bytes']) for m, v in out.items() if m.startswith('1080p') and v['config_bytes']}
    for mode, v in out.items():
        if mode.startswith('4k'):
            v['same_as_1080p'] = tuple(v['config_bytes']) in reference if reference else None
    return out


def markdown(report):
    lines = ['# Z50: проверка цепочки записи', '',
             'Исполняется ARM-код прошивки. `gate_passed` означает только прохождение проверки старта; работа кодировщика, матрицы и запись MOV не доказаны.', '',
             '| Образ | Отказ в коде | Дальнейшая запись неизвестна | Ошибка эмуляции |',
             '|---|---:|---:|---:|']
    for item in report['images']:
        cases = item.get('cases', [])
        counts = [sum(r['verdict'] == v for r in cases) for v in
                  ('native_start_rejected','unknown_after_start_gate','emulation_error')]
        lines.append(f"| {item['name']} | {counts[0]} | {counts[1]} | {counts[2]+int('error' in item)} |")
    lines += ['', 'Пользователь подтвердил запись S5 дольше 30 минут и отказ 4K NORMAL на S7 и на S8 (SHA-256 a5c5a819251ee87a…). Эти наблюдения независимы от стенда.', '',
              '## HIGH → NORMAL: что меняется', '',
              'В 1080p NORMAL отличается от HIGH байтом 12 конфигурации рекордера (native quality 0→1); остальное прошивка берёт из таблиц. '
              '«Как 1080p» — 4K меняет те же байты. «Не меняется» — путь после рекордера байт в байт как у HIGH, отличается только битрейт в строке.', '',
              '| Образ | 4K режим | Байты конфигурации | Байты кодировщика | native HIGH→NORMAL | Мбит/с HIGH→NORMAL | Как 1080p |',
              '|---|---|---|---|---|---|---|']
    for item in report['images']:
        for mode, v in quality_contract(item.get('cases', [])).items():
            if mode.startswith('4k'):
                same = {True: 'да', False: 'нет', None: '?'}[v['same_as_1080p']]
                lines.append(f"| {item['name']} | {mode} | {v['config_bytes'] or 'не меняется'} | {v['encoder_bytes'] or 'не меняется'} | "
                             f"{v['native_high']}→{v['native_normal']} | {v['mbps_high']}→{v['mbps_normal']} | {same} |")
    lines += ['',
             '## Сценарии', '',
             '| Образ | Режим | Качество | Битрейт макс/средн | Время, мс | Файлов | Результат |',
             '|---|---|---|---|---|---|---|']
    for item in report['images']:
        for r in item.get('cases', []):
            rates = '/'.join(str(x) for x in r.get('bitrate_max_average_mbps', []))
            quality = 'HIGH (1)' if r['requested_quality'] else 'NORMAL (0)'
            lines.append(f"| {item['name']} | {r['mode']} | {quality} | {rates} | {r.get('recordable_ms', '?')} | {r.get('files_per_recording', '?')} | {r['verdict']} |")
    return '\n'.join(lines)+'\n'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, action='append')
    p.add_argument('--all-safe', action='store_true')
    p.add_argument('--mode', choices=MODES, action='append')
    p.add_argument('--free-gib', type=float, default=128)
    p.add_argument('--no-card', action='store_true')
    p.add_argument('--output', type=Path, default=ROOT/'reports/recording-lab.json')
    a = p.parse_args()
    if a.output.suffix.lower() != '.json':
        p.error('--output must end in .json; the companion Markdown uses .md')
    if a.free_gib < 0 or not a.free_gib < 2**32:
        p.error('Invalid card capacity')
    paths = a.firmware or []
    if a.all_safe:
        paths = [ROOT/'firmware/extracted/z50-eg-stock.bin'] + sorted((ROOT/'output/install-safe').glob('EG1630*.BIN')) + paths
    if not paths:
        paths = [ROOT/'firmware/extracted/z50-eg-stock.bin', ROOT/'output/install-safe/EG1630S8.BIN']
    report = {'schema': 1, 'scope': 'native helpers with explicit service/state fixtures',
              'full_camera_emulation': False, 'images': []}
    failed = False
    for path in paths:
        entry = {'name': path.stem, 'path': str(path.resolve()), 'cases': []}
        report['images'].append(entry)
        try:
            data = load_image(path)
            entry['sha256'] = sha(data)
            # Each image gets a new native context; per-case RAM is explicitly reset.
            lab = RecordingLab(data)
            for mode in a.mode or MODES:
                for quality in (1, 0):
                    r = lab.run(mode, quality, int(a.free_gib*1024**3), not a.no_card)
                    entry['cases'].append(r)
                    failed |= r['verdict'] == 'emulation_error'
        except (ValueError, OSError, AssertionError) as exc:
            entry['error'] = str(exc)
            failed = True
        print(entry['name'], {v: sum(c['verdict']==v for c in entry['cases']) for v in sorted({c['verdict'] for c in entry['cases']})}, flush=True)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    a.output.with_suffix('.md').write_text(markdown(report), encoding='utf-8')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
