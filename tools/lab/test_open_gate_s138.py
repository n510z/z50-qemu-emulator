"""S137 (icons in the Open Gate rows) and S138 (application row + NKA1 loader).

The loader and the applications are compiled ARM code executed in Unicorn; every firmware service they
call is replaced by a recording fixture, so these tests cover our code only. The native path (kernel,
FAT, heap execution) is emulator/diag_task_probe.py with output/diag-s138-loader.
"""
from pathlib import Path
import binascii
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'tools'))
import build_z50 as b
import build_nka as nka
import build_open_gate_s136 as s136
import build_open_gate_s137 as s137
import build_open_gate_s138 as s138
import test_open_gate_s136 as t6
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import *

HEAP, FILE_OK = 0xc3000000, 0x04390080
SERVICES = {0x10173018: 'bzero', 0x10172348: 'malloc', 0x1017235a: 'free', 0x101db080: 'cache', 0x101db010: 'clean',
            0x10035fdc: 'cre', 0x10036444: 'sta', 0x10036048: 'del', 0x1005223c: 'exd', 0x102e3642: 'path',
            0x102e3646: 'open', 0x102e37b8: 'read', 0x102924fa: 'write', 0x102e36d2: 'close', 0x10172412: 'setting'}


def words(image, at, n):
    return struct.unpack_from(f'<{n}I', image, at - b.BASE)


class S137(unittest.TestCase):
    def test_icons(self):
        old = s137.SOURCE[0].read_bytes()
        new, manifest = s137.build()
        rows = words(new, s136.SIZE_META, 6)[3]
        changed = {i + b.BASE for i in range(len(old) - 2) if old[i] != new[i]}
        self.assertEqual(changed, {rows + 28*r + 16 for r in (3, 4)} | {rows + 28*r + k for r in (3, 4) for k in (20, 21)})
        for gate, stock in ((3, 0), (4, 1)):
            g, st = words(new, rows + 28*gate, 7), words(new, rows + 28*stock, 7)
            self.assertEqual(g[:4] + g[6:], words(old, rows + 28*gate, 7)[:4] + words(old, rows + 28*gate, 7)[6:])
            self.assertEqual((g[4], g[5]), (0x1201, st[5]))
            self.assertEqual(st[4], 0x1001)
        self.assertEqual([m['icon'] for m in manifest['menu_icons']], ['0x818', '0x817'])


