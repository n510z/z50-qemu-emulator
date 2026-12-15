# SPDX-License-Identifier: GPL-3.0-or-later
"""Execute selected EG selector -> packet builder -> coordinate helpers.

Synthetic capture state is explicit. Only optional metadata resource 2 is
replaced with an absent-resource response (not a capture-success response).
No sensor/ISP/IRQ/codec completion is invented. Native functions and the S15
wrapper execute in Unicorn, including all packet stores and memcpy helpers.
"""
import argparse
import json
from pathlib import Path
import struct

from recording_lab import Context, RAM, ROOT, load_image, sha
from readout_geometry_lab import SELECTOR, selector_state, FULL_SIZE, OFFSET, IMAGE_SIZE, halves
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC, UC_ARM_REG_LR

PACKET_BUILDER = 0x1007b1c6
AREA_FIELDS = ((0, 0, 1), (1, 2, 3), (2, 0, 1),
               (3, 0, 1), (5, 12, 13), (7, 0, 1))
STATE, OBJECT, VECTOR, OUTPUT, GEOMETRY = (RAM + n for n in (0, 0x4000, 0x5000, 0x6000, 0x8000))
SLOT_SIZE, GUARD, PAYLOAD_SIZE = 0x100, 0x20, 0x80


class CapturePacketLab:
    def __init__(self, image):
        self.c = Context(image)
        self.boundaries, self.writes, self.trace = [], [], []
        self.record_trace = False
        self.c.u.hook_add(UC_HOOK_CODE, self._resource, begin=0x100a9d90, end=0x100a9d90)
        self.c.u.hook_add(UC_HOOK_MEM_WRITE, self._write, begin=OUTPUT, end=OUTPUT+8*SLOT_SIZE-1)
        self.c.u.hook_add(UC_HOOK_CODE, self._trace)

    def _resource(self, u, address, size, data):
        resource = u.reg_read(UC_ARM_REG_R0)
        if resource != 2:
            raise ValueError(f'Unexpected resource request: {resource}')
        self.boundaries.append({'address': hex(address), 'resource': resource,
                                'fixture': 'optional metadata absent: pointer=0,length=0'})
        u.mem_write(u.reg_read(UC_ARM_REG_R1), bytes(8))
        u.reg_write(UC_ARM_REG_R0, 0)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def _write(self, u, access, address, size, value, data):
        self.writes.append({'pc': hex(u.reg_read(UC_ARM_REG_PC)), 'address': hex(address),
                            'size': size, 'value': value})

    def _trace(self, u, address, size, data):
        if self.record_trace:
            self.trace.append(hex(address))

    def run(self, fields, area=2, mask=0xff, packet_mode=0, trace=False, selected_type=None):
        self.boundaries.clear()
        self.writes.clear()
        self.trace.clear()
        self.record_trace = trace
        c = self.c
        result = dict(fields=fields, input_area=area, packet_mask=mask,
                      packet_mode=packet_mode, sensor_emulated=False, isp_emulated=False,
                      recording_started=None, movie_written=False)
        try:
            state = bytearray(selector_state(**fields))
            state[0x490] = area
            state[0x1401] = 0
            state[0x24f9] = 1
            struct.pack_into('<H', state, 0x496, 0x1234)
            struct.pack_into('<H', state, 0x5c6, 0x5678)
            c.write(STATE, state)
            readout = c.call(SELECTOR, (STATE,))
            if selected_type is not None:
                readout = selected_type  # explicit stale-state negative control
                result['selected_type_override_fixture'] = selected_type
            state[0x1402] = readout
            c.write(STATE, state)  # explicit hand-off normally done by CaptureService
            obj = bytearray(0x200)
            struct.pack_into('<I', obj, 0x138, STATE)
            for offset in range(0x60, 0x88, 4):
                struct.pack_into('<I', obj, offset, 0x12340000+offset)
            c.write(OBJECT, obj)
            c.write(OUTPUT, b'\xa5' * (8*SLOT_SIZE))
            pointers = [OUTPUT + i*SLOT_SIZE + GUARD if mask & (1 << i) else 0 for i in range(8)]
            vector = struct.pack('<8I', *pointers)
            c.write(VECTOR, vector)
            c.call(PACKET_BUILDER, (OBJECT, packet_mode, VECTOR))
            raw = bytes(c.u.mem_read(OUTPUT, 8*SLOT_SIZE))
            for i in range(8):
                block = raw[i*SLOT_SIZE:(i+1)*SLOT_SIZE]
                if pointers[i]:
                    if block[:GUARD] != b'\xa5'*GUARD or block[GUARD+PAYLOAD_SIZE:] != b'\xa5'*(SLOT_SIZE-GUARD-PAYLOAD_SIZE):
                        raise ValueError(f'Packet {i} guard overwritten')
                elif block != b'\xa5'*SLOT_SIZE:
                    raise ValueError(f'Absent packet {i} was written')
            if bytes(c.u.mem_read(STATE, len(state))) != state:
                raise ValueError('Shared capture state changed')
            if bytes(c.u.mem_read(OBJECT, len(obj))) != obj or bytes(c.u.mem_read(VECTOR, 32)) != vector:
                raise ValueError('Source object or pointer vector changed')
            packets = []
            for index, type_offset, area_offset in AREA_FIELDS:
                if not pointers[index]:
                    continue
                kind, out_area = (raw[index*SLOT_SIZE+GUARD+o] for o in (type_offset, area_offset))
                c.write(GEOMETRY, bytes([kind, out_area, 0, 0]) + bytes(0x40))
                c.call(FULL_SIZE, (GEOMETRY, GEOMETRY+0x10, GEOMETRY+0x14))
                c.call(OFFSET, (GEOMETRY, GEOMETRY+0x20))
                c.call(IMAGE_SIZE, (GEOMETRY, GEOMETRY+0x30))
                packets.append(dict(index=index, readout_type=kind, area=out_area,
                                    full_size=halves(c, GEOMETRY+0x10),
                                    offset=halves(c, GEOMETRY+0x20),
                                    image_size=halves(c, GEOMETRY+0x30)))
            result.update(verdict='observed_native_packets', readout_type=readout, packets=packets,
                          outputs_hex=raw.hex(), shared_state_unchanged=True, guards_intact=True)
        except Exception as exc:
            result.update(verdict='emulation_error', error=repr(exc))
        result.update(service_boundaries=list(self.boundaries), writes=list(self.writes))
        if trace:
            result['instruction_trace'] = list(self.trace)
        return result


