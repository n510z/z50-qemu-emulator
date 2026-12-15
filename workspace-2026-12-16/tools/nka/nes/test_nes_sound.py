# SPDX-License-Identifier: GPL-3.0-or-later
"""Host test of the NES sound (nes_core.c): our own cartridges that program one channel each; the samples of
the core are compared with what the registers mean (pitch, duty, level, silence, length counter, frame interrupt).

  test_nes_sound.py [--gcc PATH] [--wav DIR]      --wav keeps the sound of every case as WAV files
"""
import argparse
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import testrom  # noqa: E402

GCC = Path(r'C:\Users\user\Desktop\emulator\.toolchain\msys64\mingw64\bin\gcc.exe')
CPU_HZ, RATE, FRAME_HZ = 1789773, 48000, 1789773*3/(341*262)


def cartridge(writes, tail='loop: jmp loop', irq='rti'):
    """Cartridge that writes the registers once and then runs `tail`."""
    body = ''.join(f'        lda #${v:02x}\n        sta ${a:04x}\n' for a, v in writes)
    source = f'reset:  sei\n        ldx #$ff\n        txs\n{body}        {tail}\nnmi:    rti\nirq:    {irq}\n'
    code, labels = testrom.assemble(source, 0xc000)
    prg = bytearray(b'\xff'*0x4000)
    prg[:len(code)] = code
    prg[0x3ffa:0x4000] = b''.join(labels[k].to_bytes(2, 'little') for k in ('nmi', 'reset', 'irq'))
    return b'NES\x1a' + bytes([1, 1, 0, 0]) + bytes(8) + bytes(prg) + bytes(0x2000)


def play(exe, work, rom, frames):
    path, raw = work/'sound.nes', work/'sound.raw'
    path.write_bytes(rom)
    (work/'none.pads').write_text('')
    subprocess.run([str(exe), 'run', str(path), str(frames), str(work/'none.pads'), str(work/'frame.ppm'), str(RATE), str(raw)],
                   check=True, capture_output=True)
    data = raw.read_bytes()
    return list(struct.unpack(f'<{len(data)//2}h', data))


def pitch(samples):
    """Hz from rising zero crossings (interpolated) of the steady part."""
    part = samples[len(samples)//4:]
    mean = sum(part)/len(part)
    marks = [i + (mean - a)/(b - a) for i, (a, b) in enumerate(zip(part, part[1:])) if a < mean <= b]
    return (len(marks) - 1)*RATE/(marks[-1] - marks[0])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--gcc', type=Path, default=GCC)
    p.add_argument('--wav', type=Path)
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        exe = work/'nes_host.exe'
        subprocess.run([str(a.gcc), '-O2', '-Wall', '-Wextra', '-Wno-unused-function', f'-I{HERE}', '-o', str(exe),
                        str(HERE/'nes_host.c'), str(HERE/'nes_core.c')], check=True)
        frames = 120
        on = [(0x4017, 0x40), (0x4015, 0x0f)]
        cases = {
            # pulse 1: duty 50 %, constant volume 15, timer 253 -> CPU / (16 * 254)
            'pulse1 440 Hz': on + [(0x4000, 0xbf), (0x4001, 0x08), (0x4002, 0xfd), (0x4003, 0x00)],
            # pulse 2: duty 25 %, volume 8, timer 126 -> CPU / (16 * 127)
            'pulse2 881 Hz': on + [(0x4004, 0x78), (0x4005, 0x08), (0x4006, 0x7e), (0x4007, 0x00)],
            # triangle: timer 126 -> CPU / (32 * 127)
            'triangle 440 Hz': on + [(0x4008, 0xff), (0x400a, 0x7e), (0x400b, 0x00)],
            'noise': on + [(0x400c, 0x3f), (0x400e, 0x04), (0x400f, 0x00)],
            'all off': [(0x4017, 0x40), (0x4015, 0x00), (0x4000, 0xbf), (0x4002, 0xfd), (0x4003, 0x00)],
            # length counter: index 3 = 2 half-frames, not halted -> silent after ~1/60 s
            'length': on + [(0x4000, 0x9f), (0x4001, 0x08), (0x4002, 0xfd), (0x4003, 0x18)],
        }
        sound = {name: play(exe, work, cartridge(writes), frames) for name, writes in cases.items()}
        if a.wav:
            a.wav.mkdir(parents=True, exist_ok=True)
            for name, samples in sound.items():
                with wave.open(str(a.wav/(name.replace(' ', '-') + '.wav')), 'wb') as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
                    w.writeframes(struct.pack(f'<{len(samples)}h', *samples))
        want = frames*RATE/FRAME_HZ
        for name, samples in sound.items():
            assert abs(len(samples) - want) < 3, (name, len(samples), want)

        def check(name, hz, low, high):
            got, peak = pitch(sound[name]), max(abs(v) for v in sound[name][RATE//2:])
            assert abs(got - hz) < 0.5, (name, got, hz)
            assert low <= peak <= high, (name, peak)
            return f'{name}: {got:.2f} Hz (register {hz:.2f}), peak {peak}'
        report = [check('pulse1 440 Hz', CPU_HZ/(16*254), 1500, 2600), check('pulse2 881 Hz', CPU_HZ/(16*127), 800, 2000),
                  check('triangle 440 Hz', CPU_HZ/(32*127), 1500, 2600)]
        # duty: share of samples above the middle of the swing
        for name, duty in (('pulse1 440 Hz', 0.5), ('pulse2 881 Hz', 0.25)):
            part = sound[name][RATE:]
            middle = (max(part) + min(part))/2
            share = sum(v > middle for v in part)/len(part)
            assert abs(share - duty) < 0.02, (name, share)
            report.append(f'{name}: duty {share:.3f}')
        noise = sound['noise'][RATE//2:]
        crossings = sum(a < 0 <= b for a, b in zip(noise, noise[1:]))
        assert max(noise) > 500 and 2000 < crossings*RATE/len(noise) < 16000, (max(noise), crossings)
        report.append(f'noise: peak {max(noise)}, {crossings*RATE//len(noise)} rising crossings/s')
        assert max(abs(v) for v in sound['all off']) == 0, max(abs(v) for v in sound['all off'])
        tail = sound['length']
        assert max(abs(v) for v in tail[:RATE//100]) > 1000 and max(abs(v) for v in tail[RATE//2:]) < 40, 'length counter'
        report.append('channels off: silence; length counter 2: silent after the second half-frame')

        # frame interrupt: 4-step mode, interrupt allowed, CLI. The handler acknowledges (0x4015) and retriggers
        # pulse 1 with length index 3, so the tone comes back every 14915 CPU cycles (60 Hz) and lasts 1/60 s.
        irq = 'lda $4015\n        lda #$18\n        sta $4003\n        rti'
        beat = play(exe, work, cartridge([(0x4017, 0x00), (0x4015, 0x01), (0x4000, 0x9f), (0x4001, 0x08), (0x4002, 0xfd)], 'cli\nloop:   jmp loop', irq), frames)
        assert max(abs(v) for v in beat[RATE:]) > 1000, 'the frame interrupt handler never ran'
        print('\n'.join(report + ['frame interrupt: the handler retriggers the tone']))


if __name__ == '__main__':
    main()
