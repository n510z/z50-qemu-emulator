# SPDX-License-Identifier: GPL-2.0-or-later
"""Record the completed local QEMU build and its generated source identity."""
import json
import argparse
from datetime import datetime, timezone
import subprocess

from host_gcc import gcc_executable
from run_evidence import ROOT, QEMU, fingerprint, local_qemu


def source_identity():
    source = ROOT/'emulator/.build/qemu-10.2.4'
    overlays = []
    for path in sorted((ROOT/'emulator/qemu').iterdir()):
        if path.suffix not in ('.c', '.h'):
            continue
        generated, compiled_source = fingerprint(path), fingerprint(source/'hw/arm'/path.name)
        if generated['sha256'] != compiled_source['sha256']:
            raise RuntimeError(f'Generated and build-tree sources differ: {path.name}')
        overlays.append(generated)
    return dict(generator=fingerprint(ROOT/'emulator/prepare_z50.py'),
                  overlays=overlays,
                  shared_patches=[fingerprint(source/p) for p in
                                  ('hw/intc/arm_gic.c', 'hw/sd/sdhci.c', 'include/hw/sd/sdhci.h', 'hw/sd/sd.c')])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot',action='store_true',help='Record inputs immediately before ninja')
    args = parser.parse_args()
    inputs = source_identity()
    witness = QEMU.parent/'z50-source-inputs.json'
    if args.snapshot:
        witness.write_text(json.dumps(inputs,indent=2)+'\n',encoding='utf-8')
        return
    if not witness.exists() or json.loads(witness.read_text(encoding='utf-8')) != inputs:
        raise RuntimeError('Sources changed during build or pre-build witness missing. '
                           'Finish generator tests, then rerun build-windows.sh.')
    report = dict(schema=2, completed_utc=datetime.now(timezone.utc).isoformat(),
                  qemu=fingerprint(QEMU), **inputs, sources_stable_during_build=True,
                  version=subprocess.check_output([str(local_qemu(QEMU)), '--version'], text=True).strip(),
                  compiler=subprocess.check_output([gcc_executable(), '--version'], text=True).splitlines()[0],
                  scope='Local successful build provenance; integration results are separate reports')
    target = QEMU.parent/'z50-build.json'
    target.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(f'Build evidence: {target}; QEMU SHA256 {report["qemu"]["sha256"]}')


if __name__ == '__main__':
    main()
