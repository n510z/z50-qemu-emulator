# SPDX-License-Identifier: GPL-3.0-or-later
"""Photo-mode safety check for diagnostic EGs (S27+).

Static: every byte that differs from the hardware-run S24 lies in the S19
buffer-hook wrapper or the appended block, and the wrapper calls the logger
only after `ldrb r0,[r5]; cmp r0,#1; bne out` (state[0] == 1, movie mode).
Dynamic: boots the EG in full QEMU (default photo state), observes the
wrapper, logger/spawner and task entry for --seconds, and requires that the
boot checkpoint is reached and that neither spawner nor task runs. Live view
does not run in this QEMU, so the dynamic part shows boot/UI tasks are
unaffected, not that photo live view was exercised; the static gate covers that.
"""
import argparse
import json
from pathlib import Path
import sys

from session_z50 import Session
import record_probe
from guest_evidence import guest_fault_evidence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import build_z50 as b
import build_diag_s20 as s20
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

S24 = ROOT/'output/open-gate-s24/EG1630SS.BIN'


def static_check(raw, manifest):
    s24 = S24.read_bytes()
    logger = int(manifest['layout']['logger'], 16)
    diff = [i+b.BASE for i in range(len(s24)-2) if raw[i] != s24[i]]
    # Declared extra edits (e.g. S33-diag sensor-mode table bytes) are allowed only outside photo columns.
    declared = {int(x, 16) for x in manifest.get('changed_offsets', [])}
    outside = [hex(a) for a in diff if not s20.WRAP_AT <= a < s20.WRAP_AT+s20.WRAP_SIZE and a not in declared]
    outside += [hex(a) for a in declared for r in range(3) if MODE_TABLE+r*ROW <= a < MODE_TABLE+r*ROW+len(PHOTO_COLUMNS)]
    ins = list(Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(raw[s20.WRAP_AT-b.BASE:s20.WRAP_AT-b.BASE+s20.WRAP_SIZE], s20.WRAP_AT))
    text = [f'{i.mnemonic} {i.op_str}' for i in ins]
    # The movie gate must be the first thing after the S19 constant writes ('done:' label).
    try:
        gate = next(k for k in range(len(text)-2) if text[k] == 'ldrb r0, [r5]' and text[k+1] == 'cmp r0, #1'
                    and text[k+2].startswith('bne'))
    except StopIteration:
        gate = None
    blx = [k for k, t in enumerate(text) if t.startswith('blx')]
    logger_call = blx[-1] if blx else None
    return dict(changed_outside_wrapper=outside, appended_bytes=len(raw)-len(s24),
                movie_gate_index=gate, logger_call_index=logger_call,
                gate_before_logger=gate is not None and logger_call is not None and gate < logger_call,
                logger=hex(logger))


PHOTO_COLUMNS = range(0, 12)      # sensor-mode table columns of photo LV requests 0-4
MODE_TABLE, ROW = 0x119a9f2e, 0x18


