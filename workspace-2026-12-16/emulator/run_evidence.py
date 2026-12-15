# SPDX-License-Identifier: GPL-2.0-or-later
"""Identity of the actual executable, firmware and source used by a probe."""
import hashlib
import platform
import os
import json
import atexit
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QEMU = ROOT / 'emulator/.build/build/qemu-system-arm.exe'


def local_qemu(executable):
    """Windows can fail to map a PE from VMware shared folders (0xc000007b)."""
    path = Path(executable)
    if os.name != 'nt' or not str(path).lower().startswith('\\\\vmware-host\\'):
        return path
    work = tempfile.TemporaryDirectory(prefix='z50-runtime-')
    atexit.register(work.cleanup)
    copy = Path(work.name) / path.name
    shutil.copyfile(path, copy)
    if fingerprint(copy)['sha256'] != fingerprint(path)['sha256']:
        raise RuntimeError('QEMU changed during local staging')
    for name in ('libgcc_s_seh-1.dll', 'libglib-2.0-0.dll', 'libiconv-2.dll',
                 'libintl-8.dll', 'libpcre2-8-0.dll', 'libwinpthread-1.dll',
                 'libz-1.dll', 'zlib1.dll'):
        if (path.parent / name).is_file():
            shutil.copyfile(path.parent / name, copy.parent / name)
    return copy


def qemu_path(env):
    """Find the MinGW runtime for the bundled, the Desktop kit and the host MSYS2 layouts.

    A directory counts only if it holds the GLib DLL: the bundled .toolchain/msys64 may exist but be empty,
    and QEMU then exits before opening its debugger (Windows status 0xC0000135, no log line)."""
    candidates = [Path(env['Z50_MINGW_BIN'])] if env.get('Z50_MINGW_BIN') else []
    candidates += [ROOT / '.toolchain/msys64/mingw64/bin',
                   Path.home() / 'Desktop/emulator/.toolchain/msys64/mingw64/bin',
                   Path('C:/msys64/mingw64/bin')]
    found = [str(p) for p in candidates if (p / 'libglib-2.0-0.dll').is_file()]
    return os.pathsep.join([*found, env.get('PATH', '')])


def qemu_binary(frame_scene=False):
    """Host-only override for A/B validation without replacing a running binary."""
    candidate = QEMU
    if frame_scene:
        for directory in ('frame-scene-ch8', 'frame-scene'):
            build = QEMU.parent.parent / directory / 'qemu-system-arm-frame-scene.exe'
            if build.is_file():
                candidate = build
                break
    executable = Path(os.environ.get('Z50_QEMU_BINARY', candidate)).resolve()
    if frame_scene and b'Z50_FRAME_SCENE' not in executable.read_bytes():
        raise ValueError(f'{executable} lacks the full-resolution scene input')
    return executable


def fingerprint(path):
    path = Path(path).resolve()
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def identity(firmware, qemu=None):
    qemu = qemu or qemu_binary()
    result = dict(firmware=fingerprint(firmware), qemu=fingerprint(qemu),
                generator=fingerprint(ROOT / 'emulator/prepare_z50.py'),
                overlay=fingerprint(ROOT / 'emulator/qemu/nikon-z50-display.c'),
                python=platform.python_version(),
                scope='Source hashes identify files present at run time; binary hash identifies executed QEMU.')
    result['overlays'] = [fingerprint(p) for p in sorted((ROOT/'emulator/qemu').iterdir())
                          if p.suffix in ('.c', '.h')]
    witness = Path(qemu).parent/'z50-build.json'
    if witness.exists():
        build = json.loads(witness.read_text(encoding='utf-8'))
        result['build_manifest'] = str(witness)
        result['binary_matches_build_manifest'] = build['qemu']['sha256'] == result['qemu']['sha256']
        result['source_matches_build_manifest'] = (
            build['generator']['sha256'] == result['generator']['sha256'] and
            {Path(o['path']).name: o['sha256'] for o in build['overlays']} ==
            {Path(o['path']).name: o['sha256'] for o in result['overlays']})
    return result
