"""S84: universal 4K video build - pipeline parameters written live over USB, no reflash per trial.

Base S82c (working width 4000: S70R debugger, S73 FEE3 + T2 b hook, S76 release snapshot, S79 prestart,
S82 wide IMP journal). EG is read-only for the CPU, so consumers are hooked to read a RAM parameter block
P = 0xd038c000 (pool 0x1f RAM right after the S82 journal) while P+0 == 'PRM1':
  T1 lookup   0x10100efa(type)  -> record ptr; stock 4K record 0x1136d14c -> P+0x100 (0x178 B)   flag 1
  T2 lookup   0x10100f24(type)  -> record ptr; stock 4K record 0x1136e0c8 -> P+0x300 (0x94 B)    flag 2
  size table  0x101e6118 / 0x101e6122 (code 2 = 4K)  -> P+0x400 / P+0x404 ({u16 W, u16 H})        flag 4
  buffer desc 0x101245da (4K-record branch of 0x101244aa: stride/W/H 6000/4000/2268) -> P+8/+0xa/+0xc flag 8
  single IMP  0x100ac084 (S81 hook: dual decision 0 while OVR 'OVRT' and OVR+0x28 'SING')
Hit counters P+0x14 (T1), +0x18 (T2), +0x1c (size), +0x20 (buffer). Each hook re-implements the original
function or branch; without the magic its result equals stock. The ISP row table is scatter-copied to RAM
at boot (EG 0x11e07dc4 -> 0xc18fa7b0, QEMU-verified), so row 5 (0xc18fa850) is changed by a plain write.
FEE5 (94FD, movie-gated like FEE3): one word at an address inside P or the ISP row copy.
The frame-size literal (0xcfa440) is not hooked: it only sizes buffers, and widths <= 4000 fit.
Downstream widths (encoder 3840) are stock. Values are read when the pipeline is configured, i.e. set them
before StartMovieRecord. Unverified on hardware.
"""
import argparse, binascii, json, struct
from pathlib import Path
import build_z50 as b
import build_usb_debug_s69 as dbg
import build_open_gate_s73 as s73
import build_open_gate_s81 as s81
from build_diag_s20 import call
from build_usb_debug_s70r import dispatch_code, GATE_SETTING
from video_profiles_lab import assemble, constant

SOURCE = b.ROOT/'output/open-gate-s82c/EG1630UP.BIN'
EXPECTED = '43a443a0935f0ee18bff1243807b41256ac0a2ad99a8ead4cdac5677ac977bdb'
P, P_LEN, P_MAGIC = 0xd038c000, 0x1000, 0x314d5250          # 'PRM1'
ISP_ROWS, ISP_ROWS_LEN = 0xc18fa7b0, 0xc0
CODE_WRITE = 0xFEE5
OP_FD_BEGIN = 0x11387ff0
TABLE_LIT = 0x101012fc                                       # literal of both lookups: T1/T2 pair table
SIZE_LIT = 0x101e632c                                        # literal of both size accessors
T1_FN, T2_FN, T1_STOCK, T2_STOCK = 0x10100efa, 0x10100f24, 0x1136d14c, 0x1136e0c8
SIZE1, SIZE2 = 0x101e6118, 0x101e6122
BUF_AT, BUF_RESUME = 0x101245da, 0x101245fa
HELPER = 0x10100ecc
FLAG_T1, FLAG_T2, FLAG_SIZE, FLAG_BUF = 1, 2, 4, 8
OFF = dict(flags=4, stride=8, width=0xa, height=0xc, hit_t1=0x14, hit_t2=0x18, hit_size=0x1c, hit_buf=0x20,
           t1=0x100, t2=0x300, size1=0x400, size2=0x404)
NOP = bytes.fromhex('00bf')
JUMP = bytes.fromhex('dff800f0')                             # ldr.w pc,[pc,#0] (at a 4-aligned address)


def armed_check(flag, out):
    """r1 = P; branch to `out` unless magic and flag set. Clobbers r2, r3."""
    return (f"{constant('r1', P)}ldr r2,[r1];{constant('r3', P_MAGIC)}cmp r2,r3;bne {out};"
            f"ldr r2,[r1,#{OFF['flags']}];tst r2,#{flag};beq {out};")


def bump(off):
    return f'ldr r2,[r1,#{off}];adds r2,#1;str r2,[r1,#{off}];'


