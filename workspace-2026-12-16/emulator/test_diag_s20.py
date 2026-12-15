# SPDX-License-Identifier: GPL-3.0-or-later
"""S20-diag logger: executed with an observed file API, never real card I/O.

The four file functions are replaced by a recording fixture (declared here);
everything else runs native S20 code. Checks: buffer descriptors equal S19 in
every state, the logger runs only in movie mode, the path encodes mode/size/id,
the five writes have the declared sources and lengths, and an open failure
writes nothing. Proves nothing about the camera's real file service.
"""
import json
import struct
import unittest

from recording_lab import ROOT, RAM, Context, load_image, sha
import build_diag_s20
from readout_geometry_lab import selector_state
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3

S19 = ROOT/'output/open-gate-s19/EG1630SL.BIN'
S20 = ROOT/'output/diag-s20/EG1630SM.BIN'
STATE, OBJ, HOLDER = RAM + 0x10000, RAM + 0x8000, RAM + 0x7000
PATH_SET, OPEN, WRITE, CLOSE = 0x102e3642, 0x102e3646, 0x102924fa, 0x102e36d2
FILE_OK = 0x04390080


def diagnostic(path):
    """Use the saved diagnostic or reconstruct it in memory from a verified base."""
    manifest = json.loads(path.with_suffix('.json').read_text(encoding='utf8'))
    if path.exists():
        image = load_image(path)
    else:
        gate, source = {
            'S20-diag': ('all', S19),
            'S20-diag-r1': ('fhd', S19),
            'S21-diag': ('record', S19),
            'S22-diag': ('fhd', S19),
            'S23-diag': ('fhd_any', ROOT/'output/open-gate-s23/EG1630SQ.BIN'),
            'S24-diag': ('fhd_pair', ROOT/'output/open-gate-s24/EG1630SS.BIN'),
        }[manifest['step']]
        ranges = [(int(a, 16), n) for a, n in manifest.get('register_ranges', [])]
        base = load_image(source)
        if sha(base) != manifest['source_sha256']:
            raise ValueError(f'Wrong diagnostic base: {source}')
        image, _ = build_diag_s20.build(
            base, gate, ranges, sensor=bool(manifest.get('sensor_dump')),
            pool=bool(manifest.get('pool_dump')), archival=True)
    if sha(image) != manifest['sha256']:
        raise ValueError(f'Diagnostic SHA-256 mismatch: {path}')
    return image


class FileFixture:
    def __init__(self, c, open_result=FILE_OK):
        self.c, self.calls, self.open_result = c, [], open_result
        for address in (PATH_SET, OPEN, WRITE, CLOSE):
            c.u.hook_add(UC_HOOK_CODE, self._hook, begin=address, end=address)

    def _hook(self, u, address, size, data):
        r = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        result = 0
        if address == PATH_SET:
            self.calls.append(('path', bytes(u.mem_read(r[1], 16)).split(b'\0')[0].decode()))
        elif address == OPEN:
            self.calls.append(('open', r[1], r[2]))
            result = self.open_result
            if result == FILE_OK:
                u.mem_write(r[0] + 8, struct.pack('<I', 0x77))
        elif address == WRITE:
            self.calls.append(('write', r[0], bytes(u.mem_read(r[1], r[2]))))
            u.mem_write(r[3], struct.pack('<I', r[2]))
        else:
            self.calls.append(('close',))
            result = FILE_OK
        u.reg_write(UC_ARM_REG_R0, result)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))


def state_bytes(fields, area, kind):
    s = bytearray(selector_state(**fields))
    s[0x490], s[0x1402] = area, kind
    for i in range(0x1400, 0x1410):
        s[i] = s[i] or (i & 0x7f)
    s[0x1402] = kind
    return bytes(s)


def run(image, state, buffer_id, open_result=FILE_OK):
    c = Context(image)
    files = FileFixture(c, open_result)
    c.write(STATE, state)
    c.write(OBJ, bytes(0x80))
    c.write(HOLDER, struct.pack('<I', 0x40000000))
    c.word(OBJ + 4, HOLDER)
    c.call(0x10126074, (OBJ, STATE, buffer_id))
    return bytes(c.u.mem_read(OBJ, 0x80)), files.calls


