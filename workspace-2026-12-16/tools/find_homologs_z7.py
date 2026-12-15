"""Z7 C3.80 -> Z50 C2.60 homolog candidates for the z7-qemu live-view startup recipe.

Votes: every unique 10-byte window of the Z7 function body that occurs exactly
once in Z50 votes for (Z50 offset - window offset). PC-relative branches and
literals differ between images, so votes are a candidate ranking, not proof.
RAM operands are mapped through the literal pool of each accepted homolog.
"""
from collections import Counter
from pathlib import Path
import json
import struct

ROOT = Path(__file__).resolve().parents[1]
BASE = 0x10020000
Z7 = (ROOT / 'firmware/extracted/z7-eg-stock.bin').read_bytes()
Z50 = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()

# z7-qemu tools/interactive.py boot()/boot_shooting(), capture_diagnostics.py.
TARGETS = {
    'checkpoint_image_memory': 0x103f9ce2, 'image_memory_init': 0x10123432,
    'checkpoint_main_loop': 0x100531b8, 'power_report': 0x101f9cca,
    'system_state_init': 0x10058b90, 'checkpoint_power': 0x102699ec,
    'virtual_power_on': 0x101b493e, 'wait_app_service': 0x1005cbf8,
    'orientation_get': 0x101b331a, 'orientation_set': 0x101b4224, 'sleep_ms': 0x1017081e,
    'setting_get': 0x1015ba56, 'setting_set': 0x101d61ee, 'idle_seconds': 0x10090c7c,
    'mvd_schedule_reader': 0x102063e0, 'diag_setting_select': 0x101c9a5e,
    'correction_load': 0x101c9a2c, 'kept_data_notify': 0x101e2c4e,
    'shooting_mode_notify': 0x1005d4c0, 'shooting_param_notify': 0x1015ba4a,
    'default_calibration': 0x10122912, 'start_lv': 0x10521d84, 'key_press': 0x105230a6,
}
KNOWN_Z50 = {'kept_data_notify': 0x101e500e}  # established in OPEN-GATE-RU.md step 8


def votes(address, size=0x80, window=10):
    source = Z7[address - BASE:address - BASE + size]
    ballot = Counter()
    for j in range(0, len(source) - window, 2):
        needle = source[j:j + window]
        first = Z50.find(needle)
        if first >= 0 and Z50.find(needle, first + 1) < 0:
            ballot[first - j + BASE] += 1
    return ballot


def literals(image, address, size=0x100):
    """Thumb ldr-literal values used in [address, address+size)."""
    found = []
    for a in range(address, address + size, 2):
        h = struct.unpack_from('<H', image, a - BASE)[0]
        if (h & 0xf800) == 0x4800:
            la = ((a + 4) & ~3) + (h & 0xff) * 4
            found.append(struct.unpack_from('<I', image, la - BASE)[0])
    return found


def main():
    out = {}
    for name, address in TARGETS.items():
        ballot = votes(address)
        top = ballot.most_common(3)
        row = {'z7': hex(address), 'candidates': [{'z50': hex(a), 'votes': v} for a, v in top]}
        if top:
            z50 = top[0][0]
            row['z7_literals'] = [hex(v) for v in literals(Z7, address)[:12]]
            row['z50_literals'] = [hex(v) for v in literals(Z50, z50)[:12]]
        if name in KNOWN_Z50:
            row['known_z50'] = hex(KNOWN_Z50[name])
        out[name] = row
        print(f"{name:26s} z7={address:#x} -> {row['candidates'][:2]}")
    (ROOT / 'reports/z7-z50-homologs.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
