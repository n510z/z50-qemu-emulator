# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay storage and lens evidence without accessing WPD or physical media."""
import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/z50_usb'))
from s181_storage import storage
from s181_lens70 import SLOTS, read_reply


def load(name):
    return json.loads((ROOT / 'hardware-evidence/camera' / (name + '.json')).read_text(encoding='utf8'))


class StorageAndLens(unittest.TestCase):
    def test_storage_change(self):
        prior = bytes.fromhex(load('s180-identify')['storage_data'])
        current = load('s181-storage')['storage']
        calls = []

        class Replay:
            ids = prior

            def read(self, command, args=()):
                calls.append((command, args))
                if command == 0x1004:
                    return self.ids, (0x2001, ())
                return struct.pack('<HHHQQI', 4, 3, 2, 63831015424, 60770484224, 8429), (0x2001, ())

        device = Replay()
        self.assertEqual(storage(device), [{'id': '0x10000'}])
        self.assertEqual(calls, [(0x1004, ())])
        device.ids = struct.pack('<II', 1, 0x10001)
        self.assertEqual(storage(device), current)
        self.assertEqual(calls[-1], (0x1005, (0x10001,)))
        device.ids = b'\x01\0\0\0'
        with self.assertRaises(ValueError):
            storage(device)

    def test_lens_response_retry(self):
        slots = load('s181-lens70-six')['slots']
        invalid = bytes.fromhex(load('s181-lens70')['slots']['7028']['reply'])
        self.assertNotEqual(sum(invalid) % 256, 0)
        self.assertEqual(set(slots), set(SLOTS))
        for key, row in slots.items():
            table = int(row['table'], 16)
            start = int(row['address'], 16)
            valid = bytes.fromhex(row['reply'])

            class Replay:
                attempts = 0

                def words(self, address):
                    if address == table:
                        return bytes.fromhex(row['entry'])
                    if address == start:
                        self.attempts += 1
                    raw = valid if self.attempts > 1 else invalid if key == '7028' else bytes(len(valid))
                    offset = address - start
                    return raw[offset:offset + 16].ljust(16, b'\0')

            response = read_reply(Replay(), key)
            self.assertEqual(response['attempts'], 2)
            self.assertEqual(response['reply'], row['reply'])


if __name__ == '__main__':
    unittest.main()
