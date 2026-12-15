# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay SPI3 MMIO through the compiled board, then run the C2.60 RX checker.

An isolated qtest master drives the host side. No guest boot or card required.
No firmware bytes are patched. Native service scheduling is a separate test.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_PC
from boot_z50 import resolve_image
from run_evidence import QEMU


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def check_rx(eg, data, *, history=False):
    """Run unmodified 1008da02 and 1008d9e0 in a private ARM fixture."""
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x1008d000, 8192)
    cpu.mem_write(0x1008d000, eg[0x6d000:0x6f000])
    cpu.mem_map(0xc18fa000, 4096)
    cpu.mem_map(0x80000000, 0x4000)
    cpu.mem_write(0x80000000, data)
    cpu.reg_write(UC_ARM_REG_SP, 0x80004000)
    cpu.reg_write(UC_ARM_REG_LR, 0x1008d001)
    cpu.reg_write(UC_ARM_REG_R0, len(data))
    cpu.reg_write(UC_ARM_REG_R1, 0x80000000)
    if history:
        cpu.reg_write(UC_ARM_REG_R0, 0x80000000)
    cpu.emu_start(0x1008e7b5 if history else 0x1008da03, 0x1008d000, count=100000)
    require(cpu.reg_read(UC_ARM_REG_PC) == 0x1008d000, 'validator did not return')
    return [cpu.reg_read(UC_ARM_REG_R0), cpu.mem_read(0xc18fafc6, 1)[0]]


def packet(body):
    return body + bytes([-sum(body) & 255])


