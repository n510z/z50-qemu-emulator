"""S164: run boot_health.py with an EX MCU frame variant, without editing z50_input.py.

Usage: python tools/s164-exmcu/run_variant.py VARIANT boot_health-args...
Variants patch z50_input.camera_status_env() in-process (QEMU only sees env vars).
"""
import os, runpy, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMU = HERE.parents[1]
sys.path.insert(0, str(EMU))
os.chdir(EMU)
import z50_input as zi  # noqa: E402

ORIG = zi.camera_status_env


def status(fields):
    body = bytearray(0x6a)
    body[0] = 3
    for off, val in fields.items():
        body[off] = val
    return bytes(body)


ON = dict(zi.CAMERA_STATUS)            # 0x0f=1 (switch on at power-on, camera journal 2026-11-18)
OFF = {k: v for k, v in ON.items() if k != 0x0f}


def frames(extra):
    base = zi.boot_frames_env()
    tail = ';'.join(f'{d}:{c}:{r}:{b.hex()}' for d, c, r, b in extra)
    return base + (';' + tail if tail else '')


def variant(name):
    env = ORIG()
    if name == 'baseline':
        return env
    if name == 'edge':
        # Z6II recipe: the first status says OFF, the power-on comes from the OFF->ON edge.
        env['Z50_EXMCU_SYSTEM_PUSH'] = status(OFF).hex()
        env['Z50_EXMCU_BOOT_FRAMES'] = frames([(300, 1, 2, status(ON))])
        return env
    if name == 'edge-toggle':
        # edge + six later statuses that change (the GUI waits for a status *change*).
        env['Z50_EXMCU_SYSTEM_PUSH'] = status(OFF).hex()
        seq = [(300, 1, 2, status(ON))]
        for i in range(6):
            f = dict(ON); f[0x68] = 1 if i % 2 else 0
            seq.append((2000, 1, 2, status(f)))
        env['Z50_EXMCU_BOOT_FRAMES'] = frames(seq)
        return env
    if name == 'repeat':
        # no edge: the same ON status repeated, to separate "edge" from "any second status".
        env['Z50_EXMCU_BOOT_FRAMES'] = frames([(300, 1, 2, status(ON)), (2000, 1, 2, status(ON))])
        return env
    if name == 'bridge':
        # Real MCU firmware over tools/s164-exmcu/bridge.py: no hypothesis replies at all.
        for k in ('Z50_EXMCU_SYSTEM', 'Z50_EXMCU_SYSTEM_STATUS', 'Z50_EXMCU_SYSTEM_PUSH', 'Z50_EXMCU_BOOT_FRAMES'):
            env.pop(k, None)
        env['Z50_EXMCU_BRIDGE'] = os.environ.get('S164_BRIDGE_PORT', '47150')
        env['Z50_EXMCU_BRIDGE_STEP'] = os.environ.get('S164_BRIDGE_STEP', '10')
        return env
    raise SystemExit(f'unknown variant {name}')


name = sys.argv[1]
env = variant(name)
zi.camera_status_env = lambda: env
print('S164 variant', name, {k: (v[:80] + '...' if len(v) > 80 else v) for k, v in env.items()}, flush=True)
sys.argv = ['boot_health.py'] + sys.argv[2:]
runpy.run_path(str(EMU / 'boot_health.py'), run_name='__main__')
