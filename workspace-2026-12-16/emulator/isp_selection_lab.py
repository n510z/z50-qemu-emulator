# SPDX-License-Identifier: GPL-3.0-or-later
"""Trace native ISP row selection to the configuration boundary, not hardware.

Synthetic state/idle bookkeeping and one RTOS mutex fixture are explicit.
The run stops BEFORE configuration functions 0x100d26c8/0x100d28f2. A selected
row is not evidence of sensor/ISP output. Statistics are audited independently.
"""
import argparse
import json
from pathlib import Path
import struct

from recording_lab import Context, RAM, STACK, STOP, load_image, sha
from readout_geometry_lab import SELECTOR, selector_state
from capture_packet_lab import CASES
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *

ENTRY = 0x100d2a40
BOUNDARIES = (0x100d26c8, 0x100d28f2)
STATE, OBJECT = RAM, RAM+0x4000
BOOKKEEPING = 0xc295c298
ROW_TABLE = 0xc18fa7b0


class IspSelectionLab:
    def __init__(self, image):
        self.c = Context(image)
        self.c.map(BOOKKEEPING & ~0xfff, 0x1000)
        # S84+ live-param block P and the S115 P4 journal ring: native buffer
        # builders reach the hooked 0x101244aa, whose journal writes the ring.
        self.c.map(0xd038c000, 0x24000)
        self.trace, self.services = [], []
        self.boundary = None
        self.c.u.hook_add(UC_HOOK_CODE, self._observe)

    def _observe(self, u, address, size, data):
        self.trace.append(hex(address))
        if address == 0x10172f44:
            self.services.append(dict(address=hex(address), kind='RTOS mutex fixture'))
            u.reg_write(UC_ARM_REG_R0, 1)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        if address in BOUNDARIES:
            self.boundary = address
            u.emu_stop()

    def run(self, fields, area=2, channel=0, fps=2, selected_type=None):
        c, u = self.c, self.c.u
        result = dict(fields=fields, area=area, channel=channel, statistics_fps_fixture=fps,
                      sensor_emulated=False, isp_emulated=False, movie_written=False,
                      recording_started=None)
        self.trace.clear()
        self.services.clear()
        self.boundary = None
        try:
            state = bytearray(selector_state(**fields))
            state[0x490] = area
            c.write(STATE, state)
            readout = c.call(SELECTOR, (STATE,))
            if selected_type is not None:
                result['selected_type_override_fixture'] = selected_type
                readout = selected_type
            state[0x1402] = readout
            c.write(STATE, state)
            c.write(OBJECT, bytes(0x200))
            c.word(OBJECT+0x138, STATE)
            c.write(BOOKKEEPING & ~0xfff, bytes(0x1000))
            # Explicit idle channel, no alternate ISP route requested.
            c.word(0xc18fa928+channel*4, 0)  # busy flag read at 0x100d2a5a
            for reg, value in ((UC_ARM_REG_R0, OBJECT), (UC_ARM_REG_R1, channel),
                               (UC_ARM_REG_R2, 0), (UC_ARM_REG_SP, STACK+0xf0000),
                               (UC_ARM_REG_LR, STOP | 1)):
                u.reg_write(reg, value)
            u.emu_start(ENTRY | 1, STOP, count=10000, timeout=2000000)
            if self.boundary is None:
                raise ValueError(f'ISP configuration boundary not reached: {u.reg_read(UC_ARM_REG_PC):#x}')
            row = u.reg_read(UC_ARM_REG_R2)
            if not 0 <= row < 7:
                raise ValueError(f'Invalid native ISP row {row}')
            words = list(struct.unpack('<8I', u.mem_read(ROW_TABLE+row*32, 32)))
            trace = list(self.trace)
            if bytes(u.mem_read(STATE, len(state))) != state:
                raise ValueError('Shared capture state changed')
            # Independent native statistics selector/getter, using an explicit
            # fps argument, not claiming this was reached through ISP start.
            c.write(RAM+0x5000, bytes(8))
            c.call(0x10174ebc, (fields['mode'], RAM+0x5000, RAM+0x5004,
                                fps, fields.get('size', 0), fields.get('slow', 2)))
            index = u.mem_read(RAM+0x5000, 1)[0]
            pointer = c.call(0x101cedd8, (index,))
            stats = list(struct.unpack('<15I', u.mem_read(pointer, 60)))
            result.update(verdict='unknown_after_isp_selection', readout_type=readout,
                          boundary=hex(self.boundary), row_index=row, row_words=words,
                          isp_input=words[:2], isp_output=words[4:6],
                          statistics_index=index, statistics_dimensions=stats[:2],
                          shared_state_unchanged=True, instruction_trace=trace,
                          configuration_executed=False)
        except Exception as exc:
            result.update(verdict='emulation_error', error=repr(exc), instruction_trace=list(self.trace))
        result['service_boundaries'] = list(self.services)
        result['state_fixtures'] = ['synthetic capture state', 'selected type hand-off',
                                    'idle ISP bookkeeping', 'alternate route disabled']
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new evidence file')
    report = dict(schema=1, scope='native ISP selection to a service boundary', images=[])
    failed = False
    for path in args.firmware:
        image = load_image(path)
        lab = IspSelectionLab(image)
        cases = []
        for name, fields in CASES:
            for area in (0, 2, 4):
                case = lab.run(fields, area=area)
                case['case'] = name
                cases.append(case)
        errors = sum(c['verdict'] == 'emulation_error' for c in cases)
        failed |= bool(errors)
        report['images'].append(dict(path=str(path.resolve()), sha256=sha(image), cases=cases))
        print(path.name, 'unknown_after_isp_selection', len(cases)-errors, 'emulation_error', errors, flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1)+'\n', encoding='utf-8')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
