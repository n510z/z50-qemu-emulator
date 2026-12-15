# SPDX-License-Identifier: GPL-2.0-or-later
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from live_camera import DeviceCounts, status_text


class LiveStatusTests(unittest.TestCase):
    def test_count_once_even_when_line_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'devices.log'
            counts = DeviceCounts()
            path.write_bytes(b'Z50_FRAME_DMA n=1\r\nZ50_H264_')
            counts.update(path)
            self.assertEqual((counts.dma, counts.h264), (1, 0))
            with path.open('ab') as f:
                f.write(b'ENCODE seq=2\n')
            counts.update(path)
            counts.update(path)
            self.assertEqual((counts.dma, counts.h264), (1, 1))
            with path.open('ab') as f:
                f.write(b'Z50_H264_ENCODE frame=30 size=1920x1080\n')
            counts.update(path)
            self.assertEqual(counts.h264, 31)
            with path.open('ab') as f:
                f.write(b'Z50_H264_STOP frames=42 bank=0\n')
            counts.update(path)
            self.assertEqual(counts.h264, 42)
            with path.open('ab') as f:
                f.write(b'Z50_H264_STREAM setup=0x02003003\n')
            counts.update(path)
            self.assertEqual(counts.h264, 0)
            path.write_bytes(b'')
            counts.update(path)
            self.assertEqual((counts.dma, counts.h264), (0, 0))

    def test_geometry_is_not_sensor_mode(self):
        remote = Mock()
        words = {0xc18c05f9: 9, 0xc18db25c: 2, 0xc18c0658: 1,
                 0xc182c8dc: 0, 0xc24dfb0c: 0x02000000,
                 0xc18e70c0: 0, 0xc18e70c4: 0x800, 0xc18c0609: 0}
        remote.memory.side_effect = lambda addr, n: words[addr].to_bytes(n, 'little')
        lcd = dict(live_size='0x1e002d0', live_on='0x1', osd_on='0x1')
        status = status_text(remote, 4, lcd, DeviceCounts())
        self.assertIn('LCD 720x480', status)
        self.assertNotIn('OG', status)
        self.assertIn('S15 9 Cap 2 Ready 1 Lock 0', status)
        self.assertIn('Err 02000000', status)
        self.assertIn('SD 800 Prep 0', status)
        words.update({0xc18e70c0: 1, 0xc18e70c4: 0, 0xc18c0609: 1})
        lcd['live_on'] = '0x0'
        words[0xc24dfb0c] = 0
        status = status_text(remote, 4, lcd, DeviceCounts())
        self.assertIn('LCD off', status)
        self.assertIn('SD OK Prep 1', status)
        self.assertNotIn('Err', status)


if __name__ == '__main__':
    unittest.main()