CASES = [
    ('fhd_record', dict(mode=1, size=1)),
    ('fhd_field4', dict(mode=1, size=1, f4=1)),
    ('4k_record', dict(mode=1, size=2)),
    ('4k_field4', dict(mode=1, size=2, f4=1)),
    ('slow0', dict(mode=1, size=1, slow=0)),
    ('slow1', dict(mode=1, size=1, slow=1)),
    ('slow_field4', dict(mode=1, size=1, slow=0, f4=1)),
    ('photo_lv', dict(mode=0)),
    ('still_override', dict(mode=1, size=1, still_flag=1)),
    ('byte1_override', dict(mode=1, size=1, f1=1)),
    ('f10_override', dict(mode=1, size=1, f10=1)),
    ('f10_2b90_override', dict(mode=1, size=1, f10=1, f2b90=1)),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        p.error('Output exists; choose a new evidence file')
    report = dict(schema=1, scope='native packet/coordinate contracts on synthetic state',
                  recording_proven=False, images=[])
    failed = False
    for path in args.firmware:
        image = load_image(path)
        lab = CapturePacketLab(image)
        cases = []
        for name, fields in CASES:
            for area in (0, 2, 4):
                r = lab.run(fields, area=area, trace=name == 'fhd_record' and area == 2)
                r['case'] = name
                cases.append(r)
        errors = sum(r['verdict'] == 'emulation_error' for r in cases)
        failed |= errors != 0
        report['images'].append(dict(path=str(path.resolve()), sha256=sha(image), cases=cases))
        print(path.name, 'observed', len(cases)-errors, 'emulation_error', errors)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1)+'\n', encoding='utf-8')
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
