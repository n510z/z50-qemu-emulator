# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate a private board for C harnesses without touching a live build."""
import importlib.util
from pathlib import Path
import shutil


def generate_overlay(scratch):
    here = Path(__file__).resolve().parent
    # The generator also patches SOURCE when present. Keep both output roots
    # private, while reading the same upstream board and checked-in headers.
    spec = importlib.util.spec_from_file_location('_fixture_board', here / 'prepare_z50.py')
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    generator.ROOT = Path(scratch) / 'board'
    generator.SOURCE = generator.ROOT / '.build' / 'qemu-10.2.4'
    models = generator.ROOT / 'models'
    models.mkdir(parents=True)
    for header in (here / 'models').glob('*.h'):
        shutil.copyfile(header, models / header.name)
    generator.main()
    return generator.ROOT / 'qemu'
