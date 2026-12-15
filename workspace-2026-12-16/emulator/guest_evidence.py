# SPDX-License-Identifier: GPL-2.0-or-later
"""Recognize native exception reports, including historical interleaved UART logs.

An absent marker means only 'not observed', not that execution is fault-free.
This never changes guest execution or invents a successful device response.
"""
from pathlib import Path
import re


def decode_uart(log):
    words = re.findall(r'Z50_MMIO W 0x2c090004 size=\d+ value=0x([0-9a-fA-F]+)', log)
    if words:
        return bytes(int(word, 16) & 255 for word in words).decode('utf-8', 'replace')
    return log  # historical quiet-mode logs contain UART text without MMIO records


def parse_exceptions(uart):
    out = []
    for chunk in uart.split('**** !! exception !! ****')[1:]:
        item = {'kind': 'guest_exception', 'header': chunk[:1500]}
        for key, pattern in [
            ('type', r'excpno\s+\[\d+\]\s*=\s*([^\r\n]+)'),
            ('task', r'task\s*:\s*\[([^\]]+)\]'),
            ('pc', r'R\[15\]\(PC\)=([0-9A-Fa-f]+)'),
            ('lr', r'R\[14\]\(LR\)=([0-9A-Fa-f]+)'),
            ('dfar', r'DFAR\s*=([0-9A-Fa-f]+)'),
        ]:
            match = re.search(pattern, chunk)
            if match:
                item[key] = ('0x' + match[1].lower()) if key in ('pc', 'lr', 'dfar') else match[1].strip()
        out.append(item)
    return out


def guest_fault_evidence(directory):
    directory = Path(directory)
    uart_path = directory / 'uart.log'
    if uart_path.exists():
        uart = uart_path.read_text(encoding='utf-8', errors='replace')
        source = str(uart_path)
    else:
        source = str(directory / 'devices.log')
        uart = decode_uart(Path(source).read_text(encoding='utf-8', errors='replace'))
    return {'source': source, 'exceptions': parse_exceptions(uart),
            'scope': 'native UART exception markers only; absence is not proof of successful execution'}
