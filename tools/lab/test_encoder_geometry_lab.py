# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from pathlib import Path
import encoder_geometry_lab as lab
import build_z50 as b


class EncoderGeometry(unittest.TestCase):
    def test_native_height_dependency_without_encoding_claim(self):
        image=(b.ROOT/'firmware/extracted/z50-eg-stock.bin').read_bytes()
        a=lab.trace(image,3840,2160,29);c=lab.trace(image,3840,2560,29)
        self.assertEqual(len(a['mmio_writes']),89)
        self.assertEqual(len(a['mmio_writes']),len(c['mmio_writes']))
        changes=[(x,y) for x,y in zip(a['mmio_writes'],c['mmio_writes']) if x!=y]
        self.assertEqual([(x['address'],x['value'],y['value']) for x,y in changes],
                         [('0x24070e04',2160,2560),('0x24070c80',32400,38400)])
        self.assertEqual(c['native_level_macroblocks_per_second'],983040)
        self.assertFalse(c['recording_verified'])


if __name__=='__main__':unittest.main()
