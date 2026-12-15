# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate the on-disk FAT32 layout without allocating a 4 GiB test file."""
import io
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import create_sd


class CardLayoutTests(unittest.TestCase):
    def layout(self, **options):
        disk = io.BytesIO()
        with patch.object(Path, 'open') as opener, patch.object(Path, 'mkdir'):
            opener.return_value.__enter__.return_value = disk
            result = create_sd.create('sample.img', 4096, **options)
            opener.assert_called_once_with('xb')
        raw = disk.getvalue()
        boot = result['partition_lba'] * 512
        self.assertEqual(raw[boot:boot+512], raw[boot+3072:boot+3584])
        size, spc, reserved, fats = struct.unpack_from('<HBHB', raw, boot+11)
        fat, = struct.unpack_from('<I', raw, boot+36)
        self.assertEqual((size, fats), (512, 2))
        self.assertEqual(fat, result['fat_sectors'])
        first = boot + size * reserved
        self.assertEqual(raw[first:first+512], raw[first+size*fat:first+size*fat+512])
        root = first + fats * fat * size
        self.assertEqual(raw[root:root+12], b'Z50 LAB    \x08')
        count = (result['bytes'] - root) // (size * spc)
        self.assertEqual(result['clusters'], count)
        self.assertGreaterEqual(count, 65525)
        self.assertLessEqual((count+2)*4, fat*size)
        self.assertEqual(struct.unpack_from('<II', raw, boot+512+488), (count-1, 3))
        return spc, fat, count

    def test_live_view_and_legacy(self):
        self.assertEqual(self.layout(cluster_kib=32), (64, 1024, 131007))
        self.assertEqual(self.layout()[0], 8)

    def test_invalid_layout_is_not_created(self):
        with patch.object(Path, 'open') as opener, patch.object(Path, 'mkdir'):
            for cluster in (3, 32, 64, 4.0):
                with self.assertRaises(ValueError):
                    create_sd.create('sample.img', 512, cluster_kib=cluster)
            opener.assert_not_called()


if __name__ == '__main__':
    unittest.main()
