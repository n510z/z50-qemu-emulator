# SPDX-License-Identifier: GPL-2.0-or-later
"""Build C models with the host compiler, including isolated Windows runners."""
import atexit
from functools import lru_cache
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


@lru_cache(maxsize=None)
def _private_tools(compiler):
    # Some Windows runners omit PATH when resolving DLLs for GCC children.
    # Keep binaries and dependencies from the same installation together.
    bindir = Path(compiler).parent
    work = tempfile.TemporaryDirectory(prefix='z50-gcc-')
    atexit.register(work.cleanup)
    root = Path(work.name)
    for tool in ('cc1', 'collect2', 'as', 'ld'):
        name = subprocess.check_output([compiler, '-print-prog-name=' + tool],
                                       text=True, timeout=15).strip()
        src = Path(name)
        if not src.is_absolute():
            src = bindir / (tool + '.exe')
        shutil.copyfile(src, root / (tool + '.exe'))
    for pattern in ('libgcc_s_*.dll', 'libgmp-*.dll', 'libisl-*.dll', 'libmpc-*.dll',
                    'libmpfr-*.dll', 'libwinpthread-*.dll', 'libiconv-*.dll',
                    'libintl-*.dll', 'libzstd.dll', 'zlib1.dll'):
        for dll in bindir.glob(pattern):
            shutil.copyfile(dll, root / dll.name)
    return root


def gcc_executable(compiler=None):
    """Resolve the driver for both version queries and compilation."""
    compiler = compiler or shutil.which('gcc')
    if os.name != 'nt':
        return compiler or 'gcc'
    return str(Path(compiler or 'C:/msys64/mingw64/bin/gcc.exe').resolve(strict=True))


def gcc_command(compiler=None):
    """Return argv, honoring explicit -B overrides and normal non-Windows GCC."""
    driver = gcc_executable(compiler)
    if os.name != 'nt':
        return [driver]
    gcc = Path(driver)
    prefix = os.environ.get('Z50_GCC_PREFIX')
    if prefix:
        root = Path(prefix).resolve(strict=True)
        if not (root / 'cc1.exe').is_file():
            raise FileNotFoundError(f'No cc1.exe in Z50_GCC_PREFIX={root}')
    elif gcc.parent.parent.name.lower() in ('mingw64', 'ucrt64', 'mingw32'):
        root = _private_tools(str(gcc))
    else:
        return [str(gcc)]
    return [str(gcc), '-B' + root.as_posix() + '/']