def lookup_code(at, table, t2):
    """Re-implementation of 0x10100efa / 0x10100f24 plus the shadow substitution."""
    if t2:
        index = 'add.w r2,r0,r0,lsl #2;ldr r1,[r1];add.w r0,r2,r0,lsl #5;add.w r0,r1,r0,lsl #2;'
        flag, stock, shadow, hit = FLAG_T2, T2_STOCK, OFF['t2'], OFF['hit_t2']
    else:
        index = 'rsb r2,r0,r0,lsl #4;ldr r1,[r1];add.w r0,r2,r0,lsl #5;add.w r0,r1,r0,lsl #3;'
        flag, stock, shadow, hit = FLAG_T1, T1_STOCK, OFF['t1'], OFF['hit_t1']
    return assemble(f'''
        push {{r3,r4,r12,lr}};mov r4,r0;
        {constant('r12', HELPER | 1)}blx r12;
        {constant('r1', table)}adds.w r1,r1,r4,lsl #3;beq zero;
        ldr r2,[r1,#4];cmp r2,r0;ble zero;
        {index}b post;
        zero:movs r0,#0;
        post:
        {armed_check(flag, 'out')}
        {constant('r3', stock)}cmp r0,r3;bne out;
        addw r0,r1,#{shadow};{bump(hit)}
        out:pop {{r3,r4,r12,pc}};''', at)


def size_code(at, base, shadow):
    return assemble(f'''
        push {{r2,r3}};
        {constant('r1', base)}add.w r0,r1,r0,lsl #2;
        {armed_check(FLAG_SIZE, 'out')}
        {constant('r3', base + 8)}cmp r0,r3;bne out;
        addw r0,r1,#{shadow};{bump(OFF['hit_size'])}
        out:pop {{r2,r3}};bx lr;''', at)


def buffer_code(at):
    # Branch state: r4 = descriptor; r3 is dead on this path, r12 is restored by the function's pop.
    return assemble(f'''
        {constant('r3', P)}ldr r0,[r3];{constant('r1', P_MAGIC)}cmp r0,r1;bne stock;
        ldr r0,[r3,#{OFF['flags']}];tst r0,#{FLAG_BUF};beq stock;
        ldrh r2,[r3,#{OFF['stride']}];ldrh r1,[r3,#{OFF['width']}];ldrh r0,[r3,#{OFF['height']}];
        ldr r12,[r3,#{OFF['hit_buf']}];add r12,r12,#1;str r12,[r3,#{OFF['hit_buf']}];b store;
        stock:movw r2,#6000;movw r1,#4000;movw r0,#2268;
        store:strh r2,[r4,#2];strh r1,[r4,#4];
        {constant('r12', BUF_RESUME | 1)}bx r12;''', at)


def write_code(at):
    """FEE5: [param2] = param3, param2 word-aligned inside P or the ISP row RAM copy; movie-gated."""
    return assemble(f'''
        push {{r4,r5,r6,lr}};sub sp,#0x20;mov r4,r1;ldr r5,[r4,#0x10];ldr r6,[r4,#0x14];
        movs r0,#0;str r0,[sp,#8];str r0,[sp,#0xc];str r0,[sp,#0x10];
        str r0,[sp,#0x14];str r0,[sp,#0x18];
        {dbg.gate_code(setting=GATE_SETTING)}cmp r0,#1;bne gatefail;
        ands r0,r5,#3;cmp r0,#0;bne parmfail;
        {constant('r0', P)}subs r0,r5,r0;{constant('r1', P_LEN)}cmp r0,r1;blo ok;
        {constant('r0', ISP_ROWS)}subs r0,r5,r0;cmp r0,#{ISP_ROWS_LEN};bhs parmfail;
        ok:str r6,[r5];ldr r1,[r5];
        str r5,[sp,#0xc];str r1,[sp,#0x10];
        {constant('r0', dbg.OK)}str r0,[sp,#8];b send;
        gatefail:str r0,[sp,#0xc];{constant('r0', dbg.ERR_GATE)}str r0,[sp,#8];b send;
        parmfail:{constant('r0', dbg.ERR_PARAM)}str r0,[sp,#8];str r5,[sp,#0xc];
        send:mov r0,r4;{constant('r1', dbg.OK)}movs r2,#5;add r3,sp,#8;movs r6,#0;str r6,[sp];
        {call(dbg.SEND_RESP)}
        movs r0,#0;add sp,#0x20;pop {{r4,r5,r6,pc}};''', at)