# tag = file-name mode character: '0'+size for record, 'a'+size for f4 != 0
CASES = [
    ('fhd_record', dict(mode=1, size=1), 2, 3, '1'),
    ('fhd_preview', dict(mode=1, size=1, f4=1), 2, 5, 'b'),
    ('4k_record', dict(mode=1, size=2), 2, 8, '2'),
    ('photo_lv', dict(mode=0), 2, 3, None),
]


class DiagS20(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s19, cls.s20 = load_image(S19), diagnostic(S20)

    def test_descriptors_equal_s19_and_log_gate(self):
        for name, fields, area, kind, tag in CASES:
            for buffer_id in (0x1b, 0x20, 0x2c):
                state = state_bytes(fields, area, kind)
                want, none = run(self.s19, state, buffer_id)
                got, calls = run(self.s20, state, buffer_id)
                self.assertEqual(got, want, (name, hex(buffer_id)))
                self.assertEqual(none, [])
                if tag is None:
                    self.assertEqual(calls, [], name)
                    continue
                self.assertEqual(calls[0], ('path', f'A:\\WD{tag}{buffer_id:02X}.BIN'))
                self.assertEqual(calls[1], ('open', 0x301, 0))
                writes = [x for x in calls if x[0] == 'write']
                self.assertEqual([len(w[2]) for w in writes], [0x20, 0x4a0, 0x10, 0x20, 0x80])
                self.assertTrue(all(w[1] == 0x77 for w in writes))
                header = struct.unpack('<4s7I', writes[0][2])
                self.assertEqual(header[:3], (b'WLD1', buffer_id, int(name == 'fhd_record')))
                self.assertEqual(header[3:5], (STATE, OBJ))
                self.assertEqual(writes[1][2], state[:0x4a0])
                self.assertEqual(writes[2][2], state[0x1400:0x1410])
                self.assertEqual(writes[3][2], state[0x2a00:0x2a20])
                self.assertEqual(writes[4][2], got)
                self.assertEqual(calls[-1], ('close',))

    def test_r1_logs_only_fhd_record_buffer_1b(self):
        # Hardware 2026-10-31: S20 hung entering movie mode after its first log
        # (WDC1B, WD21B written). r1 must not touch preview, 4K or other ids.
        r1 = diagnostic(ROOT/'output/diag-s20-r1/EG1630SN.BIN')
        for name, fields, area, kind, _ in CASES:
            for buffer_id in (0x1b, 0x20, 0x2c):
                state = state_bytes(fields, area, kind)
                got, calls = run(r1, state, buffer_id)
                self.assertEqual(got, run(self.s19, state, buffer_id)[0], (name, hex(buffer_id)))
                logged = name == 'fhd_record' and buffer_id == 0x1b
                self.assertEqual(bool(calls), logged, (name, hex(buffer_id)))
                if logged:
                    self.assertEqual(calls[0], ('path', 'A:\\WD11B.BIN'))
                    self.assertEqual(len([c for c in calls if c[0] == 'write']), 5)

    def test_s21_register_dump(self):
        # Register pages are a fixture holding value == address; the dump must
        # contain exactly the declared ranges, in order, after the state record.
        ranges = [(int(a, 16), n) for a, n in
                  json.loads((ROOT/'output/diag-s21/EG1630SO.json').read_text())['register_ranges']]
        expected = b''.join(struct.pack('<I', a + 4 * i) for a, n in ranges for i in range(n))
        s21 = diagnostic(ROOT/'output/diag-s21/EG1630SO.BIN')
        logged = {'fhd_record': 'A:\\WD11B.BIN', '4k_record': 'A:\\WD21B.BIN'}
        for name, fields, area, kind, _ in CASES:
            for buffer_id in (0x1b, 0x20):
                state = state_bytes(fields, area, kind)
                c = Context(s21)
                for page in sorted({(a + 4 * i) & ~0xfff for a, n in ranges for i in range(n)}):
                    c.u.mem_map(page, 0x1000)
                    c.u.mem_write(page, b''.join(struct.pack('<I', page + j) for j in range(0, 0x1000, 4)))
                files = FileFixture(c)
                c.write(STATE, state)
                c.write(OBJ, bytes(0x80))
                c.write(HOLDER, struct.pack('<I', 0x40000000))
                c.word(OBJ + 4, HOLDER)
                c.call(0x10126074, (OBJ, STATE, buffer_id))
                got = bytes(c.u.mem_read(OBJ, 0x80))
                self.assertEqual(got, run(self.s19, state, buffer_id)[0], (name, hex(buffer_id)))
                want_log = buffer_id == 0x1b and name in logged
                self.assertEqual(bool(files.calls), want_log, (name, hex(buffer_id)))
                if want_log:
                    self.assertEqual(files.calls[0], ('path', logged[name]))
                    writes = [x[2] for x in files.calls if x[0] == 'write']
                    self.assertEqual(writes[1], state[:0x4a0])
                    self.assertTrue(all(len(w) <= 0x100 for w in writes[5:]))
                    self.assertEqual(b''.join(writes[5:]), expected)
                    self.assertEqual(files.calls[-1], ('close',))

    def test_s22_sensor_dump(self):
        # Fixtures: request global, sensor cfg struct and a driver blob whose
        # pointer sits at [0xc18faf34 + 0x14]; the dump must follow that pointer.
        s22 = diagnostic(ROOT/'output/diag-s22/EG1630SP.BIN')
        request, cfg, ctx, blob = 0xc18fae0c, 0xc296e8b8, 0xc18faf34, RAM + 0x40000
        for name, fields, area, kind, _ in CASES:
            state = state_bytes(fields, area, kind)
            c = Context(s22)
            for base in (request & ~0xfff, cfg & ~0xfff, ctx & ~0xfff):
                try:
                    c.u.mem_map(base, 0x2000)
                except Exception:
                    pass
            pattern = lambda tag, n: bytes((tag + i) & 0xff for i in range(n))
            c.write(request, pattern(0x10, 0x100))
            c.write(cfg, pattern(0x40, 0x100))
            c.write(ctx + 0x14, struct.pack('<I', blob))
            c.write(blob + 0x8d0, pattern(0x70, 0x780))
            files = FileFixture(c)
            c.write(STATE, state)
            c.write(OBJ, bytes(0x80))
            c.write(HOLDER, struct.pack('<I', 0x40000000))
            c.word(OBJ + 4, HOLDER)
            c.call(0x10126074, (OBJ, STATE, 0x1b))
            self.assertEqual(bytes(c.u.mem_read(OBJ, 0x80)), run(self.s19, state, 0x1b)[0], name)
            self.assertEqual(bool(files.calls), name == 'fhd_record', name)
            if name == 'fhd_record':
                writes = [x[2] for x in files.calls if x[0] == 'write']
                self.assertEqual(struct.unpack_from('<I', writes[0], 0x14)[0], blob)
                self.assertEqual(writes[5:], [pattern(0x10, 0x100), pattern(0x40, 0x100), pattern(0x70, 0x780)])

    def test_s23_diag_preview_and_record(self):
        # S23 fails entering 1080p preview on hardware: log 1080p preview (WDb1B)
        # and record (WD11B), buffer 0x1b; then 133 registers, then sensor block.
        ranges = [(int(a, 16), n) for a, n in
                  json.loads((ROOT/'output/diag-s23/EG1630SR.json').read_text())['register_ranges']]
        expected = b''.join(struct.pack('<I', a + 4 * i) for a, n in ranges for i in range(n))
        image = diagnostic(ROOT/'output/diag-s23/EG1630SR.BIN')
        logged = {'fhd_record': 'A:\\WD11B.BIN', 'fhd_preview': 'A:\\WDb1B.BIN'}
        for name, fields, area, kind, _ in CASES:
            for buffer_id in (0x1b, 0x20):
                state = state_bytes(fields, area, kind)
                c = Context(image)
                for page in sorted({(a + 4 * i) & ~0xfff for a, n in ranges for i in range(n)}):
                    c.u.mem_map(page, 0x1000)
                    c.u.mem_write(page, b''.join(struct.pack('<I', page + j) for j in range(0, 0x1000, 4)))
                for base in (0xc18fa000, 0xc18fb000, 0xc296e000, 0xc296f000):
                    try:
                        c.u.mem_map(base, 0x1000)
                    except Exception:
                        pass  # already mapped by the scatter-table fixture
                c.write(0xc18faf34 + 0x14, struct.pack('<I', RAM + 0x40000))
                files = FileFixture(c)
                c.write(STATE, state)
                c.write(OBJ, bytes(0x80))
                c.write(HOLDER, struct.pack('<I', 0x40000000))
                c.word(OBJ + 4, HOLDER)
                c.call(0x10126074, (OBJ, STATE, buffer_id))
                self.assertEqual(bytes(c.u.mem_read(OBJ, 0x80)), run(self.s19, state, buffer_id)[0], name)
                want = buffer_id == 0x1b and name in logged
                self.assertEqual(bool(files.calls), want, (name, hex(buffer_id)))
                if want:
                    self.assertEqual(files.calls[0], ('path', logged[name]))
                    writes = [x[2] for x in files.calls if x[0] == 'write']
                    regs = b''.join(writes[5:-3])
                    self.assertEqual(regs, expected)
                    self.assertEqual([len(w) for w in writes[-3:]], [0x100, 0x100, 0x780])

    def test_s24_diag_pool_dump(self):
        # 1080p record, buffers 0x1b and 0x2c: pool table 0xc1f1dbe4 (0x1450
        # bytes) and a 64 KiB window starting 0x8000 below the descriptor page.
        image = diagnostic(ROOT/'output/diag-s24/EG1630SU.BIN')
        pool, pool_bytes = 0xc1f1dbe4, 0x32 * 0x68
        for name, fields, area, kind, _ in CASES:
            for buffer_id in (0x1b, 0x20, 0x2c):
                state = state_bytes(fields, area, kind)
                c = Context(image)
                for page in range(pool & ~0xfff, pool + pool_bytes, 0x1000):
                    try:
                        c.u.mem_map(page, 0x1000)
                    except Exception:
                        pass
                c.write(pool, bytes((i * 7) & 0xff for i in range(pool_bytes)))
                for base in (0xc18fa000, 0xc18fb000, 0xc296e000, 0xc296f000):
                    try:
                        c.u.mem_map(base, 0x1000)
                    except Exception:
                        pass
                c.write(0xc18faf34 + 0x14, struct.pack('<I', RAM + 0x40000))
                obj = RAM + 0x9000
                files = FileFixture(c)
                c.write(STATE, state)
                c.write(obj, bytes(0x80))
                c.write(HOLDER, struct.pack('<I', 0x40000000))
                c.word(obj + 4, HOLDER)
                c.call(0x10126074, (obj, STATE, buffer_id))
                c2 = Context(self.s19)
                c2.write(STATE, state); c2.write(OBJ, bytes(0x80))
                c2.write(HOLDER, struct.pack('<I', 0x40000000)); c2.word(OBJ + 4, HOLDER)
                c2.call(0x10126074, (OBJ, STATE, buffer_id))
                self.assertEqual(bytes(c.u.mem_read(obj, 0x80)), bytes(c2.u.mem_read(OBJ, 0x80)), name)
                want = name == 'fhd_record' and buffer_id in (0x1b, 0x2c)
                self.assertEqual(bool(files.calls), want, (name, hex(buffer_id)))
                if want:
                    self.assertEqual(files.calls[0], ('path', f'A:\\WD1{buffer_id:02X}.BIN'))
                    writes = [x[2] for x in files.calls if x[0] == 'write']
                    window = struct.unpack_from('<I', writes[0], 0x18)[0]
                    self.assertEqual(window, ((obj >> 12) << 12) - 0x8000)
                    self.assertEqual(writes[-2], bytes((i * 7) & 0xff for i in range(pool_bytes)))
                    self.assertEqual(len(writes[-1]), 0x10000)

    def test_open_failure_writes_nothing(self):
        got, calls = run(self.s20, state_bytes(dict(mode=1, size=1), 2, 3), 0x1b, open_result=0x1234)
        self.assertEqual([c[0] for c in calls], ['path', 'open'])
        want, _ = run(self.s19, state_bytes(dict(mode=1, size=1), 2, 3), 0x1b)
        self.assertEqual(got, want)


if __name__ == '__main__':
    unittest.main()
