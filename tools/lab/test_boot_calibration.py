# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare passive boot diagnostics to the unmodified ARM version checker."""
import json
import struct
import unittest
import tempfile
import hashlib
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_LR, UC_ARM_REG_PC
from boot_health import calibration_status, milestones, snapshot, nor_inputs

ROOT = Path(__file__).resolve().parents[1]


class CalibrationVersion(unittest.TestCase):
    def test_native_version_errors_and_camera_bytes(self):
        firmware = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
        camera = json.loads((ROOT / 'hardware-evidence/camera/s160-calibration-version.json').read_text())
        captured = bytes.fromhex(camera['0xc97e0000'])[0x14:0x16]
        self.assertEqual(captured, bytes.fromhex('0239'))
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.mem_map(0x10120000, 0x1000)
        u.mem_write(0x10120000, firmware[0x100000:0x101000])
        u.mem_map(0xc18fa000, 0x1000)
        u.mem_map(0xc97e0000, 0x1000)
        u.mem_map(0x10000000, 0x1000)
        u.mem_write(0xc18faf48, struct.pack('<I', 0xc9700000))
        for raw, error in ((b'\0\0',0x400), (b'\0\x8f',0x400),
                           (b'\0\x90',0x200), (captured,0),
                           (b'\x02\x4f',0x200), (b'\xff\xff',0x200)):
            with self.subTest(raw=raw.hex()):
                u.mem_write(0xc97e0014,raw)
                u.reg_write(UC_ARM_REG_LR,0x10000101)
                u.emu_start(0x1012060d,0x10000100,count=50)
                self.assertEqual(u.reg_read(UC_ARM_REG_PC),0x10000100)
                self.assertEqual(u.reg_read(UC_ARM_REG_R0),error)
                result=calibration_status(raw)
                self.assertEqual(result['predicted_native_error'],error)
                self.assertFalse(result['full_calibration_verified'])

    def test_missing_or_zero_version_does_not_pass(self):
        self.assertFalse(milestones({})['calibration_version_accepted'])
        self.assertFalse(milestones({'calibration':calibration_status(b'\0\0')})['calibration_version_accepted'])
        with self.assertRaises(ValueError):
            calibration_status(b'')

    def test_snapshot_follows_relocated_buffer(self):
        reads = []
        def memory(address, size):
            reads.append(address)
            if address == 0xc18faf48:
                return struct.pack('<I', 0xcaf7ed80)
            if address == 0xcb05ed94:
                return bytes.fromhex('0239')
            return bytes(size)
        session = SimpleNamespace(remote=SimpleNamespace(memory=memory))
        with patch('boot_health.z50_input.power_state', return_value=(2,1,0)), \
             patch('boot_health.z50_input.lcd', return_value={}):
            state = snapshot(session)
        self.assertTrue(state['calibration']['version_accepted'])
        self.assertIn(0xcb05ed94, reads)
        self.assertNotIn(0xc97e0014, reads)

    def test_nor_manifest_rejects_corrupted_input(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = b'camera data'
            image = root / 'part.bin'
            image.write_bytes(data)
            manifest = root / 'nor-partitions.json'
            manifest.write_text(json.dumps(dict(partitions=[dict(
                file=image.name,base='0x13e80000',size=hex(len(data)),
                sha256=hashlib.sha256(data).hexdigest())])))
            env, evidence = nor_inputs(manifest)
            self.assertEqual(env['Z50_NOR_FLASH'],'1')
            self.assertEqual(evidence['partitions'][0]['bytes'],len(data))
            image.write_bytes(b'wrong bytes')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):
                nor_inputs(manifest)


if __name__ == '__main__':
    unittest.main()
