# SPDX-License-Identifier: GPL-2.0-or-later
"""S154: keys, dials and touch in a live QEMU boot, by the paths proven on a camera.

Drives camera_console.py (one boot) with the S154 commands from z50_input.py:
  key menu / press up..release   family-2 handler copies the frame into the key store
  turn main 1 / turn sub -1      dial delta in word 4 / word 5, then the idle frame
  tap 360 240                    service publisher + log: log count grows by 2
  lcd                            the LCD controller is still unprogrammed (display gate)
Pass = the firmware's own key store and touch log change exactly as on the camera.
Whether a UI reacts is NOT checked: the UI/display never starts in QEMU yet.
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'reports/camera-input-s154.json'
SCRIPT = ['state', 'key menu', 'press up', 'release', 'turn main 1', 'turn sub -1',
          'tap 360 240', 'state', 'lcd']
IDLE = ['0x200', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x0', '0x3', '0x10000', '0x0', '0x0']


class CameraInput(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        args = [sys.executable, str(ROOT / 'emulator/camera_console.py'), '--output', str(REPORT)]
        for line in SCRIPT:
            args += ['--script', line]
        env = dict(os.environ)
        # this VM: the .toolchain/msys64 junction is empty; QEMU DLLs come from C:\msys64 (appended)
        env['PATH'] = env['PATH'] + os.pathsep + r'C:\msys64\mingw64\bin'
        cls.code = subprocess.call(args, stdout=subprocess.DEVNULL, cwd=str(ROOT / 'emulator'), env=env)
        if cls.code:
            raise RuntimeError(f'camera_console failed with status {cls.code}; refusing a stale report')
        cls.report = json.loads(REPORT.read_text(encoding='utf8'))
        cls.cmd = {}
        for c in cls.report['commands']:
            cls.cmd.setdefault(c['command'], c)          # first occurrence

    def test_passed(self):
        self.assertTrue(self.report['passed'], json.dumps(self.report['commands'], ensure_ascii=False)[:2000])

    def test_menu_key_reaches_key_store(self):
        c = self.cmd['key menu']
        self.assertTrue(c['pressed']['copied'], c)
        self.assertEqual(c['pressed']['key_store'][1], '0x8000')
        self.assertEqual(c['released']['key_store'], IDLE)

    def test_hold_and_release(self):
        self.assertEqual(self.cmd['press up']['key_store'][0], '0x220')
        self.assertEqual(self.cmd['release']['key_store'], IDLE)

    def test_dials(self):
        main, sub = self.cmd['turn main 1'], self.cmd['turn sub -1']
        self.assertTrue(main['copied'] and main['released'], main)
        self.assertEqual(main['sent'][4], '0x1')
        self.assertEqual(sub['sent'][5], '0xffffffff')
        self.assertTrue(sub['copied'] and sub['released'], sub)

    def test_touch_logged(self):
        before = self.cmd['state']['touch_log_count']
        tap = self.cmd['tap 360 240']
        self.assertEqual(tap['panel'], [720, 480])
        self.assertEqual(tap['log_count'], before + 2, tap)

    def test_display_gate_documented(self):
        registers = {k: v for k, v in self.cmd['lcd'].items() if k != 'command'}
        self.assertEqual(set(registers.values()), {'0x0'}, registers)


if __name__ == '__main__':
    unittest.main(verbosity=2)
