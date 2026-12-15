# SPDX-License-Identifier: GPL-2.0-or-later
"""S110 ЭМ-5a: virtual PTP/FEE session wrapper.

Runs emulator/ptp_virtual_session.py (a full QEMU boot of S70R) and checks
the captured evidence:
  - FEE1 wire params from the LIVE firmware: [OK, 'S70R' magic, gate, 0, 0]
  - movie-gate value is photo (0) at boot, read the same way the wrappers do
  - whitelist checker: EG range passes, 0x2016c010 refused
  - sub-command lookup: F02D found, FD01 refused
  - FEE2/FEE0: either an ERR_GATE response was captured, or the honest
    'no_response (service race)' status with gate_response_uncaptured set
    (never a silent pass).
  - No guest abort is tolerated. The former 0x1041998c abort was an
    incorrectly encoded Thumb return instruction in the virtual sender.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'reports/ptp-virtual-session-test.json'


class PtpVirtualSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if REPORT.exists():
            REPORT.unlink()
        cls.code = subprocess.call(
            [sys.executable, str(ROOT / 'emulator/ptp_virtual_session.py'),
             '--output', str(REPORT)],
            stdout=subprocess.DEVNULL, cwd=str(ROOT / 'emulator'))
        cls.report = json.loads(REPORT.read_text(encoding='utf8'))

    def test_virtual_sender_return(self):
        self.assertEqual(self.report['stub_readback'], '00207047')
        self.assertEqual(self.report['guest_faults']['exceptions'], [])

    def test_probe_passed(self):
        self.assertTrue(self.report['passed'], json.dumps(
            {k: self.report.get(k) for k in ('outcome', 'error', 'guest_faults', 'unverified_build')}, ensure_ascii=False))
        self.assertEqual(self.code, 0)

    def test_fee1_wire_params_captured(self):
        fee1 = self.report['FEE1']
        self.assertTrue(fee1['ok'], fee1)
        self.assertEqual(fee1['params'][:3], ['0x2001', '0x53373052', '0x0'])
        self.assertIn(fee1['status'],
                      ('completed', 'responded_then_blocked'))

    def test_gate_value_photo_at_boot(self):
        self.assertEqual(self.report['gate_value'], 0)

    def test_range_checker(self):
        rc = self.report['range_checker']
        self.assertEqual(rc['eg_pass'], 1)
        self.assertEqual(rc['block2016_refused'], 0)

    def test_lookup(self):
        lk = self.report['lookup']
        self.assertTrue(lk['f02d_found'])
        self.assertTrue(lk['fd01_refused'])

    def test_gated_commands_honest_status(self):
        for key in ('FEE2', 'FEE0_begin'):
            entry = self.report[key]
            if entry.get('params'):
                self.assertTrue(entry.get('ok'), entry)
            else:
                self.assertTrue(entry.get('gate_response_uncaptured'), entry)
                self.assertIn('service race', entry['status'])


if __name__ == '__main__':
    unittest.main()
