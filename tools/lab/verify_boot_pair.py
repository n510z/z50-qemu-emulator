"""Record comparable real QEMU boot attempts for stock Z50 and video-v3."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    results = []
    for name in ('stock', 'video-v3'):
        prefix = 'boot-pair-' + name
        command = [sys.executable, str(ROOT / 'emulator/boot_z50.py'), '--image', name,
                   '--prefix', prefix, '--seconds', '30']
        completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding='utf-8', errors='replace')
        directory = ROOT / 'emulator/.local' / prefix
        report = json.loads((directory / 'boot.json').read_text(encoding='utf-8'))
        log = (directory / 'devices.log').read_text(encoding='utf-8', errors='replace')
        results.append(dict(image=name, launcher_exit=completed.returncode, boot=report,
                            unmodeled_accesses=[line for line in log.splitlines() if 'LAB_UNMODELED' in line],
                            log_sha256=hashlib.sha256(log.encode()).hexdigest(),
                            log_path=str(directory / 'devices.log')))
        print(name, 'checkpoint_reached=', report['checkpoint_reached'],
              'pc=', report.get('registers', {}).get('r15'), 'error=', report.get('error'), flush=True)
    binary = ROOT / 'emulator/.build/build/qemu-system-arm.exe'
    output = dict(qemu_binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  qemu_version='10.2.4 with experimental Z50 device model', results=results,
                  all_checkpoints_reached=all(result['boot']['checkpoint_reached'] for result in results),
                  native_menu_rendered=False, physical_camera_validated=False, video_encoding_tested=False)
    target = ROOT / 'reports/qemu-z50-boot-pair.json'
    target.write_text(json.dumps(output, indent=2), encoding='utf-8')
    print(target, flush=True)


if __name__ == '__main__':
    main()