def exercise(command, eg):
    def write(reg, value):
        command(f'writel {reg:#x} {value:#x}')

    def read(reg):
        return int(command(f'readl {reg:#x}'), 16)

    def edge():
        command('clock_step 1000000')
        require(read(0x0426f008) & 0x200, 'GPIO phase missing')
        write(0x0426f010, 0x200)
        require(not read(0x0426f008) & 0x200, 'GPIO W1C failed')

    spi = 0x2c0a0300
    write(0x0426f014, 0)
    write(0x0426f018, 0x200)
    write(0x0426f000, 0)
    write(0x0428231c, 1)
    write(0x0428221c, 1)
    edge()
    write(0x2c020000, 0x80000000)
    write(spi + 0x60, 0)
    write(spi + 0x10, 15 << 8)
    # C2.60 paired SPI2 descriptors as observed in s176-hot. Use private
    # qtest RAM and verify no clocks until a valid 16:00 enables streaming.
    write(0x2c0a0260, 0)
    for j, value in enumerate([0x87005207, 0x27180000, 0x80000080, 0x2c0a0200,
                               0x88005207, 0x26180000, 0x2c0a0204, 0x80400000]):
        write(0x2c020010 + j * 4, value)
    write(0x2c0a0264, 1)
    results = []
    samples = []
    motion = {}
    # All lengths are taken from C2.60 descriptors, not the C model.
    for seq, (cmd, sub, params) in enumerate([
        (0x1f, 0, b'\x01'), (0x10, 0, b''), (0x11, 0, b''),
        (0x12, 0, b''), (0x13, 0, b'\x01'), (0x15, 0, b''),
        (0x24, 0, b''), (0x24, 16, b''), (0x21, 0, b'\x01\x23\x45\x67'),
        (0x27, 0, b''), (0x20, 0, b''), (0x20, 1, b''),
        (0x50, 0, b'\x02'), (0x51, 0, b''), (0x25, 0, b''), (0x26, 0, b''),
        (0x16, 0, b'\x01'), (0x16, 0, b''),
        (0xa0, 2, bytes([192, 0])), (0x20, 0, b''),
        (0x70, 0, bytes([0, 100, 0, 0, 0])), (0x71, 0, b''),
        (0x78, 0, b''), (0x71, 0, b''), (0x20, 0, b''), (0xa3, 0, b'')
    ]):
        table = 0x11df2188 - 0x10020000
        desc = next(eg[i:i+24] for i in range(table, table+24*128, 24)
                    if eg[i:i+2] == bytes((cmd, sub)))
        n = int.from_bytes(desc[4:6], 'little')
        require(4 <= n <= 7426 and n % 2 == 0 and desc[4:6] == desc[6:8], desc.hex())
        count = n // 2 - 1
        h = packet(bytes([0x55, seq, 255 if cmd == 31 else 1, cmd, sub])
                   + count.to_bytes(2, 'little'))
        tx = packet((b'\x55' + params).ljust(n - 1, b'\0'))
        write(spi + 12, 0)
        write(spi + 0x3c, 1)
        for i in range(0, 8, 2):
            write(spi, int.from_bytes(h[i:i+2], 'little'))
        command('clock_step 100000')
        for _ in range(4):
            require(read(spi + 4) == 0, 'unexpected header MISO')
        write(spi + 0x3c, 0)
        edge()
        command(f'write 0x80000000 {n} 0x{tx.hex()}')
        command(f'memset 0x80004000 {n} 0xcc')
        for base, ca, cb, src, dst in [
            (0x2c020030, 0x89000000, 0x25180000, 0x80000000, spi),
            (0x2c020040, 0x8a000000, 0x26180000, spi + 4, 0x80004000)
        ]:
            write(base + 8, src)
            write(base + 12, dst)
            write(base + 4, cb)
            write(base, ca | count)
        write(spi + 12, 0x400)
        write(spi + 0x3c, 1)
        command('clock_step 100000')
        for base in [0x2c020030, 0x2c020040]:
            require(not read(base) & 0x80000000, 'DMA arm still set')
            cb = read(base + 4)
            require(cb >> 16 & 7 == 5, 'DMA status')
            write(base + 4, cb & ~0x1f0000)
        write(spi + 0x3c, 0)
        edge()
        rx = bytes.fromhex(command(f'read 0x80004000 {n}')[2:])
        result = check_rx(eg, rx)
        require(len(rx) == n and result == [1, 0], (cmd, sub, len(rx), result))
        if cmd == 0x16 and params:
            command('clock_step 1000000')
            command('clock_step 1000000')
            for j in range(3):
                frame = bytes.fromhex(command(f'read {0x80400000+j*42:#x} 42')[2:])
                require(frame[1] == j and check_rx(eg, frame, history=True) == [1, 0], frame.hex())
                samples.append(frame.hex())
        if cmd == 0x16 and not params:
            pointer = read(0x2c02002c)
            command('clock_step 2000000')
            require(pointer == read(0x2c02002c), 'history did not stop')
        if cmd == 0xa0:
            motion['iris_requested'] = params[0]
        if cmd == 0x20 and 'iris_requested' in motion:
            iris = int.from_bytes(rx[197:199], 'little')
            if 'iris_moving' not in motion:
                require(rx[203] & 0x18 == 0x18 and 0 < iris < 192, (rx[203], iris))
                motion['iris_moving'] = iris
            else:
                require(rx[203] & 0x1a == 0 and iris == 192, (rx[203], iris))
                motion['iris_final'] = iris
        if cmd == 0x71:
            pos = int.from_bytes(rx[2:6], 'little', signed=True)
            if 'focus_moving' not in motion:
                require(rx[1] == 2 and 0 < pos < 100, (rx[1], pos))
                motion['focus_moving'] = pos
            else:
                require(rx[1] == 0 and motion['focus_moving'] < pos < 100, (rx[1], pos))
                motion['focus_stopped'] = pos
                command('clock_step 20000000')
        if cmd == 31:
            require(rx == bytes.fromhex('550001aa'), 'probe response')
        if cmd == 0x27:
            require(rx[1:5] == bytes.fromhex('01234567'), 'anchor round-trip')
        results.append(dict(header=h.hex(), cmd=f'{cmd:02x}:{sub:02x}', length=n,
                            prefix=rx[:16].hex(), sha256=hashlib.sha256(rx).hexdigest(),
                            guest_validator=result))
    invalid = [check_rx(eg, bytes.fromhex(s)) for s in ('540001ab', '550001ab')]
    require(invalid == [[0, 7], [0, 8]], invalid)
    return dict(packets=results, motion=motion, history=samples, bad_marker_and_checksum=invalid)


def run():
    image, sha, _ = resolve_image('stock')
    eg = Path(image).read_bytes()
    env = dict(os.environ, Z50_VIRTUAL_LENS='1', Z50_EXMCU_TEST_DEVICE='1',
               Z50_EXMCU_NO_LENS='0', Z50_MMIO_QUIET='1')
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen([str(QEMU), '-M', 'nikon-z50-display', '-accel', 'qtest',
            '-display', 'none', '-qtest', 'stdio', '-nodefaults', '-chardev', 'null,id=z50uart'],
            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
        timer = threading.Timer(60, proc.kill)
        timer.start()
        try:
            def command(line):
                proc.stdin.write((line + '\n').encode())
                proc.stdin.flush()
                reply = proc.stdout.readline().decode().strip()
                require(reply == 'OK' or reply.startswith('OK '), (line[:80], reply[:80]))
                return reply[3:]
            report = exercise(command, eg)
        except Exception:
            log.seek(0)
            print(log.read().decode(errors='replace')[-1200:])
            raise
        finally:
            timer.cancel()
            proc.kill()
            proc.wait()
            proc.stdin.close()
            proc.stdout.close()
    report.update(stock=sha, qemu=hashlib.sha256(QEMU.read_bytes()).hexdigest(),
                  scope='QEMU qtest MMIO master and isolated C2.60 Thumb RX validator. No autonomous guest boot.')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run()
    args.output.write_text(json.dumps(result, indent=2), encoding='utf8')
    print(len(result['packets']), 'validated replies')
