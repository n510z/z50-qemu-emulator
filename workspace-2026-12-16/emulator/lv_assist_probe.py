# SPDX-License-Identifier: GPL-2.0-or-later
"""Z50 port of WonderLantern z7-qemu's assisted live-view startup (boot_shooting).

Every step is an explicit debugger fixture through storage_probe.py. Z7 C3.80
addresses were mapped to Z50 C2.60 with tools/find_homologs_z7.py and checked by
side-by-side disassembly (see research/OPEN-GATE-RU.md step 15). Requires the
opt-in NOR model (Z50_NOR_FLASH=1): the setting writers save bank 8 to flash.
A returned StartLV is NOT live view; only RAW/ISP transfers would show that.
"""
from pathlib import Path
import argparse
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
# z7-qemu's report gives Z50 power mode 3 (no capture; CaptureService answers without FrontEnd).
# 0x1006bb7e yields mode 1 when msg[1] == 0, msg[0xc] & 1 and msg[0x14] == 2 (step 19 hypothesis:
# power-on into shooting). Only those bytes differ from the z7-qemu report.
SYSTEM_REPORT = '000000000200000000000000010000000000000002000000000000000000000000000000'
POWER = '00020000' + '00' * 44   # Z50 power struct 0xc1f94b84 is zero after boot; Z7 ORs 0x200
APPCTL = '0xc181b090'