def static_check_patch(raw, manifest):
    """Builds without a logger (table/byte patches): every changed byte vs the
    declared source is listed in the manifest, and none touches the sensor-mode
    columns used by photo live view."""
    source = Path(manifest['source_path']).read_bytes()
    if b.sha(source) != manifest['source_sha256']:
        raise ValueError('Source EG SHA mismatch')
    diff = [i+b.BASE for i in range(len(source)-2) if raw[i] != source[i]]
    declared = {int(x, 16) for x in manifest.get('changed_offsets', [])}
    photo = [hex(a) for a in diff for r in range(3) if MODE_TABLE+r*ROW <= a < MODE_TABLE+r*ROW+len(PHOTO_COLUMNS)]
    return dict(changed=[hex(a) for a in diff], undeclared=[hex(a) for a in diff if a not in declared],
                photo_columns_touched=photo, appended_bytes=len(raw)-len(source),
                gate_before_logger=True, changed_outside_wrapper=[] if not photo and set(diff) <= declared else ['see undeclared'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seconds', type=float, default=30)
    a = p.parse_args()
    raw = a.firmware.read_bytes()
    manifest = json.loads(a.firmware.with_suffix('.json').read_text(encoding='utf-8'))
    if manifest['sha256'] != b.sha(raw):
        raise ValueError('Firmware and manifest SHA mismatch')
    patch_only = 'layout' not in manifest
    s58 = manifest.get('step') == 'S58-diag'
    report = dict(firmware=str(a.firmware), firmware_sha256=b.sha(raw), patch_only=patch_only,
                  static=static_check_patch(raw, manifest) if patch_only or s58 else static_check(raw, manifest))
    if s58:
        import build_diag_s58
        expected, _ = build_diag_s58.build(Path(manifest['source_path']).read_bytes())
        report['static']['gate_before_logger'] = raw == expected
        report['static']['method'] = 'Exact rebuild of S58 movie gate; native photo equivalence covered by test_diag_s58'
    finish_trace = manifest.get('finish_trace')
    if finish_trace:
        if manifest['step'] in ('S107', 'S108'):
            import build_open_gate_s107 as finish_builder
        elif manifest['step'] in ('S114', 'S114-r1'):
            import build_open_gate_s114 as finish_builder
        elif manifest['step'] == 'S115':
            import build_open_gate_s115 as finish_builder
        elif manifest['step'] == 'S116':
            import build_open_gate_s116 as finish_builder
        elif manifest['step'] == 'S117':
            import build_open_gate_s117 as finish_builder
        elif manifest['step'] == 'S118':
            import build_open_gate_s118 as finish_builder
        elif manifest['step'] == 'S119':
            import build_open_gate_s119 as finish_builder
        elif manifest['step'] == 'S120':
            import build_open_gate_s120 as finish_builder
        elif manifest['step'] == 'S122':
            import build_open_gate_s122 as finish_builder
        elif manifest['step'] == 'S126':
            import build_open_gate_s126 as finish_builder
        elif manifest['step'] == 'S127':
            import build_open_gate_s127 as finish_builder
        elif manifest['step'] == 'S128':
            import build_open_gate_s128 as finish_builder
        elif manifest['step'] == 'S131':
            import build_open_gate_s131 as finish_builder
        elif manifest['step'] == 'S132':
            import build_open_gate_s132 as finish_builder
        elif manifest['step'] == 'S133':
            import build_open_gate_s133 as finish_builder
        elif manifest['step'] == 'S134':
            import build_open_gate_s134 as finish_builder
        elif manifest['step'] in ('S135', 'S135P'):
            import build_open_gate_s135 as finish_builder
        elif manifest['step'] == 'S136':
            import build_open_gate_s136 as finish_builder
        elif manifest['step'] == 'S137':
            import build_open_gate_s137 as finish_builder
        elif manifest['step'] == 'S138':
            import build_open_gate_s138 as finish_builder
        elif manifest['step'] == 'S139':
            import build_open_gate_s139 as finish_builder
        elif manifest['step'] == 'S143':
            import build_open_gate_s143 as finish_builder
        elif manifest['step'] == 'S144':
            import build_open_gate_s144 as finish_builder
        elif manifest['step'] == 'S121':
            import build_open_gate_s121 as finish_builder
        elif manifest['step'] == 'S121-r1':
            import build_open_gate_s121 as finish_builder_r1
            expected, _ = finish_builder_r1.build(imp0_cut=False)
            report['static']['gate_before_logger'] = raw == expected
            report['static']['method'] = 'Exact rebuild (S121-r1, no IMP0 cut)'
            finish_builder = None
        elif manifest['step'] == 'S121-r3':
            import build_open_gate_s121r3 as finish_builder_r3
            expected, _ = finish_builder_r3.build()
            report['static']['gate_before_logger'] = raw == expected
            report['static']['method'] = 'Exact rebuild (S121-r3, S107 deep chain at 3200)'
            finish_builder = None
        elif str(manifest['step']).startswith('S121-cw'):
            import build_open_gate_s121 as finish_builder_cw
            cw = int(str(manifest['step'])[7:])
            expected, _ = finish_builder_cw.build(imp0_cut=False, coded_width=cw)
            report['static']['gate_before_logger'] = raw == expected
            report['static']['method'] = f'Exact rebuild (S121-cw{cw}, no IMP0 cut)'
            finish_builder = None
        elif manifest['step'] == 'S106':
            import build_open_gate_s106 as finish_builder
        elif manifest['step'] == 'S105':
            import build_open_gate_s105 as finish_builder
        elif manifest['step'] == 'S104':
            import build_open_gate_s104 as finish_builder
        elif manifest['step'] == 'S103':
            import build_open_gate_s103 as finish_builder
        elif manifest['step'] == 'S101':
            import build_open_gate_s101 as finish_builder
        elif manifest['step'] == 'S100':
            import build_open_gate_s100 as finish_builder
        elif manifest['step'] == 'S99':
            import build_open_gate_s99 as finish_builder
        elif manifest['step'] == 'S96':
            import build_open_gate_s96 as finish_builder
        elif manifest['step'] == 'S93':
            import build_open_gate_s93 as finish_builder
        elif manifest['step'] == 'S92':
            import build_open_gate_s92 as finish_builder
        elif manifest['step'] in ('S91', 'S91-r1'):
            import build_open_gate_s91 as finish_builder
        elif manifest['step'] == 'S90-r1':
            import build_open_gate_s90r1 as finish_builder
        else:
            import build_open_gate_s90 as finish_builder
        if finish_builder is not None:
            expected, _ = finish_builder.build(True) if manifest['step'] in ('S91-r1', 'S108', 'S135P', 'S136') else finish_builder.build()
            report['static']['gate_before_logger'] = raw == expected
            report['static']['method'] = 'Exact rebuild; RAM trace gated by PRM1/FIN0; native unarmed equivalence tested separately'
    if patch_only:
        points = {s20.WRAP_AT: 'S19 buffer-hook wrapper (absent in this build: never expected)'}
    elif s58:
        points = {int(manifest['layout']['wrapper'],16): 'S19 buffer-hook wrapper',
                  int(manifest['layout']['logger'],16): 'logger spawner',
                  int(manifest['layout']['task'],16): 'logger task entry'}
    else:
        logger = int(manifest['layout']['logger'], 16)
        task = None
        for ins in Cs(CS_ARCH_ARM, CS_MODE_THUMB).disasm(raw[logger-b.BASE:logger-b.BASE+manifest['layout']['logger_bytes']], logger):
            if ins.mnemonic.startswith('push') and ins.address != logger:
                task = ins.address
                break
        points = {s20.WRAP_AT: 'S19 buffer-hook wrapper', logger: 'logger spawner', task: 'logger task entry'}
        points.pop(None, None)   # S20-style synchronous loggers have no task body
    if finish_trace:
        points = {int(finish_trace[key],16): f'finish {key} entry'
                  for key in ('main','metadata','drain') if key in finish_trace}
    hits = []
    def capture(r, regs):
        h = dict(stage=points.get(int(regs['r15'], 16), '?'), pc=regs['r15'], r1=regs['r1'])
        hits.append(h)
        return h
    record_probe.POINTS, record_probe.capture = points, capture
    s = Session(a.output.stem, firmware=a.firmware, sd_image=ROOT/'emulator/.local/sd-lab.img')
    report['directory'] = str(s.out)
    report['provenance'] = s.provenance
    report['scope'] = 'Static declared edits and QEMU boot observation only; no photo exposure, photo LV or physical rollback'
    report['camera_photo_verified'] = False
    try:
        s.run_to(0x100531bc, seconds=240)
        report['boot_checkpoint_reached'] = True
        record_probe.observe(s, a.seconds)
        if finish_trace:
            header = s.remote.memory(int(finish_trace['base'],16),16)
            report['finish_trace_header'] = header.hex()
            report['finish_trace_inactive'] = int.from_bytes(header[:4],'little') != int(finish_trace['magic'],16)
        report['outcome'] = 'completed'
    except Exception as e:
        report['outcome'], report['error'] = 'emulation_error', str(e)
        report.setdefault('boot_checkpoint_reached', False)
    finally:
        s.close()
    report['guest_faults'] = guest_fault_evidence(s.out)
    report['hits'] = hits[:50]
    report['wrapper_hits'] = sum(h['stage'] == 'S19 buffer-hook wrapper' for h in hits)
    report['logger_hits'] = sum(h['stage'] in ('logger spawner', 'logger task entry') for h in hits)
    st = report['static']
    report['photo_safe'] = (report['outcome'] == 'completed' and report['boot_checkpoint_reached']
                            and report['logger_hits'] == 0 and not report['guest_faults'].get('exceptions')
                            and not st['changed_outside_wrapper'] and st['gate_before_logger'])
    if finish_trace:
        report['photo_safe'] &= report.get('finish_trace_inactive',False)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('outcome', 'boot_checkpoint_reached', 'wrapper_hits', 'logger_hits', 'photo_safe')}))
    print(json.dumps(st))
    return 0 if report['photo_safe'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
