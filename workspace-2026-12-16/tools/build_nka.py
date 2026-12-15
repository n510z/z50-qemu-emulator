# SPDX-License-Identifier: GPL-3.0-or-later
"""Build NKA1 applications and the firmware-side loader blob (tools/nka/*.c) with arm-none-eabi-gcc.

Application: linked at 0 with word relocations only; every R_ARM_ABS32 / R_ARM_TARGET1 site goes to
the relocation table at the end of the image (the loader adds the load address). bss follows the image.
Loader: linked at its final address in the EG image; must have no .data / .bss (the image is ROM).

  build_nka.py snake --output output/apps/SNAKE.NKA
  build_nka.py hello --output output/apps/HELLO.NKA
"""
import argparse
import os
import shutil
import binascii
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
FIREWERE = ROOT.parent/'firewere'
GCC_BIN = FIREWERE/'.toolchain/xpack-arm-none-eabi-gcc-15.2.1-1.1/bin'
# Public clones sit side by side. Keep the original research tree as a fallback.
PUBLIC = ROOT.parent.parent / 'z50-firmware-reconstruction'
FW = Path(os.environ['Z50_RECON_ROOT']) if 'Z50_RECON_ROOT' in os.environ else (
    PUBLIC if (PUBLIC/'include/fw/app_api.h').is_file() else FIREWERE/'firmware')
INCLUDE = FW/'include'
NKA = TOOLS/'nka'
CFLAGS = ['-mcpu=cortex-a7', '-mthumb', '-mfloat-abi=soft', '-Os', '-ffreestanding', '-fno-builtin', '-nostdlib',
          '-fno-pic', '-fno-common', '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra', '-Werror',
          '-Wno-unused-function', f'-I{INCLUDE}', f'-I{NKA}']
APPS = dict(snake=([NKA/'snake_main.c', FW/'src/apps/snake/snake_core.c'], 'snake_main', 'SNAKE'),
            hello=([NKA/'hello.c'], 'hello_main', 'HELLO'),
            sustest=([NKA/'sustest.c'], 'sustest_main', 'SUSTEST'),
            dirtest=([NKA/'dirtest.c'], 'dirtest_main', 'DIRTEST'),
            audtest=([NKA/'audtest.c'], 'audtest_main', 'AUDTEST'),
            snakex=([NKA/'snake_x.c', FW/'src/apps/snake/snake_core.c'], 'snake_main', 'SNAKEX'),
            nes=([NKA/'nes/nes_main.c', NKA/'nes/nes_core.c'], 'nes_main', 'NES', ['-O2']))   # speed: 60 frames/s of emulation
MAGIC, HEADER = 0x31414b4e, '<IHHIIIIIIHH16s'
ABSOLUTE = {2, 38}                                           # R_ARM_ABS32, R_ARM_TARGET1
RELATIVE = {0, 3, 10, 25, 28, 29, 30, 40, 42, 51, 102, 103}  # NONE, REL32, THM_CALL, BASE_PREL, CALL, JUMP24, THM_JUMP24, V4BX, PREL31, THM_JUMP19, THM_JUMP11, THM_JUMP8

APP_LD = '''SECTIONS {
  . = 0;
  .text : { *(.text*) *(.rodata*) }
  .data : { *(.data*) }
  . = ALIGN(4);
  __image_end = .;
  . = . + RELOC_BYTES;
  .bss (NOLOAD) : { *(.bss*) *(COMMON) }
  . = ALIGN(4);
  __bss_end = .;
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.ARM.attributes) *(.note*) }
}
'''
LOADER_LD = '''SECTIONS {
  . = BASE;
  .text : { *(.text*) *(.rodata*) }
  .data : { *(.data*) }
  .bss (NOLOAD) : { *(.bss*) *(COMMON) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.ARM.attributes) *(.note*) }
}
'''


def tool(name):
    program = f'arm-none-eabi-{name}'
    found = shutil.which(program)
    if found:
        return found
    path = GCC_BIN/f'{program}.exe'
    if not path.exists():
        raise FileNotFoundError(path)
    return str(path)