# (label, Z7 C3.80 function, Z50 call, payload hex or None, evidence)
RECIPE = [
    ('power report (0x38 bytes, flag 8)', '0x101f9cca', '0x101acbbc:S', '00' * 64, 'semantic analogue, NOT byte homolog'),
    ('system state 0x03040002', '0x10058b90', '0x10058e04:0x03040002,S', SYSTEM_REPORT, 'homolog, same APPCTL literals'),
    ('virtual power bit 0x200', '0x101b493e', '0x101acb5a:S', POWER, 'byte-identical body'),
    ('disable MVD schedule', 'RAM 0xa18fb73c', '0x10173018:0xc18fbee4,0x80', None, 'reader 0x102063e0 -> 0x102064d8'),
    ('bank-8 byte 0x3dc := 1', '0x101c9a5e', '0x101c3cfc:0x3dc,1', None, 'manual match (auto vote was wrong)'),
    ('bank-8 byte 0x3dd := 1', '0x101c9a5e', '0x101c3cfc:0x3dd,1', None, 'manual match'),
    ('bank-8 byte 0x29e read', '0x101c9a2c', '0x101c3cdc:0x29e', None, 'manual match'),
    ('bank-8 byte 0x29e := 1', '0x101c9a5e', '0x101c3cfc:0x29e,1', None, 'manual match'),
    ('KeptData ready 0x03020008', '0x101e2c4e', '0x101e500e:0x03020008,0', None, 'homolog, = OPEN-GATE step 8'),
    # z7-qemu passes 2; on Z50 value 2 leads to mode request 3 and power state 8 (no LV);
    # 0 leads to state 2 and a capture start (step 19).
    ('shooting mode notify 0x05040016', '0x1005d4c0', f'0x1005da10:{APPCTL},0x05040016,0', None,
     'homolog, same jump table; argument 0 (Z50), not 2 (Z7)'),
    ('property 0x1a0c := 1 (Z7 0x180c)', '0x101d61ee', '0x1041e100:0x1a0c,1', None, 'ID mapped by 4 code sites'),
    ('default calibration branch', '0x10122912', '0x101209b8:0', None, 'pattern + mapped literal 0xc18faf34'),
    # Z50 0x1012060c: ptr = *(0xc18faf34+0x14); version = (b[+0xe0014]<<4) | (b[+0xe0015]>>4);
    # accepted only == 0x23 (error 0x400 below 9, 0x200 otherwise). The bank data comes
    # from NOR flash 0x13e80000 (resource 0x3b), absent in the emulator, so the loaded
    # RAM copy holds erased bytes. z7-qemu interactive.py applies the byte-level analog
    # (0x0470 at ptr+0xbe014, expected 0x47) as its sensor-version-fixture. 0x23 bytes = 02 30.
    ('sensor version := 0x23 (RAM fixture)', 'interactive.py M(ptr+0xbe014)=0470',
     'ramwrite:0xc18faf48:0xe0014:0230', None,
     'native check 0x1012060c disassembled; bytes are a HYPOTHESIS for absent bank data'),
    # ORDER MATTERS (OPEN-GATE step 16): 0x02000001 enters power state 1, whose
    # entry posts event (1, 0) only if APPCTL+0x2b0 != 0 and ready +0x2f8 & 3 == 3;
    # 0x10058c08 then clears LV inhibit bit 0x2 (index 0) because mode +0x138 == 1.
    ('wait application service', '0x1005cbf8', f'0x1005d136:{APPCTL},0', None,
     'homolog; sends APPCTL 0x02000001 AFTER capture readiness'),
    # Native path: MCU reply id 0xd (request 12, decoder 0x10244492) should post
    # event 0x12 whose handler 0x101fb158-region calls 0x101f688e -> byte+2 := 2.
    # That delivery is not observed in emulation, so the state is set directly as
    # a DIAGNOSTIC fixture: the action-3 handler 0x101f7134 rejects with 0x1e
    # unless byte+2 == 2 and byte+5 == 0. This fakes "capture service idle".
    ('capture service state := 2 (diagnostic)', 'native 0x101f81aa via event 0x12',
     'ramwrite:0xc18c0e1e:02', None,
     'HYPOTHESIS short-circuit; replaces unverified event 0x12 delivery'),
    ('StartLV', '0x10521d84', '0x10535f2c:S,0,S+0x10', '00' * 32, 'homolog, calls 0x101f7052'),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', default=str(ROOT / 'output/install-safe/EG1630SD.BIN'))
    p.add_argument('--prefix', default='lv-assist')
    p.add_argument('--output', required=True)
    p.add_argument('--trace-mmio', action='store_true')
    p.add_argument('--seconds', type=float, default=4)
    p.add_argument('--point', action='append', default=[], help='additional observed instruction address')
    p.add_argument('--dump', action='append', default=[], help='additional final ADDR:LEN memory dump')
    p.add_argument('--resource', action='append', default=[], help='save a native resource buffer, e.g. 0x3b')
    p.add_argument('--device-env', action='append', default=[], help='explicit diagnostic model NAME=VALUE')
    p.add_argument('--init-image-memory', action='store_true', help='include the early image-memory initialization fixture')
    p.add_argument('--honest-wait', type=float, default=0,
                   help='replace the diagnostic state:=2 write with a free run of N seconds (native event 0x12)')
    args = p.parse_args()
    recipe = list(RECIPE)
    if args.honest_wait:
        index = next(i for i, r in enumerate(recipe) if r[2] == 'ramwrite:0xc18c0e1e:02')
        recipe[index] = (f'free run {args.honest_wait:g} s (native event 0x12)', 'none',
                         f'wait:{args.honest_wait:g}', None, 'no state written; observes 0x101f688e')
    # Snapshots right before StartLV: APPCTL power state (+0x138) and the capture service byte.
    recipe[-1:-1] = [('pre-StartLV APPCTL', 'none', f'dump:{APPCTL}:0x300', None, 'read only'),
                     ('pre-StartLV service', 'none', 'dump:0xc18c0e1c:0x20', None, 'read only')]
    if Path(args.output).exists():
        p.error('Output exists; choose a new evidence file')
    command = [sys.executable, str(ROOT / 'emulator/storage_probe.py'), '--firmware', args.firmware,
               '--device-env', 'Z50_EXMCU_TEST_DEVICE=1', '--device-env', 'Z50_EXMCU_SYSTEM=1',
               '--device-env', 'Z50_NOR_FLASH=1',
               # Z30-inherited diagnostic peers: MCU capture sync (GPIO 0x04282018 bit 8 -> 0x04282014
               # bit 7, IRQ 65, 100 us) and periodic TG edges. Hypotheses, logged by QEMU.
               '--device-env', 'Z50_EXMCU_CAPTURE_SYNC_TEST=1', '--device-env', 'Z50_TG_PERIODIC_TEST=1',
               '--point', '0x10535f44', '--point', '0x1005ea8e', '--point', '0x101f7ffa',
               '--dump', f'{APPCTL}:0x300', '--dump', '0xc181b368:0x10', '--dump', '0xc18c0e1c:0x20',
               '--dump', '0xc18faf34:0x30',
               '--seconds', str(args.seconds), '--call-wait', '1', '--task-stacks',
               '--prefix', args.prefix, '--output', args.output]
    if args.trace_mmio:
        command.append('--trace-mmio')
    if args.init_image_memory:
        command.append('--init-image-memory')
    for option, values in [('--point', args.point), ('--dump', args.dump),
                           ('--device-env', args.device_env), ('--resource', args.resource)]:
        for value in values:
            command += [option, value]
    for _, _, call, payload, _ in recipe:
        command += ['--call-with', call + '@01', '--call-payload', payload or '00']
    code = subprocess.call(command, stdout=subprocess.DEVNULL)
    report = json.loads(Path(args.output).read_text(encoding='utf-8'))
    appctl = bytes.fromhex(report.get('dumps', {}).get(APPCTL, '00' * 0x300))
    fixtures = report.get('debugger_fixtures', [])
    pre = {f['call']: f.get('readback', '') for f in fixtures if f.get('call', '').startswith('dump:')}
    pre_appctl = bytes.fromhex(pre.get(f'dump:{APPCTL}:0x300', ''))
    summary = {
        'emulation_error': report.get('emulation_error'),
        'guest_faults': report.get('guest_faults'),
        'steps': [{'label': r[0], 'z7': r[1], 'z50_call': r[2], 'evidence': r[4], 'result': f['result']}
                  for r, f in zip(recipe, fixtures)],
        'pre_startlv_power_state_0x138': pre_appctl[0x138] if pre_appctl else None,
        'pre_startlv_service_0xc18c0e1c': pre.get('dump:0xc18c0e1c:0x20'),
        'native_state2_writer_0x101f688e_hits': sum(h.get('pc') == '0x101f688e'
                                                    for f in fixtures
                                                    for h in f.get('hits', []) + f.get('hits_after', [])),
        'capture_ready_appctl_2f8': appctl[0x2f8:0x2fc].hex(),
        'lv_inhibit_mask_0xc181b368': report.get('dumps', {}).get('0xc181b368'),
        'start_camera_live_view_r0': [h.get('r0') for f in report.get('debugger_fixtures', [])[-1:]
                                      for h in f['hits'] + f['hits_after'] if h.get('pc') == '0x10535f44'],
        'sensor_version_fixture': [f for f in report.get('debugger_fixtures', [])
                                   if f.get('call', '').startswith('ramwrite:')],
        'live_view_verified': False,
        'unmodeled': report.get('unmodeled'),
    }
    report['lv_assist_summary'] = summary
    Path(args.output).write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=1))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
