"""Read-only attempt to recover S79 pre-activation snapshot and IRQ journal after a PTP abort.

Uses only FEE1/FEE2 (no data phase, no writes). If the camera PTP stack is hung the
first command times out; the parent process kills the worker and records that.
"""
import argparse, json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

RANGES = [('override', 0xd0396000, 0x40), ('prestart', 0xd03960c0, 0x40),
          ('release_snapshot', 0xd0396100, 0x40), ('irq_log', 0xd0396b00, 0x280)]


def worker(out):
    from z50_ptp import WpdCamera
    from z50_debug import DebugClient
    result = dict(started=time.time(), read_only=True, blocks={})
    with WpdCamera(require_vid='vid_04b0&pid_0444') as camera:
        client = DebugClient(camera)
        client.ram_via_words = True
        result['probe'] = client.probe()
        for name, addr, n in RANGES:
            try:
                data = b''.join(client.words(a) for a in range(addr, addr + n, 16))
                (out.parent / f'{name}.bin').write_bytes(data)
                result['blocks'][name] = dict(address=hex(addr), length=n, hex=data.hex())
            except Exception as exc:
                result['blocks'][name] = dict(address=hex(addr), error=repr(exc))
                break
    out.write_text(json.dumps(result, indent=1), encoding='utf8')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--timeout', type=float, default=40)
    p.add_argument('--worker', action='store_true')
    a = p.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.worker:
        worker(a.out)
        return
    child = subprocess.Popen([sys.executable, __file__, '--worker', '--out', str(a.out)])
    try:
        code = child.wait(timeout=a.timeout)
    except subprocess.TimeoutExpired:
        child.kill()
        a.out.write_text(json.dumps(dict(outcome='timeout', read_only=True, timeout=a.timeout)), encoding='utf8')
        print('timeout: camera PTP did not answer')
        sys.exit(2)
    print('worker exit', code)
    sys.exit(code)


if __name__ == '__main__':
    main()
