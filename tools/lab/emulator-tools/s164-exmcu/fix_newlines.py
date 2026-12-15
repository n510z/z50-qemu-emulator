from pathlib import Path
BS = chr(92); Q = chr(34)
p = Path(r'Z:\proshivka\emulator\emulator\prepare_z50.py'); t = p.read_text(encoding='utf-8')
i = t.index('            # S164 EX MCU co-simulation bridge'); j = t.index('            # Opt-in NOR model for the persistent 128 KiB below the payload')
blk = t[i:j]
single, double = BS + 'n' + Q, BS + BS + 'n' + Q
blk = blk.replace(double, '\0').replace(single, double).replace('\0', double)
print('single left:', blk.replace(double, '').count(single))
p.write_text(t[:i] + blk + t[j:], encoding='utf-8')