class S138(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = s138.SOURCE[0].read_bytes()
        cls.new, cls.manifest = s138.build()
        cls.where = {k: int(v, 16) for k, v in cls.manifest['app_loader']['stubs'].items()}
        cls.symbols = {k: int(v, 16) for k, v in cls.manifest['app_loader']['symbols'].items()}
        cls.hello, _ = nka.build_app('hello')

    def test_only_declared_bytes_changed(self):
        allowed = set()
        for e in self.manifest['edits']:
            at = int(e['address'], 16) - b.BASE
            allowed.update(range(at, at + e['bytes']))
        body = len(self.old) - 2
        self.assertTrue({i for i in range(body) if self.old[i] != self.new[i]} <= allowed)
        self.assertEqual(len(self.manifest['edits']), 2)
        # the early label hook stays the S136 one
        self.assertEqual(self.new[s136.OLD_ENSURE - b.BASE:][:8], self.old[s136.OLD_ENSURE - b.BASE:][:8])

    def test_page_tables(self):
        old, new = words(self.old, s136.SIZE_META, 6), words(self.new, s136.SIZE_META, 6)
        self.assertEqual(new[:3] + new[5:], old[:3] + (0x70010,))
        self.assertEqual(self.new[new[3] - b.BASE:][:28*15], self.old[old[3] - b.BASE:][:28*15])
        self.assertEqual(words(self.new, new[3] + 28*15, 7), (0x3f, 0xffff, 0xffff, 1, 0x1200, 0xffff, 0x2352))
        self.assertEqual(len({words(self.new, new[3] + 28*i, 7)[6] for i in range(16)}), 16)
        self.assertEqual(words(self.new, new[4], 15), words(self.old, old[4], 15))
        table = words(self.new, new[4] + 60, 1)[0]
        gate = words(self.old, old[4] + 12, 1)[0]
        a, g = self.new[table - b.BASE:][:s136.EVENT_LEN], self.old[gate - b.BASE:][:s136.EVENT_LEN]
        self.assertEqual({k//16 for k in range(s136.EVENT_LEN) if a[k] != g[k]}, set(s136.HANDLERS))
        for k in s136.HANDLERS:
            self.assertEqual(struct.unpack_from('<I', a, k*16 + 4)[0], self.symbols['nka_menu'])
        self.assertTrue(self.symbols['nka_menu'] & 1)

    def test_init_adds_the_label_then_runs_the_s137_init(self):
        ui = t6.SizePage.ui
        old_init = words(self.old, s136.SIZE_INIT_SLOT, 1)[0] & ~1
        for triple in ((2, 4, 0), (2, 5, 0), (1, 4, 0)):
            for req in (0, s136.MAGIC):
                ref, _ = ui(self, self.old, old_init, (0x1234,), triple=triple, req=req)
                c0 = t6.machine(self.new, 0)                 # slot buffer for the application label
                log, _ = self.ui_with_slot(triple, req)
                self.assertEqual(log, [('text', 'Apps: SNAKE.NKA', 0x3f, 0)] + ref)
                del c0

    CALLS = t6.SizePage.CALLS

    def ui_with_slot(self, triple, req):
        """SizePage.ui with a buffer behind text slot 0x3f as well."""
        original = t6.machine

        def machine(image, mode, request=5):
            c = original(image, mode, request)
            c.map(s136.TEXT_SLOT_TABLE, 0x1000)
            c.word(s136.TEXT_SLOT_TABLE + 0x3f*12 + 4, t6.RAM + 0x2100)
            return c
        t6.machine = machine
        try:
            return t6.SizePage.ui(self, self.new, self.where['init'], (0x1234,), triple=triple, req=req)
        finally:
            t6.machine = original

    # ---- loader -------------------------------------------------------------------------------

    def loader(self, files=None, setting=1, cre=5, sta=0):
        """Machine with recording fixtures for every firmware service the loader and the applications call."""
        c = t6.machine(self.new, 0)
        c.map(HEAP, 0x100000)
        u, log, state = c.u, [], dict(top=HEAP, files=dict(files or {}), position={}, written={}, live=set())

        def code(u, address, size, _):
            name = SERVICES.get(address)
            if not name:
                return
            r = [u.reg_read(UC_ARM_REG_R0 + i) for i in range(4)]
            result = 0
            if name == 'bzero':
                u.mem_write(r[0], bytes(r[1]))
            elif name == 'malloc':
                result = state['top']
                state['top'] += (r[0] + 0x3f) & ~0x1f
                u.mem_write(result, b'\xa5'*r[0])            # heap memory is not zero
                state['live'].add(result)
                log.append(('malloc', r[0]))
            elif name == 'free':
                state['live'].remove(r[0])
            elif name in ('cre', 'sta', 'del', 'exd'):
                log.append((name, bytes(u.mem_read(r[0], 0x38)) if name == 'cre' else r[0], r[1]))
                result = dict(cre=cre, sta=sta).get(name, 0)
            elif name == 'path':
                u.mem_write(r[0], struct.pack('<I', r[1]))
            elif name == 'open':
                path = bytes(u.mem_read(struct.unpack('<I', bytes(u.mem_read(r[0], 4)))[0], 40)).split(b'\0')[0].decode()
                log.append(('open', path, r[1]))
                if r[1] == 0 and path not in state['files']:
                    result = 0x0439008c
                else:
                    state['position'][r[0]] = (path, 0)
                    u.mem_write(r[0] + 8, struct.pack('<I', r[0]))          # handle = ctx address in this fixture
                    state['written'].setdefault(path, b'') if r[1] == 0x301 else None
                    result = FILE_OK
            elif name == 'read':
                path, at = state['position'][r[0]]
                data = state['files'][path][at:at + r[2]]
                u.mem_write(r[1], data)
                u.mem_write(r[3], struct.pack('<I', len(data)))
                state['position'][r[0]] = (path, at + len(data))
                result = FILE_OK
            elif name == 'write':
                path, _ = state['position'][r[0]]
                state['written'][path] += bytes(u.mem_read(r[1], r[2]))
                u.mem_write(r[3], struct.pack('<I', r[2]))
            elif name == 'close':
                state['position'].pop(r[0], None)
                result = FILE_OK
            elif name == 'setting':
                log.append(('setting', r[0]))
                result = setting
            elif name == 'cache':
                log.append(('cache', r[0], r[1]))
            u.reg_write(UC_ARM_REG_R0, result)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        u.hook_add(UC_HOOK_CODE, code)
        return c, log, state

    def run_file(self, data):
        c, log, state = self.loader({'A:\\SNAKE.NKA': data} if data is not None else {})
        path = HEAP + 0xf0000
        c.write(path, b'A:\\SNAKE.NKA\0')
        result = c.call(self.symbols['nka_run'] & ~1, (path,))
        self.assertFalse(state['live'], 'heap blocks left allocated')
        self.assertFalse(state['position'], 'file left open')
        return result, log, state

    def test_loader_runs_hello(self):
        result, log, state = self.run_file(self.hello)
        self.assertEqual(result, 0x600d)
        out = state['written']['A:\\WDHELLO.BIN']
        self.assertEqual(out[:12], b'HELO\x01' + bytes(7))                   # api version 1, bss word zero
        self.assertEqual(out[12:44].rstrip(b'\0'), b'relocated pointer ok')
        self.assertEqual(out[44:48], bytes(4))
        size = struct.unpack_from('<2I', self.hello, 8)
        self.assertIn(('malloc', sum(size)), log)
        image = [x for x in log if x[0] == 'cache'][-1]                      # whole image leaves the cache before the call
        self.assertEqual(image[2], sum(size))

    def test_loader_refuses_bad_files(self):
        header = struct.calcsize(nka.HEADER)
        broken = bytearray(self.hello)
        broken[header + 8] ^= 1
        magic = bytearray(self.hello)
        magic[0] ^= 1
        huge = bytearray(self.hello)
        struct.pack_into('<I', huge, 8, 0x80004)
        reloc = bytearray(self.hello)
        image = len(self.hello) - header
        struct.pack_into('<I', reloc, len(reloc) - 4, image)                 # relocation site outside the image
        struct.pack_into('<H', reloc, 0x22, binascii.crc_hqx(bytes(reloc[header:]), 0))
        for data, expected in ((None, -10), (self.hello[:20], -11), (bytes(magic), -12), (bytes(huge), -12),
                               (self.hello[:header + 40], -13), (bytes(broken), -14), (bytes(reloc), -15)):
            result, log, state = self.run_file(data)
            self.assertEqual(result - (1 << 32) if result >> 31 else result, expected)
            self.assertEqual(state['written'], {})

    def test_menu_handler(self):
        state_at = s138.STATE
        c, log, _ = self.loader(setting=0)
        c.write(state_at, bytes(16))
        self.assertEqual(c.call(self.symbols['nka_menu'] & ~1, ()), 0)
        self.assertEqual(log, [('setting', 0x158e)])                         # photo mode: nothing
        self.assertEqual(bytes(c.u.mem_read(state_at, 16)), bytes(16))

        c, log, _ = self.loader(setting=1)
        c.write(state_at, b'\x55'*16)                                        # RAM after power-on
        self.assertEqual(c.call(self.symbols['nka_menu'] & ~1, ()), 0)
        cre = [x for x in log if x[0] == 'cre']
        self.assertEqual(len(cre), 1)
        ctsk = struct.unpack('<14I', cre[0][1])
        self.assertEqual((ctsk[1], ctsk[3], ctsk[4]), (0x41, 0x26, 0x4000))
        self.assertTrue(ctsk[2] & 1 and self.where['loader'] <= ctsk[2] < self.where['text'])
        self.assertEqual(cre[0][1][0x30:], b'NKAAPP\0\0')
        self.assertIn(('sta', 5, 0), log)
        self.assertEqual(struct.unpack('<2I', bytes(c.u.mem_read(state_at, 8))), (0x314e5552, 0))
        self.assertEqual(c.call(self.symbols['nka_menu'] & ~1, ()), 0)       # second choice: stop request only
        self.assertEqual(len([x for x in log if x[0] == 'cre']), 1)
        self.assertEqual(struct.unpack('<2I', bytes(c.u.mem_read(state_at, 8))), (0x314e5552, 1))

        for cre_result, sta_result in ((0xffbb0000, 0), (5, 0xfffffff0)):    # kernel refusals clear the run flag
            c, log, _ = self.loader(setting=1, cre=cre_result, sta=sta_result)
            c.write(state_at, bytes(16))
            c.call(self.symbols['nka_menu'] & ~1, ())
            self.assertEqual(struct.unpack('<I', bytes(c.u.mem_read(state_at, 4)))[0], 0)
            self.assertEqual(('del', 5, 0) in [(x[0], x[1], 0) for x in log if x[0] == 'del'], sta_result != 0)

    def test_snake_application(self):
        """SNAKE.NKA loads through the loader fixture and leaves at once when the overlay is not recognised."""
        snake, info = nka.build_app('snake')
        self.assertEqual(struct.unpack_from('<IHH', snake), (nka.MAGIC, struct.calcsize(nka.HEADER), 1))
        c, log, state = self.loader({'A:\\SNAKE.NKA': snake})
        c.word(s138.STATE + 4, 1)                                            # stop request: skip the wait for MENU
        c.map(0xc2556000, 0x1000)
        c.map(0x20144000, 0x4000)                                            # LCD controller reads as zero: overlay off
        dly = []
        c.u.hook_add(UC_HOOK_CODE, lambda u, a, n, _: (dly.append(u.reg_read(UC_ARM_REG_R0)),
                                                       u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))),
                     begin=0x10036094, end=0x10036094)
        path = HEAP + 0xf0000
        c.write(path, b'A:\\SNAKE.NKA\0')
        result = c.call(self.symbols['nka_run'] & ~1, (path,))
        self.assertEqual(result, 0xfffffffe)                                 # -2: overlay state not recognised
        self.assertEqual(set(dly), {33})
        self.assertFalse(state['live'])


if __name__ == '__main__':
    unittest.main()
