from pathlib import Path
BS = chr(92)
p = Path(r'Z:\proshivka\emulator\emulator\prepare_z50.py'); lines = p.read_text(encoding='utf-8').split('\n')
i = next(k for k, l in enumerate(lines) if 'static bool z50_exmcu_bridge_io(Z50LabState' in l and l.lstrip().startswith("edits["))
old = "edits['static void z50_exmcu_packet(Z50LabState *s)" + BS + "n{" + BS + "n'] = "
new = "edits['/* Z50_EXMCU_BOOT_FRAMES = \"delay_ms:channel:route:hexbody;...\" - the delay of" + BS + "n'] = "
assert old in lines[i], (old, lines[i][:90])
lines[i] = lines[i].replace(old, new)
for k in range(i, i + 200):
    if lines[k] == 'static void z50_exmcu_packet(Z50LabState *s)' and lines[k+1] == '{' and lines[k+2] == "'''":
        lines[k:k+2] = ['/* Z50_EXMCU_BOOT_FRAMES = "delay_ms:channel:route:hexbody;..." - the delay of']
        break
else:
    raise SystemExit('tail not found')
p.write_text('\n'.join(lines), encoding='utf-8')
print('ok')
