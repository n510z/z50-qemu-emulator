"""Offline transfer-integrity checks; no camera, COM session or firmware emulation."""
import hashlib
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'z50_usb'))
import z122_session as session


class FakeCamera:
    def __init__(self, size, failure=None, chunk_limit=None):
        self.size, self.failure, self.chunk_limit = size, failure, chunk_limit
        self.calls = []

    def read(self, operation, args):
        self.calls.append((operation, args))
        if operation == 0x1008:
            name = 'DSC_9999.MOV\0'.encode('utf-16-le')
            info = bytearray(53)
            struct.pack_into('<I', info, 8, self.size)
            info[52] = len(name) // 2
            return bytes(info) + name, (0x2001,)
        assert operation == 0x101b
        _, offset, wanted = args
        if offset and self.failure:
            if self.failure == 'exception':
                raise TimeoutError('simulated interruption')
            if self.failure == 'empty':
                return b'', (0x2001,)
            return b'', (0x2002,)
        n = min(wanted, self.chunk_limit or wanted)
        return b'x' * n, (0x2001,)


class TransferIntegrity(unittest.TestCase):
    def test_larger_than_old_limit_is_complete_and_hashed(self):
        size = 110_000_000 + 97
        with tempfile.TemporaryDirectory() as d:
            camera = FakeCamera(size)
            result = session.fetch(camera, 7, Path(d))
            self.assertTrue(result['complete'], result)
            self.assertEqual(result['fetched'], size)
            self.assertEqual(Path(result['path']).stat().st_size, size)
            with Path(result['path']).open('rb') as source:
                self.assertEqual(hashlib.file_digest(source, 'sha256').hexdigest(), result['sha256'])
            self.assertFalse(Path(result['path'] + '.partial').exists())
            self.assertEqual(camera.calls[-1][1][1] + camera.calls[-1][1][2], size)

    def test_short_nonempty_chunks_continue_from_actual_offset(self):
        with tempfile.TemporaryDirectory() as d:
            camera = FakeCamera(25, chunk_limit=7)
            result = session.fetch(camera, 7, Path(d))
            self.assertTrue(result['complete'])
            self.assertEqual([args[1] for op, args in camera.calls if op == 0x101b], [0, 7, 14, 21])
            self.assertEqual(Path(result['path']).read_bytes(), b'x' * 25)

    def test_interruption_preserves_partial_never_movie(self):
        for failure in ('exception', 'empty', 'response'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as d:
                camera = FakeCamera(25, failure=failure, chunk_limit=7)
                result = session.fetch(camera, 7, Path(d))
                self.assertFalse(result['complete'])
                self.assertEqual(result['fetched'], 7)
                self.assertEqual(Path(result['path']).read_bytes(), b'x' * 7)
                self.assertTrue(result['path'].endswith('.partial'))
                self.assertFalse((Path(d) / 'DSC_9999.MOV').exists())

    def test_existing_files_are_never_overwritten(self):
        for name in ('DSC_9999.MOV', 'DSC_9999.MOV.partial'):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                target = Path(d) / name
                target.write_bytes(b'keep')
                camera = FakeCamera(25)
                result = session.fetch(camera, 7, Path(d))
                self.assertFalse(result['complete'])
                self.assertEqual(target.read_bytes(), b'keep')
                self.assertEqual(len(camera.calls), 1)

    def test_unknown_or_empty_object_size_is_rejected(self):
        for size in (0, 0xffffffff):
            with self.subTest(size=size), tempfile.TemporaryDirectory() as d:
                result = session.fetch(FakeCamera(size), 7, Path(d))
                self.assertFalse(result['complete'])
                self.assertEqual(list(Path(d).iterdir()), [])

    def test_failed_parameter_read_is_not_reported_as_zero_hits(self):
        with tempfile.TemporaryDirectory() as d, patch.object(session.prm, 'read', side_effect=TimeoutError('test')), patch('sys.stdout', new=io.StringIO()):
            report = {}
            session.log_prm(None, Path(d), report, 'before_disarm')
            state = report['steps'][-1][2]
            self.assertIn('read_error', state)
            self.assertNotIn('hit_t1', state)

    def test_disarm_does_not_clear_counter_offsets(self):
        writes = []
        with patch.object(session.prm, 'fee5', side_effect=lambda client, address, value: writes.append((address, value))), \
             patch.object(session.prm.Path, 'read_bytes', return_value=b''), \
             patch.object(session.prm, 'region', return_value=bytes(32)):
            session.prm.disarm(None, Path('unused-fixture'))
        self.assertEqual(writes[0], (session.prm.P, 0))
        self.assertEqual([address for address, _ in writes[1:]],
                         list(range(session.prm.ISP_ROW5_RAM, session.prm.ISP_ROW5_RAM + 32, 4)))

    def test_parameter_reader_uses_declared_counter_offsets(self):
        header = bytearray(0x44)
        counters = {name: offset for name, offset in session.prm.OFF.items() if name.startswith('hit_')}
        for i, (name, offset) in enumerate(counters.items(), 1):
            struct.pack_into('<I', header, offset, i * 17)
        class Memory:
            def ram(self, address, length):
                return bytes(header) if address == session.prm.P else bytes(32)
        state = session.prm.read(Memory())
        for i, name in enumerate(counters, 1):
            self.assertEqual(state[name], i * 17)


if __name__ == '__main__':
    unittest.main()
