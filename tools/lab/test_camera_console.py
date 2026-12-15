# SPDX-License-Identifier: GPL-2.0-or-later
"""S110 ЭМ-3: virtual camera console wrapper.

Boots the stock lab firmware once and drives it through camera_console.py:
  - native setting read (movie-mode gate id 0x158e)
  - main/sub dial detents through the ORIGINAL control-report submit
    (0x101acb5a) with a zeroed 48-byte report
  - control-manager event flags readable after each submit
All interactions are real firmware calls; nothing is written into guest
variables. Detent offsets (+0x10/+0x14) stay marked as a hypothesis in the
report until a setting change is observed on some mode.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'reports/camera-console-test.json'


class CameraConsole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if REPORT.exists():
            REPORT.unlink()
        # Session.make_output gives every run a fresh directory, preserving old
        # evidence. No external Unix rm command is needed on Windows.
        code = subprocess.call(
            [sys.executable, str(ROOT / 'emulator/camera_console.py'),
             '--script', 'read 0x158e',
             '--script', 'dial_main 1',
             '--script', 'dial_main -1',
             '--script', 'dial_sub 2',
             '--script', 'flags',
             '--output', str(REPORT)],
            stdout=subprocess.DEVNULL, cwd=str(ROOT / 'emulator'))
        cls.code = code
        cls.report = json.loads(REPORT.read_text(encoding='utf8'))

    def by_command(self, prefix):
        return next(c for c in self.report['commands'] if c['command'].startswith(prefix))

    def test_console_passed(self):
        self.assertTrue(self.report['passed'], json.dumps(
            {k: self.report.get(k) for k in ('outcome', 'error')}, ensure_ascii=False))

    def test_setting_read_native(self):
        cmd = self.by_command('read 0x158e')
        self.assertIn('value', cmd)
        self.assertIsInstance(cmd['value'], int)

    def test_dial_submit_accepted(self):
        for prefix in ('dial_main', 'dial_sub'):
            cmd = self.by_command(prefix)
            self.assertEqual(cmd['submit_ret'], 0, cmd)
            self.assertIn('event_flags', cmd)
            self.assertIn('hypothesis', cmd)

    def test_manager_flags_readable(self):
        cmd = self.by_command('flags')
        self.assertTrue(cmd.get('mgr', '').startswith('0x'))
        self.assertTrue(cmd.get('event_flags', '').startswith('0x'))


if __name__ == '__main__':
    unittest.main()
