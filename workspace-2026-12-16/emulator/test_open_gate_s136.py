"""S136: the S135 wrapper tests with the reversed polarity, plus the frame size page.

normal 4K  : S136 with ACT != 'OGT1' must act like S13 (stock 4K path), image output/install-safe/EG1630SD.BIN
Open Gate  : S136 with ACT == 'OGT1' must act like S134.
The page tests execute the appended code and the stock frame size setters natively; no menu is drawn.
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import build_z50 as b
import build_open_gate_s136 as s
import test_open_gate_s135 as t
from z50_native import RAM, STOP
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *

machine, run = t.machine, t.run


class Variant:
    """Inherited tests use S136 without mutating the imported S135 suite."""
    builder = s
    NORMAL, GATE = 0x55555555, s.MAGIC


class Lookups(Variant, t.Lookups):
    pass


class Sites(Variant, t.Sites):
    pass


class Hold(Variant, t.Hold):
    pass


class SizePage(Variant, t.Base):
    CALLS = {s.SET_TEXT: 'text', s.UI_GET: 'get', s.MODE_QUERY: 'query', s.SELECT_CURSOR: 'cursor',
             s.SELECT_CURRENT: 'current', s.ROW_STATE: 'state', s.ROW_ENABLE: 'enable', s.SIZE_SET: 'set'}

    def ui(self, image, start, args, triple=(2, 4, 0), req=0, act=0, filled=(b'', b''), buffers=True, stop=None):
        """Run with the UI services replaced by a log; SIZE_KEY and TABLE_FIND run natively."""
        c = machine(image, 0)
        c.word(s.REQ, req)
        c.word(s.ACT, act)
        c.map(s.TEXT_SLOT_TABLE, 0x1000)
        for i, (_, slot, *_) in enumerate(s.GATE_ROWS):
            if buffers:
                c.word(s.TEXT_SLOT_TABLE + slot*12 + 4, RAM + 0x2000 + 0x40*i)
                c.write(RAM + 0x2000 + 0x40*i, filled[i] + bytes(8))
        values = {0xb01: triple[0], 0xb02: triple[1], 0xb03: triple[2]}
        log = []
        u = c.u

        def code(u, address, size, _):
            name = self.CALLS.get(address)
            if not name:
                return
            r = [u.reg_read(UC_ARM_REG_R0 + i) for i in range(3)]
            result = 0
            if name == 'text':
                log.append((name, bytes(u.mem_read(r[0], 40)).split(b'\0')[0].decode(), r[1], r[2]))
            elif name == 'get':
                result = values[r[0]]
            elif name == 'set':
                log.append((name, r[0], struct.unpack('<3I', bytes(u.mem_read(r[1], 12))), r[2]))
            elif name == 'state':
                result = r[0] & 1
                log.append((name, r[0], r[1]))
            elif name != 'query':
                log.append((name, *r[:2]) if name == 'cursor' else (name, *r))
            u.reg_write(UC_ARM_REG_R0, result)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        h = u.hook_add(UC_HOOK_CODE, code)
        c.call(start, args)
        u.hook_del(h)
        return log, c

    def words(self, at, n, image=None):
        return struct.unpack_from(f'<{n}I', image or self.new, at - b.BASE)

    def test_page_tables(self):
        meta = self.words(s.SIZE_META, 6)
        self.assertEqual(meta[:3] + meta[5:], s.SIZE_META_OLD[:3] + (0x7000f,))
        self.assertEqual((meta[3], meta[4]), (self.where['rows'], self.where['events']))
        old_rows = [self.words(s.SIZE_META_OLD[3] + 28*i, 7, self.s134) for i in range(13)]
        new_rows = [self.words(meta[3] + 28*i, 7) for i in range(15)]
        gate = [(slot, 0xffff, 0xffff, 1, 0x1200, 0xffff, row) for _, slot, row, _ in s.GATE_ROWS]
        self.assertEqual(new_rows, old_rows[:3] + gate + old_rows[3:])
        self.assertEqual(len({r[6] for r in new_rows}), 15)
        old_events = self.words(s.SIZE_META_OLD[4], 13, self.s134)
        new_events = self.words(meta[4], 15)
        self.assertEqual(new_events[5:], old_events[3:])                      # 1080p and slow-motion rows: stock tables
        for position, stock_row in ((0, 0), (1, 1), (2, 2), (3, 0), (4, 1)):
            old = self.s134[old_events[stock_row] - b.BASE:old_events[stock_row] - b.BASE + s.EVENT_LEN]
            new = self.new[new_events[position] - b.BASE:new_events[position] - b.BASE + s.EVENT_LEN]
            self.assertEqual({k//16 for k in range(s.EVENT_LEN) if old[k] != new[k]}, set(s.HANDLERS))
            self.assertEqual(len({struct.unpack_from('<I', new, k*16 + 4)[0] for k in s.HANDLERS}), 1)

    def setter(self, position):
        table = self.words(self.words(s.SIZE_META, 6)[4] + 4*position, 1)[0]
        return self.words(table + 16*s.HANDLERS[0] + 4, 1)[0] & ~1

    def stock_setter(self, row):
        """What the stock row stores: run the stock setter in the S134 image."""
        log, _ = self.ui(self.s134, s.STOCK_4K[row][1], ())
        return log

    def test_setters(self):
        for position, stock_row, gate in ((0, 0, False), (1, 1, False), (2, 2, False), (3, 0, True), (4, 1, True)):
            final = self.stock_setter(stock_row)
            self.assertEqual(len(final), 1)
            self.assertEqual(final[0][1:], (s.SIZE_IDS, (2, s.STOCK_4K[stock_row][2], 0), 3))
            for act in (s.MAGIC, 0, 0x55555555):
                log, c = self.ui(self.new, self.setter(position), (), req=0x77777777, act=act)
                self.assertEqual(c.read_word(s.REQ), s.MAGIC if gate else 0)
                self.assertEqual(c.read_word(s.ACT), act)                     # only the ch8 filler latches
                kick = [('set', s.SIZE_IDS, (1, s.STOCK_4K[stock_row][2], 0), 3)]
                self.assertEqual(log, (kick if (act == s.MAGIC) != gate else []) + final, (position, hex(act)))

    def test_intermediate_size_is_a_stock_row(self):
        """The 1080p triple of the kick is exactly what a stock 1080p row stores."""
        events = self.words(s.SIZE_META_OLD[4], 13, self.s134)
        stock = set()
        for e in events:
            setter = self.words(e + 16*s.HANDLERS[0] + 4, 1, self.s134)[0] & ~1
            stock.add(self.ui(self.s134, setter, ())[0][0][2])
        for _, _, rate in s.STOCK_4K:
            self.assertIn((1, rate, 0), stock)

    def test_init_matches_stock_and_marks_the_gate_row(self):
        keep = lambda log: [x for x in log if x[0] != 'text']  # noqa: E731
        for triple in ((2, 4, 0), (2, 5, 0), (2, 6, 0), (1, 4, 0), (1, 2, 0), (1, 6, 2)):
            ref, _ = self.ui(self.s134, s.SIZE_INIT, (0x1234,), triple=triple)
            self.assertEqual(ref[-2][0], 'cursor')
            for req in (0, 0x55555555):
                log, _ = self.ui(self.new, self.where['init'], (0x1234,), triple=triple, req=req)
                self.assertEqual(keep(log), ref, triple)
            log, _ = self.ui(self.new, self.where['init'], (0x1234,), triple=triple, req=s.MAGIC)
            row = {(2, 4, 0): 0x2350, (2, 5, 0): 0x2351}.get(triple)
            if row is None:
                self.assertEqual(keep(log), ref, triple)
            else:
                self.assertEqual(keep(log)[:-2], ref[:-2])
                self.assertEqual(keep(log)[-2:], [('cursor', 0x1234, row), ('current', 0x1234, row, 1)])
            self.assertEqual([x for x in log if x[0] == 'text'], [('text', label, slot, 0) for label, slot, *_ in s.GATE_ROWS])

    def test_early_labels(self):
        """Ours only into empty slots, then the S13 routine exactly as before."""
        texts = lambda log: [x for x in log if x[0] == 'text']  # noqa: E731
        for filled in ((b'', b''), (b'Other', b'Other')):
            ref, _ = self.ui(self.s134, s.OLD_ENSURE, (), filled=filled)
            log, _ = self.ui(self.new, s.OLD_ENSURE, (), filled=filled)
            ours = [('text', label, slot, 0) for label, slot, *_ in s.GATE_ROWS] if not filled[0] else []
            self.assertEqual(texts(log), ours + texts(ref))
        log, _ = self.ui(self.new, s.OLD_ENSURE, (), buffers=False)
        self.assertEqual(texts(log), texts(self.ui(self.s134, s.OLD_ENSURE, (), buffers=False)[0]))


class Image(Variant, t.Base):
    def test_only_declared_bytes_changed(self):
        allowed = set()
        for e in self.manifest['edits']:
            at = int(e['address'], 16) - b.BASE
            allowed.update(range(at, at + e['bytes']))
        body = len(self.s134) - 2
        self.assertTrue({i for i in range(body) if self.s134[i] != self.new[i]} <= allowed)
        self.assertEqual(len(self.manifest['edits']), 6 + 7 + 1 + 3 + 2 + 3)
        self.assertEqual(self.new[s.MODE_TABLE - b.BASE:s.MODE_TABLE - b.BASE + 72], bytes(range(24))*3)
        # quality page stays the S13 one
        self.assertEqual(self.new[s.METADATA - b.BASE:s.METADATA - b.BASE + 24], self.s134[s.METADATA - b.BASE:s.METADATA - b.BASE + 24])

    def test_preview_record(self):
        image, manifest = s.build(True)
        at, size = s.RECORDS['t2_4']
        s135p = (b.ROOT/'output/open-gate-s135p/EG1630W8.BIN').read_bytes()   # camera-proven record
        self.assertEqual(image[at - b.BASE:at - b.BASE + size], s135p[at - b.BASE:at - b.BASE + size])
        self.assertEqual(manifest['step'], 'S136')


if __name__ == '__main__':
    unittest.main()
