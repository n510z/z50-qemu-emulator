# SPDX-License-Identifier: GPL-3.0-or-later
"""S116 Я4 unit 1: the captured 24-mode sensor table inside the C model.

The blob is camera evidence (hardware-evidence/camera/s112-sensor-blob,
24 x 0x50-byte records; halfword 28 = width, halfword 12 = height, validated
against the S22 table). Loading it must be observability-only: the decoded
ch8 window keeps its own value and the cross-check just names the matching
mode (or reports no match). No geometry is fabricated from the table.
"""
import ctypes
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tools'), str(ROOT/'emulator')]
from blind_check_lab import load_c_models_lib  # noqa: E402

BLOB = ROOT/'hardware-evidence/camera/s112-sensor-blob/sensor_modes_24.bin'
# (first_row, rows) -> first mode whose height equals rows (S22 table).
# Decimated photo LV (106, 1132) intentionally has NO mode-height match:
# the transmitted window is 1/3 of the 3728-line mode record.
KNOWN = {(308, 3174): 13, (32, 3728): 1,
         (308, 1058): 15, (0, 1242): 19}
NO_MATCH = [(106, 1132), (0, 1111)]


def packet(first_row, rows):
    body = bytearray(21)
    struct.pack_into('<HH', body, 10, first_row, rows)
    return b'\x81\x00\x00' + bytes(body)


def send(m, lib, pkt):
    arr = (ctypes.c_uint8 * len(pkt))(*pkt)
    lib.z50_v6_send_sensor_packet(m, arr, len(pkt))


class SensorBlobModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        if not BLOB.exists():
            raise unittest.SkipTest('camera blob not captured yet')

    def fresh(self, load=True):
        m = self.lib.z50_v6_alloc()
        if load:
            self.assertEqual(self.lib.z50_v6_load_sensor_blob(m, str(BLOB).encode()), 1)
        return m

    def test_window_crosscheck_names_modes_and_alters_nothing(self):
        for (first_row, rows), mode in KNOWN.items():
            m = self.fresh()
            try:
                send(m, self.lib, packet(first_row, rows))
                self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_rows'), rows)
                self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_y0'), first_row)
                self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_blob_match'), mode,
                                 (first_row, rows))
            finally:
                self.lib.z50_v6_free(m)

    def test_window_without_matching_mode_reports_none(self):
        for first_row, rows in NO_MATCH:
            m = self.fresh()
            try:
                send(m, self.lib, packet(first_row, rows))
                self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_rows'), rows)
                self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_blob_match'), 0xffffffff,
                                 (first_row, rows))
            finally:
                self.lib.z50_v6_free(m)

    def test_unloaded_blob_reports_no_match_and_keeps_windows(self):
        m = self.fresh(load=False)
        try:
            send(m, self.lib, packet(308, 3174))
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_blob_loaded'), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_rows'), 3174)
        finally:
            self.lib.z50_v6_free(m)

    def test_short_file_is_rejected(self):
        m = self.lib.z50_v6_alloc()
        try:
            self.assertEqual(self.lib.z50_v6_load_sensor_blob(
                m, str(BLOB.parent/'sensor_pointers.bin').encode()), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_blob_loaded'), 0)
        finally:
            self.lib.z50_v6_free(m)


if __name__ == '__main__':
    unittest.main()