def run(command):
    r = subprocess.run(command, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{' '.join(map(str, command))}\n{r.stdout}{r.stderr}")


class Elf:
    def __init__(self, path):
        d = self.data = Path(path).read_bytes()
        if d[:6] != b'\x7fELF\x01\x01':
            raise ValueError('ELF32 little-endian expected')
        shoff, = struct.unpack_from('<I', d, 0x20)
        shentsize, shnum, shstrndx = struct.unpack_from('<3H', d, 0x2e)
        raw = [struct.unpack_from('<10I', d, shoff + i*shentsize) for i in range(shnum)]
        strings = raw[shstrndx]
        name = lambda at, table: d[table[4] + at:d.index(b'\0', table[4] + at)].decode()  # noqa: E731
        self.sections = [dict(name=name(s[0], strings), type=s[1], flags=s[2], addr=s[3], offset=s[4], size=s[5],
                              link=s[6], info=s[7]) for s in raw]
        self.symbols = {}
        for s in self.sections:
            if s['type'] == 2:                               # SHT_SYMTAB
                table = raw[s['link']]
                for at in range(s['offset'], s['offset'] + s['size'], 16):
                    n, value, _, _, _, _ = struct.unpack_from('<IIIBBH', d, at)
                    if n:
                        self.symbols[name(n, table)] = value

    def section(self, name):
        return next((s for s in self.sections if s['name'] == name), None)

    def bytes(self, name):
        s = self.section(name)
        return b'' if s is None or s['type'] == 8 else self.data[s['offset']:s['offset'] + s['size']]

    def relocations(self):
        """Addresses of absolute 32-bit relocation sites in allocated sections."""
        sites = []
        for s in self.sections:
            if s['type'] != 9 or not self.sections[s['info']]['flags'] & 2:   # SHT_REL of an SHF_ALLOC section
                continue
            for at in range(s['offset'], s['offset'] + s['size'], 8):
                offset, info = struct.unpack_from('<II', self.data, at)
                kind = info & 0xff
                if kind in ABSOLUTE:
                    sites.append(offset)
                elif kind not in RELATIVE:
                    raise ValueError(f"relocation type {kind} at {offset:#x} in {s['name']} is not supported")
        return sorted(sites)


def link(sources, script, symbols, entry, work, name, defines=(), flags=()):
    (work/f'{name}.ld').write_text(script, encoding='ascii')
    elf = work/f'{name}.elf'
    run([tool('gcc'), *CFLAGS, *flags, *[f'-D{d}' for d in defines], '-mword-relocations',
         '-T', str(work/f'{name}.ld'), '-Wl,-q', '-Wl,--gc-sections', f'-Wl,-e,{entry}',
         *[f'-Wl,--defsym={k}={v}' for k, v in symbols.items()], '-o', str(elf), *map(str, sources)])
    return Elf(elf)


def build_app(app):
    sources, entry, task, *flags = APPS[app]
    flags = flags[0] if flags else ()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        count = len(link(sources, APP_LD, dict(RELOC_BYTES=0), entry, work, 'pass1', flags=flags).relocations())
        elf = link(sources, APP_LD, dict(RELOC_BYTES=4*count), entry, work, 'pass2', flags=flags)
    sites = elf.relocations()
    text, data = elf.section('.text'), elf.section('.data')
    if len(sites) != count or text['addr'] != 0:
        raise ValueError('relocation count changed between passes')
    image = bytearray(elf.symbols['__image_end'])
    image[:text['size']] = elf.bytes('.text')
    if data is not None and data['size']:
        image[data['addr']:data['addr'] + data['size']] = elf.bytes('.data')
    if any(s & 3 or s > len(image) - 4 for s in sites):
        raise ValueError('relocation site outside the image or unaligned')
    reloc_off = len(image)
    image += struct.pack(f'<{count}I', *sites)
    bss = elf.symbols['__bss_end'] - len(image)
    if bss < 0 or len(image) & 3:
        raise ValueError('layout')
    header = struct.pack(HEADER, MAGIC, struct.calcsize(HEADER), 1, len(image), bss, elf.symbols[entry], reloc_off, count,
                         0x4000, 0x26, binascii.crc_hqx(bytes(image), 0), task.encode('ascii'))
    return header + bytes(image), dict(image=len(image), bss=bss, entry=hex(elf.symbols[entry]), relocations=count)


def build_loader(base, state):
    """-> (code bytes linked at base, {symbol: address with the Thumb bit})."""
    with tempfile.TemporaryDirectory() as folder:
        elf = link([NKA/'loader.c'], LOADER_LD, dict(BASE=hex(base)), 'nka_menu', Path(folder), 'loader',
                   defines=[f'NKA_STATE={state:#x}u'])
    for name in ('.data', '.bss'):
        s = elf.section(name)
        if s is not None and s['size']:
            raise ValueError(f'loader has {name}: the EG image is read-only')
    text = elf.section('.text')
    if text['addr'] != base:
        raise ValueError('loader base')
    return elf.bytes('.text'), {k: elf.symbols[k] for k in ('nka_menu', 'nka_spawn', 'nka_run')}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('app', choices=sorted(APPS))
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    out = a.output.resolve()
    if out.exists():
        p.error('Refusing overwrite')
    if not (INCLUDE/'fw/app_api.h').is_file():
        p.error('Clone z50-firmware-reconstruction beside z50-qemu-emulator or set Z50_RECON_ROOT')
    data, info = build_app(a.app)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(data)
    import hashlib
    import json
    print(json.dumps(dict(file=str(out), bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), **info)))


if __name__ == '__main__':
    main()