def hook_bytes(source, at, length, target):
    """nop pad to a 4-aligned ldr.w pc,[pc] + literal; `length` original bytes are replaced."""
    pad = NOP if at & 2 else b''
    new = pad + JUMP + struct.pack('<I', target | 1)
    if len(new) > length:
        raise ValueError(f'Hook at {at:#x} needs {len(new)} > {length} bytes')
    new += NOP * ((length - len(new)) // 2)
    return b.Edit(at-b.BASE, source[at-b.BASE:at-b.BASE+length], new, f'hook {at:#x}')


def word(source, at):
    return struct.unpack_from('<I', source, at-b.BASE)[0]


def build():
    source = SOURCE.read_bytes()
    if b.sha(source) != EXPECTED or binascii.crc_hqx(source, 0):
        raise ValueError('Require exact S82c')
    previous = json.loads(SOURCE.with_suffix('.json').read_text(encoding='utf8'))
    s73_fd = int(previous['debug_layout']['s73_dispatch_fd'], 0)
    checks = {T1_FN: '10b50446', T2_FN: '10b50446', SIZE1: '8449283101eb8000', SIZE2: '8249343101eb8000',
              BUF_AT: '41f27072', s81.DECIDE: s81.OLD.hex()+'1a29'}
    for at, hexs in checks.items():
        got = source[at-b.BASE:at-b.BASE+len(hexs)//2].hex()
        if got != hexs:
            raise ValueError(f'Unexpected code at {at:#x}: {got}')
    if word(source, OP_FD_BEGIN) != s73_fd | 1:
        raise ValueError('94FD begin slot does not hold the S73 dispatcher')
    table, size_base = word(source, TABLE_LIT), word(source, SIZE_LIT)
    body = source[:-2]; start = (b.BASE+len(body)+3) & ~3
    blobs, layout = [], {}

    def emit(name, factory):
        at = start + sum(map(len, blobs)); layout[name] = at; blobs.append(dbg.pad4(factory(at)))
    emit('t1', lambda at: lookup_code(at, table, False))
    emit('t2', lambda at: lookup_code(at, table+0x88, True))
    emit('size1', lambda at: size_code(at, size_base+0x28, OFF['size1']))
    emit('size2', lambda at: size_code(at, size_base+0x34, OFF['size2']))
    emit('buffer', buffer_code)
    emit('decide', s81.decide_code)
    emit('write', write_code)
    emit('dispatch_fd', lambda at: dispatch_code(at, [(CODE_WRITE, layout['write'])], s73_fd | 1))
    append = bytes(start-b.BASE-len(body)) + b''.join(blobs)
    edits = [hook_bytes(source, T1_FN, 10, layout['t1']), hook_bytes(source, T2_FN, 8, layout['t2']),
             hook_bytes(source, SIZE1, 8, layout['size1']), hook_bytes(source, SIZE2, 10, layout['size2']),
             hook_bytes(source, BUF_AT, 10, layout['buffer']), hook_bytes(source, s81.DECIDE, 8, layout['decide']),
             b.Edit(OP_FD_BEGIN-b.BASE, struct.pack('<I', s73_fd | 1), struct.pack('<I', layout['dispatch_fd'] | 1),
                    '94FD begin -> FEE5 dispatcher')]
    image, patch = b.apply_patch(source, edits, append, expected_sha256=EXPECTED, base=b.BASE,
                                 capacity=len(body)+len(append))
    allowed = {e.offset+i for e in edits for i in range(len(e.expected))}
    changed = {i for i in range(len(body)) if body[i] != image[i]}
    if not changed <= allowed or binascii.crc_hqx(image, 0):
        raise ValueError('Invalid output changes or CRC')
    report = dict(previous); report.update(patch)
    report.update(step='S84', base='S82c EG1630UP', source_path=str(SOURCE), source_sha256=EXPECTED,
                  base_sha256=EXPECTED, sha256=b.sha(image), size=len(image), camera_verified=False,
                  open_gate_verified=False,
                  debug_layout=dict(previous['debug_layout'], **{f's84_{k}': hex(v) for k, v in layout.items()}),
                  changed_offsets=sorted(set(previous['changed_offsets']) | {hex(b.BASE+i) for i in changed}),
                  live_params=dict(block=hex(P), length=hex(P_LEN), magic=hex(P_MAGIC), offsets={k: hex(v) for k, v in OFF.items()},
                                   flags=dict(t1=FLAG_T1, t2=FLAG_T2, size=FLAG_SIZE, buffer=FLAG_BUF),
                                   stock=dict(t1=hex(T1_STOCK), t2=hex(T2_STOCK), size_table=hex(size_base)),
                                   isp_rows_ram=hex(ISP_ROWS), write_code=hex(CODE_WRITE),
                                   single_imp="OVR 'OVRT' + OVR+0x28 'SING' (S81)"))
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    out = a.output.resolve()
    if not out.is_relative_to(b.ROOT.resolve()): p.error('Output outside workspace')
    if out.exists() or out.with_suffix('.json').exists(): p.error('Refusing overwrite')
    image, report = build(); out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f: f.write(image)
    with out.with_suffix('.json').open('x', encoding='utf8') as f: json.dump(report, f, indent=2)
    print(json.dumps(dict(file=str(out), sha256=report['sha256'], bytes=len(image), layout=report['debug_layout'].get('s84_t1'))))


if __name__ == '__main__': main()
