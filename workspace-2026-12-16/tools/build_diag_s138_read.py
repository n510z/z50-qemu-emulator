# SPDX-License-Identifier: GPL-3.0-or-later
"""S138-readtest: S137 + one appended routine that proves the file READ path in native QEMU (experiment E-03).

Not for the camera: nothing calls the routine; emulator/diag_task_probe.py calls it from a live task.
  1. A:\\WDSRC.BIN  open 0x301, write 512 pattern bytes, close      (write path: camera-proven since S20)
  2. A:\\WDSRC.BIN  open 0, read 512 bytes into malloc memory through 0x102e37b8 (ctx read method,
     -> 0x102924ca opcode 8), close
  3. A:\\WDCPY.BIN  open 0x301, write {got, open result, read result} + the bytes read, close
Pass: WDCPY.BIN = 0x200, 0x04390080, 0x04390080, pattern.
Open mode 0 = read: the stock settings loader opens A:\\NCSET001.bin with it (0x100d0e80). Mode 0x101 was tried
first and failed in QEMU (open 0x0439008c, read 0x04390089). Stock readers check 0x04390080 after
0x102e37b8 (0x101b80b6).
"""
import argparse
import binascii
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import build_z50 as b  # noqa: E402
from video_profiles_lab import assemble, constant as C  # noqa: E402

SOURCE = (b.ROOT/'output/open-gate-s137/EG1630WA.BIN',
          '593ed2fdcda4b7bbf39349f3c402759c8ea4e0feaeaefc625c85815b13155b4a')
BZERO, MALLOC, FREE = 0x10173018, 0x10172348, 0x1017235a
PATH_SET, OPEN, READ, WRITE, CLOSE = 0x102e3642, 0x102e3646, 0x102e37b8, 0x102924fa, 0x102e36d2
MODE_READ, MODE_WRITE, FILE_OK = 0, 0x301, 0x04390080
LENGTH = 0x200
PATTERN = bytes((i*7 + 3) & 0xff for i in range(LENGTH))


def call(target):
    return f"movw r12,#{(target | 1) & 0xffff};movt r12,#{(target | 1) >> 16};blx r12;"


def routine(at, source, copy, pattern):
    """Stack: +0 file ctx (0x30), +0x60 got, +0x64 open result, +0x68 read result. r4 = buffer."""
    return assemble(f'''
        push {{r4,r5,r6,r7,lr}};sub sp,#0x74;
        mov r0,sp;movs r1,#0x30;{call(BZERO)}
        mov r0,sp;{C('r1', source)}{call(PATH_SET)}
        mov r0,sp;movw r1,#{MODE_WRITE};movs r2,#0;{call(OPEN)}
        ldr r0,[sp,#8];{C('r1', pattern)}mov.w r2,#{LENGTH};add r3,sp,#0x60;{call(WRITE)}
        mov r0,sp;{call(CLOSE)}
        mov.w r0,#{LENGTH};movs r1,#0;{call(MALLOC)}mov r4,r0;
        mov r0,r4;mov.w r1,#{LENGTH};{call(BZERO)}
        mov r0,sp;movs r1,#0x30;{call(BZERO)}
        movs r0,#0;str r0,[sp,#0x60];
        mov r0,sp;{C('r1', source)}{call(PATH_SET)}
        mov r0,sp;movw r1,#{MODE_READ};movs r2,#0;{call(OPEN)}str r0,[sp,#0x64];
        mov r0,sp;mov r1,r4;mov.w r2,#{LENGTH};add r3,sp,#0x60;{call(READ)}str r0,[sp,#0x68];
        mov r0,sp;{call(CLOSE)}
        ldr r5,[sp,#0x60];ldr r6,[sp,#0x64];ldr r7,[sp,#0x68];
        mov r0,sp;movs r1,#0x30;{call(BZERO)}
        str r5,[sp,#0x48];str r6,[sp,#0x4c];str r7,[sp,#0x50];
        mov r0,sp;{C('r1', copy)}{call(PATH_SET)}
        mov r0,sp;movw r1,#{MODE_WRITE};movs r2,#0;{call(OPEN)}
        ldr r0,[sp,#8];add r1,sp,#0x48;movs r2,#12;add r3,sp,#0x60;{call(WRITE)}
        ldr r0,[sp,#8];mov r1,r4;mov.w r2,#{LENGTH};add r3,sp,#0x60;{call(WRITE)}
        mov r0,sp;{call(CLOSE)}
        mov r0,r4;{call(FREE)}
        movs r0,#0;add sp,#0x74;pop {{r4,r5,r6,r7,pc}};''', at)


def build():
    source = SOURCE[0].read_bytes()
    if b.sha(source) != SOURCE[1] or binascii.crc_hqx(source, 0):
        raise ValueError('Requires exact saved S137')
    body = len(source) - 2
    start = (b.BASE + body + 3) & ~3
    data = b'A:\\WDSRC.BIN\0\0\0\0' + b'A:\\WDCPY.BIN\0\0\0\0' + PATTERN
    code_at = start + len(data)
    code = routine(code_at, start, start + 16, start + 32)
    code += bytes(-len(code) % 4)
    append = bytes(start - b.BASE - body) + data + code
    image, patch = b.apply_patch(source, [], append, expected_sha256=SOURCE[1], base=b.BASE, capacity=body + len(append))
    if binascii.crc_hqx(image, 0) or image[:body] != source[:body]:
        raise ValueError('image')
    report = dict(step='S138-readtest', artifact_type='QEMU experiment, not for the camera', base='S137 EG1630WA',
                  source_sha256=SOURCE[1], sha256=b.sha(image), size=len(image), camera_verified=False,
                  layout=dict(logger=hex(code_at), logger_bytes=len(code)),
                  expect=dict(file='WDCPY.BIN', got=LENGTH, open=hex(FILE_OK), read=hex(FILE_OK), pattern_sha256=b.sha(PATTERN)))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    out = (a.output or b.ROOT/'output/diag-s138-read-r1/EG1630WR.BIN').resolve()
    if out.exists() or out.with_suffix('.json').exists():
        p.error('Refusing overwrite')
    image, report = build()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], logger=report['layout']['logger'])))


if __name__ == '__main__':
    main()

