"""S164: insert the EX MCU bridge block into prepare_z50.py (idempotent)."""
from pathlib import Path
p = Path(r'Z:\proshivka\emulator\emulator\prepare_z50.py')
t = p.read_text(encoding='utf-8')
if 'S164 EX MCU co-simulation bridge' in t:
    raise SystemExit('already applied')
anchor = "            # Opt-in NOR model for the persistent 128 KiB below the payload\n"
assert t.count(anchor) == 1
block = (Path(__file__).with_name('bridge_block.txt')).read_text(encoding='utf-8')
p.write_text(t.replace(anchor, block + anchor), encoding='utf-8')
print('ok')
