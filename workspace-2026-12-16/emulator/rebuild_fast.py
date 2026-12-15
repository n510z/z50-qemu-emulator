# SPDX-License-Identifier: GPL-2.0-or-later
"""Fast incremental rebuild of nikon-z50-display.c and qemu-system-arm.exe on Windows/MSYS2.

Runs prepare_z50.py, snapshots build evidence, compiles nikon-z50-display.c using
the flags from build.ninja plus optional static libjpeg and x264, relinks qemu-system-arm.exe,
and updates z50-build.json.
"""
from pathlib import Path
import os
import re
import shlex
import shutil
import subprocess
from host_gcc import gcc_command
from run_evidence import local_qemu
import sys
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
BUILD_DIR = HERE / '.build/build'


def stage_link(directory, inputs, flags):
    """Stage this Windows build's relative inputs, including thin archive members."""
    names = {Path(s.removeprefix('@')) for s in inputs + flags
             if not s.startswith('-') and not Path(s).is_absolute()}
    for name in list(names):
        if name.suffix != '.a':
            continue
        archive = (BUILD_DIR / name).read_bytes()
        if archive.startswith(b'!<thin>\n'):
            members = re.findall(rb'[^\n\x00 ]+\.obj/\n', archive)
            if not members or len(members) != archive.count(b'.obj'):
                raise ValueError(f'Unexpected thin archive format: {name}')
            names.update(name.parent / member[:-2].decode() for member in members)

    def copy_input(name):
        if name.anchor or '..' in name.parts:
            raise ValueError(f'Non-local link input: {name}')
        target = directory / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((BUILD_DIR / name).read_bytes())

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(copy_input, names))
    print(f'Staged {len(names)} link inputs locally', flush=True)


def main():
    env = os.environ.copy()
    mingw = r'C:\msys64\mingw64\bin'
    usrbin = r'C:\msys64\usr\bin'
    env['PATH'] = os.pathsep.join([mingw, usrbin, env.get('PATH', '')])
    env['PYTHONPATH'] = os.pathsep.join([str(HERE), str(HERE.parent / 'tools'), env.get('PYTHONPATH', '')])

    compiler = [*gcc_command(Path(mingw) / 'gcc.exe'), '-m64']

    jpeg = Path(mingw).parent / 'lib/libjpeg.a'
    if jpeg.is_file():
        compiler.append('-DZ50_HAVE_JPEG')
        print('Enabling the Z50 JPEG encoder with', jpeg, flush=True)
    else:
        print('libjpeg not found: the JPEG model uses its builtin baseline encoder', flush=True)
    # S228: a build without x264 cannot encode movie frames. Z50_X264_DIR names a
    # directory with libx264.a, x264.h and x264_config.h (MinGW x86-64 objects).
    x264_dir = Path(env['Z50_X264_DIR']) if env.get('Z50_X264_DIR') else None
    x264 = (x264_dir if x264_dir else Path(mingw).parent / 'lib') / 'libx264.a'
    if x264.is_file():
        compiler.append('-DZ50_HAVE_X264')
        if x264_dir:
            compiler.append('-I' + str(x264_dir))
        print('Enabling the Z50 x264 encoder with', x264, flush=True)
    elif env.get('Z50_ALLOW_NO_X264') != '1':
        raise SystemExit(f'{x264} not found: the H.264 model would not encode frames. '
                         'Set Z50_X264_DIR, install mingw-w64-x86_64-x264, or Z50_ALLOW_NO_X264=1.')

    # 1. Regenerate overlay & copy headers into qemu-10.2.4/hw/arm
    subprocess.run([sys.executable, str(HERE / 'prepare_z50.py')], check=True, env=env)
    subprocess.run([sys.executable, str(HERE / 'build_evidence.py'), '--snapshot'], check=True, env=env)

    # 2. Extract exact compile & link commands from build.ninja
    bn_path = BUILD_DIR / 'build.ninja'
    bn = bn_path.read_text(encoding='utf-8')
    # A relocated build (Z: or desktop to UNC) retains absolute -iquote
    # paths. Translate only this command in memory, leaving Ninja untouched.
    m = re.search(
        r'build libqemu-arm-softmmu\.a\.p/hw_arm_nikon-z50-display\.c\.obj:.*?\n(?: [^\n]+\n)*? ARGS = ([^\n]+)',
        bn,
    )
    if not m:
        raise RuntimeError('nikon-z50-display.c compile rule not found in build.ninja')
    c_args = shlex.split(m.group(1))
    c_args = [re.sub(r'^.*?/\.build/qemu-10\.2\.4(?=/|$)', '../qemu-10.2.4', arg,
                     flags=re.IGNORECASE) for arg in c_args]
    print('Compiling nikon-z50-display.c ...', flush=True)
    subprocess.run(
        [*compiler, *c_args,
         '-o', 'libqemu-arm-softmmu.a.p/hw_arm_nikon-z50-display.c.obj',
         '-c', '../qemu-10.2.4/hw/arm/nikon-z50-display.c'],
        cwd=BUILD_DIR, check=True, env=env,
    )

    m2 = re.search(r'build qemu-system-arm\.exe: c_LINKER_RSP ([^\n]+)\n LINK_ARGS = ([^\n]+)', bn)
    if not m2:
        raise RuntimeError('qemu-system-arm.exe link rule not found in build.ninja')
    link_inputs = shlex.split(m2.group(1).split(' | ')[0])
    link_args = shlex.split(m2.group(2))
    if jpeg.is_file():
        link_args.append(str(jpeg))
    if x264.is_file():
        link_args.extend([str(x264), '-lwinpthread'])
    rsp = BUILD_DIR / 'qemu-system-arm.exe.z50.rsp'
    rsp.write_text(' '.join('"' + x.replace('\\', '/') + '"' for x in (link_inputs + link_args)) + '\n',
                   encoding='utf-8')
    print(f'Linking qemu-system-arm.exe ({len(link_inputs)} objects) ...', flush=True)
    # Do not truncate the last working executable while the linker runs.
    # Verify with the same runtime layout used by the recorder.
    staged = BUILD_DIR / f'qemu-system-arm.{os.getpid()}.exe'
    try:
        if env.get('Z50_LOCAL_LINK') == '1':
            with TemporaryDirectory(prefix='z50-link-') as tmp:
                work = Path(tmp)
                stage_link(work, link_inputs, link_args)
                (work / rsp.name).write_bytes(rsp.read_bytes())
                subprocess.run([*compiler, '-o', staged.name, f'@{rsp.name}'],
                               cwd=work, check=True, env=env)
                staged.write_bytes((work / staged.name).read_bytes())
        else:
            subprocess.run([*compiler, '-o', staged.name, f'@{rsp.name}'],
                           cwd=BUILD_DIR, check=True, env=env)
        subprocess.run([str(local_qemu(staged)), '--version'], check=True, env=env, timeout=30)
        current = BUILD_DIR / 'qemu-system-arm.exe'
        if current.is_file():
            # Keep the last binary: a rebuild with fewer host libraries is not a
            # drop-in replacement (S228 lost the JPEG/x264 build this way).
            shutil.copyfile(current, BUILD_DIR / 'qemu-system-arm.prev.exe')
        staged.replace(current)
    finally:
        staged.unlink(missing_ok=True)
    subprocess.run([sys.executable, str(HERE / 'build_evidence.py')], check=True, env=env)


if __name__ == '__main__':
    main()
