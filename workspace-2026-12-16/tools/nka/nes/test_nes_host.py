# SPDX-License-Identifier: GPL-3.0-or-later
"""Host tests of the NES core (tools/nka/nes/nes_core.c), built with the host gcc.

1. CPU: differential test against the table-driven reference ref6502.py on random instruction streams
   (flat 64 KiB memory build): registers, flags, cycles after every instruction and the final memory.
2. Picture: our own cartridge (testrom.py) against its pixel model: background, attributes, horizontal
   scroll with a sprite 0 split, second nametable, sprites in front / behind / flipped, pad, NMI, OAM DMA.

  test_nes_host.py [--gcc PATH] [--seeds 400] [--rom GAME.nes --frames N --pads FILE --out DIR]

--rom runs a cartridge file of your own and writes frames as PNG-free PPM pictures (no game is shipped here).
"""
import argparse
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ref6502  # noqa: E402
import testrom  # noqa: E402

GCC = Path(r'C:\Users\user\Desktop\emulator\.toolchain\msys64\mingw64\bin\gcc.exe')
OFFICIAL = sorted(ref6502.OPS)


def compile_host(gcc, work):
    exes = {}
    for name, flags in (('nes_host', []), ('nes_cpu', ['-DNES_FLAT_BUS'])):
        exe = work/f'{name}.exe'
        subprocess.run([str(gcc), '-O2', '-Wall', '-Wextra', '-Wno-unused-function', *flags, f'-I{HERE}', '-o', str(exe),
                        str(HERE/'nes_host.c'), str(HERE/'nes_core.c')], check=True)
        exes[name] = exe
    return exes


def random_memory(rng):
    memory = bytearray()
    while len(memory) < 0x10000:
        code = rng.choice(OFFICIAL)
        length = ref6502.LENGTH[ref6502.OPS[code][1]]
        memory += bytes([code] + [rng.randrange(256) for _ in range(length - 1)])
    return memory[:0x10000]


def cpu_test(exe, work, seeds, steps=300):
    executed, names = 0, set()
    for seed in range(seeds):
        rng = random.Random(seed)
        memory = random_memory(rng)
        regs = [rng.randrange(0x10000), *(rng.randrange(256) for _ in range(4)), rng.randrange(256) & ~0x10 | 0x20]
        source, trace = work/'cpu.bin', work/'trace.bin'
        source.write_bytes(bytes(memory) + struct.pack('<H5B', *regs))
        subprocess.run([str(exe), 'cpu', str(source), str(steps), str(trace)], check=True)
        out = trace.read_bytes()
        cpu = ref6502.Cpu(memory, *regs)
        count = 0
        for i in range(steps):
            if cpu.m[cpu.pc] not in ref6502.OPS:
                break                                       # unofficial opcode: outside the reference
            names.add(ref6502.OPS[cpu.m[cpu.pc]][:2])
            before = cpu.pc
            cycles = cpu.step()
            want = struct.pack('<H6B', cpu.pc, cpu.a, cpu.x, cpu.y, cpu.s, cpu.p, cycles)
            got = out[i*8:i*8 + 8]
            if got != want:
                raise AssertionError(f'seed {seed} step {i} at {before:#06x} opcode {memory[before]:#04x} '
                                     f'{ref6502.OPS[memory[before]][:2]}: core {got.hex()} reference {want.hex()}')
            count += 1
        if count == steps and bytes(cpu.m) != out[steps*8:]:
            raise AssertionError(f'seed {seed}: memory differs after {steps} instructions')
        executed += count
    return executed, len(names)


def read_ppm(path):
    data = path.read_bytes()
    assert data[:15] == b'P6\n256 240\n255\n'
    rgb = {tuple(c): i for i, c in reversed(list(enumerate(RGB)))}
    body = data[15:]
    return [[rgb[tuple(body[(y*256 + x)*3:(y*256 + x)*3 + 3])] for x in range(256)] for y in range(240)]


def core_palette():
    text = (HERE/'nes_core.c').read_text(encoding='utf8')
    block = text[text.index('NES_RGB[64][3] = {'):text.index('};', text.index('NES_RGB[64][3] = {'))]
    import re
    return [tuple(map(int, m)) for m in re.findall(r'\{(\d+),(\d+),(\d+)\}', block)]


RGB = core_palette()


def same_colour(a, b):
    return RGB[a] == RGB[b]                                 # several colour numbers are the same black


def run(exe, rom, frames, pads, out):
    pad_file = out.with_suffix('.pads')
    pad_file.write_text(''.join(f'{a} {b} {m}\n' for a, b, m in pads), encoding='ascii')
    r = subprocess.run([str(exe), 'run', str(rom), str(frames), str(pad_file), str(out)], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stdout + r.stderr)
    return r.stdout.strip()


def picture_test(exe, work):
    rom = work/'test.nes'
    rom.write_bytes(testrom.build())
    cases = (('still', 30, [], 0, 0x63), ('right 37', 60, [(10, 46, 128)], 37, 0x63),
             ('right 200 then left 9', 260, [(10, 209, 128), (215, 223, 64)], 191, 0x63),
             ('A moves sprite 1', 40, [(10, 14, 1)], 0, 0x63 - 5))
    for name, frames, pads, scroll, sprite1 in cases:
        run(exe, rom, frames, pads, work/'frame.ppm')
        got, want = read_ppm(work/'frame.ppm'), testrom.expected(scroll, sprite1)
        bad = [(x, y, got[y][x], want[y][x]) for y in range(240) for x in range(256) if not same_colour(got[y][x], want[y][x])]
        if bad:
            raise AssertionError(f'{name}: {len(bad)} pixels differ, first (x, y, core, model) {bad[:6]}')
    return len(cases)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--gcc', type=Path, default=GCC)
    p.add_argument('--seeds', type=int, default=400)
    p.add_argument('--rom', type=Path)
    p.add_argument('--frames', type=int, default=600)
    p.add_argument('--pads', type=Path, help='lines: first_frame last_frame mask (A 1, B 2, Select 4, Start 8, Up 16, Down 32, Left 64, Right 128)')
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        exes = compile_host(a.gcc, work)
        if a.rom:
            pads = [tuple(map(int, line.split())) for line in a.pads.read_text().splitlines() if line.strip()] if a.pads else []
            a.out.mkdir(parents=True, exist_ok=True)
            for frames in sorted({a.frames//4, a.frames//2, a.frames*3//4, a.frames}):
                print(frames, run(exes['nes_host'], a.rom, frames, pads, a.out/f'frame-{frames:05d}.ppm'))
            return
        executed, kinds = cpu_test(exes['nes_cpu'], work, a.seeds)
        print(f'cpu: {executed} instructions in {a.seeds} streams equal to the reference; '
              f'{kinds} of 151 opcode forms executed')
        if kinds != 151:
            raise AssertionError('not every official opcode was executed')
        print(f'picture: {picture_test(exes["nes_host"], work)} cases equal to the model')


if __name__ == '__main__':
    main()
