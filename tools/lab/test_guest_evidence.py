# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression: a guest Data abort must not become a clean emulator outcome."""
import tempfile
import unittest
from pathlib import Path
from guest_evidence import decode_uart, parse_exceptions, guest_fault_evidence

UART = '''**** !! exception !! ****
 excpno [1] = Data abort.
 task       : [PREPRO]
   R[14](LR)=10127701, R[15](PC)=100C6F4E
      C[6] DFAR =00000004, IFAR =00000000
'''


class GuestEvidenceTests(unittest.TestCase):
    def test_native_exception_identifies_failure(self):
        item, = parse_exceptions(UART)
        self.assertEqual((item['task'], item['type'], item['pc'], item['dfar']),
                         ('PREPRO', 'Data abort.', '0x100c6f4e', '0x00000004'))

    def test_interleaved_character_trace(self):
        log = ''.join(f'{c}Z50_MMIO W 0x2c090004 size=2 value=0x{ord(c):08x} pc=0x100553e8\n'
                      for c in UART)
        log += 'Z50_NOR_PROGRAM first=0x0000\n'
        self.assertEqual(parse_exceptions(decode_uart(log))[0]['pc'], '0x100c6f4e')

    def test_dedicated_uart_and_historical_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / 'devices.log').write_text(UART)
            self.assertEqual(len(guest_fault_evidence(path)['exceptions']), 1)
            (path / 'uart.log').write_text('')
            self.assertEqual(guest_fault_evidence(path)['exceptions'], [])

    def test_partial_header_remains_failure(self):
        self.assertEqual(len(parse_exceptions('**** !! exception !! ****\n')), 1)
        self.assertEqual(parse_exceptions('No exception marker in this log'), [])


if __name__ == '__main__':
    unittest.main()
