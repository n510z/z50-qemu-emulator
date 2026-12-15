# SPDX-License-Identifier: GPL-2.0-or-later
"""C2.60 motion detector MMIO on the built board, with virtual time."""
import os
import subprocess
import unittest
import threading

from run_evidence import QEMU


class MvdTests(unittest.TestCase):
    def test_stages_ack_and_reset(self):
        commands = []
        expected = []

        def write(off, value):
            commands.append(f'writel {0x20201000+off:#x} {value:#x}')

        def check(off, value):
            commands.append(f'readl {0x20201000+off:#x}')
            expected.append((len(commands)-1, value))

        check(0x2c, 0)
        write(0x5c, 0xc255cd90)
        check(0x5c, 0xc255cd90)
        write(4, 1)
        commands.append('clock_step 999999')
        check(0x2c, 0)
        commands.append('clock_step 1')
        check(0x2c, 4)
        write(0x2c, 2)
        check(0x2c, 4)
        write(0x2c, 4)
        check(0x2c, 0)
        write(0x14, 1)
        commands.append('clock_step 1000000')
        check(0x2c, 0x13b)
        write(0x2c, 3)
        check(0x2c, 0x138)
        write(4, 1)
        write(0, 1)
        write(0, 0)
        commands.append('clock_step 2000000')
        check(0x2c, 0)
        check(0x5c, 0)
        env = {k: v for k, v in os.environ.items() if not k.startswith('Z50_')}
        env.update(Z50_MVD_MODEL='1', Z50_MMIO_QUIET='1')
        with subprocess.Popen([str(QEMU), '-M', 'nikon-z50-display', '-accel', 'qtest',
                '-display', 'none', '-qtest', 'stdio', '-nodefaults', '-chardev', 'null,id=z50uart'],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env) as proc:
            timer = threading.Timer(30, proc.kill)
            timer.start()
            try:
                lines = []
                for command in commands:
                    proc.stdin.write((command + '\n').encode())
                    proc.stdin.flush()
                    line = proc.stdout.readline().decode().strip()
                    self.assertTrue(line.startswith('OK'), (command, line))
                    lines.append(line)
            finally:
                timer.cancel()
                proc.kill()
        for index, value in expected:
            self.assertEqual(int(lines[index].split()[1], 0), value, commands[:index+1])


if __name__ == '__main__':
    unittest.main()
