"""Rebuild qemu-system-arm.exe after a change to hw/arm/nikon-z50-display.c without meson regeneration:
the build dir was configured on the host (C:/Users/admin/..., C:/msys64), so ninja always wants to
regenerate. Writes compile.sh (one object) and link.rsp + link.sh with host paths mapped to this VM."""
import re, shlex
from pathlib import Path

B = Path(r'Z:/proshivka/emulator/emulator/.build/build')
MAP = [('C:/Users/admin/Desktop/emulator/emulator/.build', 'Z:/proshivka/emulator/emulator/.build'),
       ('C:/msys64', 'C:/Users/user/Desktop/emulator/.toolchain/msys64')]


def fix(s):
    for a, b in MAP:
        s = s.replace(a, b)
    return s


text = (B / 'build.ninja').read_text(encoding='utf-8', errors='replace')
# join continuation lines
text = re.sub(r'\$\n\s*', '', text)
lines = text.split('\n')


def block(prefix):
    for i, l in enumerate(lines):
        if l.startswith(prefix):
            vars_ = {}
            j = i + 1
            while j < len(lines) and lines[j].startswith(' '):
                k, _, v = lines[j].strip().partition(' = ')
                vars_[k] = v
                j += 1
            return l, vars_
    raise SystemExit('not found: ' + prefix)


obj = 'libqemu-arm-softmmu.a.p/hw_arm_nikon-z50-display.c.obj'
head, v = block(f'build {obj}:')
src = head.split(':', 1)[1].split('||')[0].split()[1]
compile_cmd = f'cc -m64 {fix(v["ARGS"])} -MD -MQ {obj} -MF {obj}.d -o {obj} -c {src}'
(B / 'z50-compile.sh').write_text('set -e\n' + compile_cmd + '\n', encoding='utf-8', newline='\n')

head, v = block('build qemu-system-arm.exe:')
rule_and_inputs = head.split(':', 1)[1].split('|')[0].split()
inputs = rule_and_inputs[1:]
rsp = ' '.join(inputs) + ' ' + fix(v.get('LINK_ARGS', ''))
(B / 'z50-link.rsp').write_text(rsp, encoding='utf-8', newline='\n')
(B / 'z50-link.sh').write_text('set -e\ncc -m64 -o qemu-system-arm.exe @z50-link.rsp\n', encoding='utf-8', newline='\n')
print('rule', rule_and_inputs[0], 'inputs', len(inputs))
print('compile:', compile_cmd[:300])
print('link args:', fix(v.get('LINK_ARGS', ''))[:400])
