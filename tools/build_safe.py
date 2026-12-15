# SPDX-License-Identifier: GPL-3.0-or-later
"""Z50 C2.60 "safe ladder": data-only builds to isolate the v7 recording failure.

v6/v7 stop movie recording on a real Z50 while official C2.60 records. v7 ran
appended code inside the native record reader 0x103543c4, which the movie
remaining-time path (0x10275b0c) calls continuously in live view, and offered
quality value 2, which the stock recorder (0x102556c8) never assigns. These
builds contain NO code, NO appended payload, NO menu change and NO value 2:
only table words the stock code already reads, so each step tests one thing.

  S0  stock EG, byte-identical (control: does module-only flashing record?)
  S1  ordinary movie limit 29:59 -> 60:00 (duration table only)
  S2  S1 + higher 1080p "high" bitrates (mode table only; 4K stays stock)
  S3  limit 35:00 only. On hardware S1 (60:00) stopped or never started in
      every mode, like v7. 2147 s is the largest duration whose microsecond
      count fits a signed 32-bit int; 29:59 fits, 60:00 does not. S3 stays
      below it to test that hypothesis.
  S4  Nikon's own Z30 125-minute configuration. S3 failed too, but recorded
      when the card had only ~5 minutes free: the time cap fails only when it
      is the binding limit. 0x1026ee52 reads a second per-mode table
      (0x11383104, "files per recording") that stays at the 30-minute values
      in S1/S3. Z30 C1.20 runs identical reader code with region-selected
      tables; its 30-minute region equals Z50 stock byte for byte, its
      125-minute region raises both tables. S4 copies that region.

  D1  20:00 recorded and stopped at 20:00; D2 (30:30) did not record: a hard
      wall right at 29:59.
  S5  S4 + that wall. The record-start check 0x1026cb6e rejects the request
      when (recordable_ms - 1000) >= 1798001 (literal 0x1026cea8), i.e. above
      1799000. Its Z30 twin 0x102a1190 checks only the 1000 ms floor. S5 raises
      the bound to 7499001 so 125:00 passes, matching the Z30 tables.
      VERIFIED on the user's Z50 (2026-10-30): records past 30 minutes.
  S6  S5 + 4K quality choice through the stock "Movie quality" item (values
      0/1 only, no appended code). Stock forces 4K to high; the v2 gates and
      the v7 rule fix unlock the item, and the 4K rows of the mode table
      become: high 180/150 Mbit/s, normal 144/120 (stock high).
  S7  S6 + 1080p high rows at build_z50 'balanced' (60/50p 84/70, 30/25/24p 48/40).
      On hardware: 4K high records, 4K normal does not (remaining time shows).
      Nikon forces the recorder's 4K quality high. A downstream rejection is
      a hypothesis; the actual failing stage has not been localized.
  S8  S7 with the stock recorder 4K force-high kept (no 0x102556f0 nop), so
      every 4K configuration retains native high quality. The menu still sets
      property 0x151c; a 4K-only hook in record reader 0x103543c4 replaces the
      high row's bitrate with 144/120 when 0x151c == 0 (normal).
  S9  S7 without any 4K unlock: 4K always high at 180/150 (data only).
  S10 S8 without the 0x103543c4 hook and without appended code: the 4K
      'Movie quality' item is unlocked and stores 0x151c, the stock recorder
      force-high is kept, so 4K records 180/150 for either menu value. On
      hardware it separates 'state 4K + 0x151c=0 blocks recording' from 'the
      S8 hook blocks recording'. On hardware S10 4K NORMAL still fails:
      'Запись отменена' as with the 29:59 wall.
  S11 S10 with the stock 4K quality coercion 0x1014cdfa KEPT, so 0x151c stays
      1 (high) in 4K exactly as on a stock camera that had NORMAL chosen in 1080p
      before switching to 4K. Only the item's disabled state (0x1014ce8e) and menu
      rule 0x48 are unlocked, so the menu value 0xb04 can be set in 4K. The S8
      record-reader hook reads 0xb04 (menu value) instead of 0x151c and gives
      144/120 for 4K when 0xb04 == 0. VERIFIED on hardware 2026-10-30.
  S12 S11 + a third 'Low' row in the stock Movie quality page (v5/v8 row
      relocation, ASCII labels). 0xb04: 1 high, 0 normal, 2 low. The quality
      callback stores 2 as 0x151c = 0, so 0x151c never leaves {0,1}. The reader
      hook gives 4K 144/120 (normal) or 72/60 (low); 1080p low 20/16, 10/8.
      On hardware all three values select and record; labels blank on the first
      page open after boot (rows drawn before page init fills the slots).
  S13 S12 + labels written once, early, from the record reader and the quality
      callback, while the Low slot does not already hold the label.
      VERIFIED on hardware 2026-10-30.
  S14 EXPERIMENT, not a feature: S13 + 1080p movie readout type 3 (still live
      view, 3:2 full height, 1864x1242 per the native geometry lab) instead of
      9 (recording) and 5 (selector field [4] != 0). Two immediates in the
      readout-type selector 0x1010160a; 4K (types 8/4) and slow motion (11/7)
      are untouched as in-firmware controls. Question for hardware: does the
      selector type drive the sensor/ISP readout? Statistics tables, ISP resize
      rows, encoder size and video tables stay 1080p, so a stretched, broken or
      cancelled recording is an expected outcome, not a bug of this build.

S5 has a user report of recording past 30 minutes. S8 is NOT a verified fix;
isolated row-reader tests do not prove recording. See emulator/README-RU.md.
"""
import argparse
import binascii
import json
import struct
import build_z50 as b
import build_video_v2 as v2

# D1/D2 bracket the wall after S4 also failed: D1 lowers the cap (does any
# binding non-stock cap fail?), D2 sits 31 s above stock.
MINUTES = {'S0': None, 'S1': 60, 'S2': 60, 'S3': 35, 'S4': None, 'D1': 20, 'D2': 30.5, 'S5': None,
           'S6': None, 'S7': None, 'S8': None, 'S9': None, 'S10': None, 'S11': None, 'S12': None, 'S13': None,
           'S14': None}
LONG_STEPS = ('S4', 'S5', 'S6', 'S7', 'S8', 'S9', 'S10', 'S11', 'S12', 'S13', 'S14')
# 4K mode-table rows: even = high (record quality byte 0), odd = normal.
FOUR_K_RATES = {'high': (180, 150), 'normal': (144, 120)}
RECORDER_FORCE_HIGH = 0x102556f0
QUALITY_PROPERTY = 0x151c          # 1 = high, 0 = normal (stock 4K forces 1)
MENU_QUALITY_PROPERTY = 0xb04      # menu item value; 0x1014cdb6 copies it to 0x151c
QUALITY_COERCION = 0x1014cdfa      # stock: 4K 30/25/24p forces 0x151c = 1
GET_PROPERTY = 0x100c487c          # returns 1 and stores the value on success
MEMCPY = 0x10172fb4                # ARM-state memcpy the stock reader calls with blx
APPEND = b.BASE + 31404090 - 2     # executes on hardware (v7 menu init ran here)
HOOK_SIZE = 0x100


def four_k_edits(source, rows=range(6), recorder_gate=True, unlock=True, coercion_gate=True):
    """Unlock the stock 4K quality choice and set the 4K row bitrates."""
    import build_video_v7 as v7
    if b.sha(source[b.TABLE - b.BASE:b.TABLE - b.BASE + 840]) != b.TABLE_SHA:
        raise ValueError('Video mode table does not match')
    edits = []
    if unlock:
        edits += [b.Edit(a - b.BASE, bytes.fromhex(old), bytes.fromhex(new), label)
                  for a, old, new, label in v2.GATES
                  if (recorder_gate or a != RECORDER_FORCE_HIGH) and (coercion_gate or a != QUALITY_COERCION)]
        edits.append(v7.rule_edit(source))
    rate = lambda pair: struct.pack('<2I', *(n * 1000000 for n in pair))
    for row in rows:
        old = struct.unpack_from('<2I', source, b.TABLE - b.BASE + row * 28 + 20)
        if old != ((144000000, 120000000) if row % 2 == 0 else (72000000, 60000000)):
            raise ValueError(f'Unexpected 4K row {row}')
        kind = 'normal' if row % 2 else 'high'
        edits.append(b.Edit(b.TABLE - b.BASE + row * 28 + 20, struct.pack('<2I', *old),
                            rate(FOUR_K_RATES[kind]), f'4K row {row} {kind} -> {FOUR_K_RATES[kind]}'))
    return edits
STEPS = tuple(MINUTES)
SIGNED_US_LIMIT_S = (2 ** 31 - 1) // 1000000

# Per-mode tables, 3 resolutions x 7 frame rates x (high, normal) words.
TABLE_SIZE = 0xa8
COUNT_TABLE = 0x11383104
Z30_DURATIONS = (0x115c72c4, 0x115c736c)   # Z30 regions: 30 min, 125 min
Z30_COUNTS = (0x115c7564, 0x115c760c)


START_CHECK_LOAD = 0x1026cbb0      # ldr r7, [pc, #0x2f4]
START_CHECK_TEST = 0x1026cbde      # sub.w r0,r0,#0x3e8; cmp r0,r7; blo ok; movs r5,#1
START_CHECK_LIMIT = 0x1026cea8
STOCK_LIMIT = 1799000 - 1000 + 1
LONG_LIMIT = 7500000 - 1000 + 1


def four_k_normal_hook(source, prop=QUALITY_PROPERTY):
    """Record reader 0x103543c4 rewritten in appended space, plus a 4K-normal rate override.

    Same prologue/copy as stock (INDEX, then memcpy of the 28-byte row), then:
    if resolution == 4K and property 0x151c reads back 0 (normal), store the
    normal bitrate pair over the high row's +20/+24. Every other case returns
    the stock row untouched.
    """
    from video_profiles_lab import assemble, constant
    from z30_extensions.assembly import jump
    if source[b.COPY - b.BASE:b.COPY - b.BASE + len(b.COPY_PREFIX)] != b.COPY_PREFIX:
        raise ValueError('Unexpected native record reader')
    if source[GET_PROPERTY - b.BASE:GET_PROPERTY - b.BASE + 4] != bytes.fromhex('38b50c46'):
        raise ValueError('Unexpected property getter')
    maximum, average = (n * 1000000 for n in FOUR_K_RATES['normal'])
    code = assemble(f'''
        push {{r3-r7,lr}};mov r4,r0;mov r5,r1;mov r1,sp;
        {constant('r12', b.INDEX | 1)}blx r12;
        ldrb r6,[sp];movs r2,#28;mul r0,r6,r2;
        {constant('r1', b.TABLE)}add r1,r0;mov r0,r5;
        {constant('r12', MEMCPY)}blx r12;
        ldrb r0,[r4];cmp r0,#0;bne done;
        {constant('r0', prop)}mov r1,sp;
        {constant('r12', GET_PROPERTY | 1)}blx r12;
        cmp r0,#0;beq done;ldr r0,[sp];cmp r0,#0;bne done;
        {constant('r0', maximum)}{constant('r1', average)}
        str r0,[r5,#20];str r1,[r5,#24];
        done:mov r0,r5;pop {{r3-r7,pc}};''', APPEND)
    assert len(code) <= HOOK_SIZE
    edit = b.Edit(b.COPY - b.BASE, source[b.COPY - b.BASE:b.COPY - b.BASE + 10],
                  jump(b.COPY, APPEND, 10), 'Record reader -> 4K-normal rate hook')
    return edit, code.ljust(HOOK_SIZE, b'\0')


# S12: three menu values in 0xb04 (1 high, 0 normal, 2 low). 0x151c keeps the
# stock domain {0, 1}: the quality callback maps 2 -> 0 before storing it, and
# in 4K the stock coercion still forces 1. Rates (max, average) Mbit/s.
LOW_RATES = {'4K': (72, 60), '1080 60/50p': (20, 16), '1080 30/25/24p': (10, 8)}
CALLBACK_LOAD = 0x1014cdba         # ldrd sb,r0,[r1]; mov r4,r1; mov fp,r2; str r0,[sp]
CALLBACK_RESUME = 0x1014cdc4
S12_LABELS = {1: 'High 4K180 FHD84/48', 0: 'Normal 4K144 FHD28/14', 2: 'Low 4K72 FHD20/10'}
TEXT_SLOT_TABLE = 0xc201d9c8       # SET_TEXT 0x10413658: entry = table + slot * 12, +4 buffer


def three_way_parts(source, early_labels=False):
    """Reader hook (0xb04), callback clamp and three-row menu, as edits + payload."""
    from video_profiles_lab import assemble, constant
    from z30_extensions.assembly import jump
    import build_video_v5 as v5
    if source[CALLBACK_LOAD - b.BASE:CALLBACK_RESUME - b.BASE] != bytes.fromhex('d1e900900c4693460090'):
        raise ValueError('Unexpected quality callback prologue')
    if source[b.COPY - b.BASE:b.COPY - b.BASE + len(b.COPY_PREFIX)] != b.COPY_PREFIX:
        raise ValueError('Unexpected native record reader')
    if struct.unpack_from('<I', source, 0x10413a20 - b.BASE)[0] != TEXT_SLOT_TABLE:
        raise ValueError('SET_TEXT slot table binding changed')
    if v5.MENU != APPEND + 0x400:
        raise ValueError('Menu payload must follow the 0x400-byte code area')
    mbps = lambda pair: [n * 1000000 for n in pair]
    k_normal, k_low = mbps(FOUR_K_RATES['normal']), mbps(LOW_RATES['4K'])
    f60, f30 = mbps(LOW_RATES['1080 60/50p']), mbps(LOW_RATES['1080 30/25/24p'])
    store = lambda pair: f"{constant('r0', pair[0])}{constant('r1', pair[1])}str r0,[r5,#20];str r1,[r5,#24];b done;"
    # Hardware (S12 first build): the page draws its rows before its init fills
    # the text slots, so labels were blank until the page was reopened. Fill the
    # three slots once, earlier, from the record reader (runs in movie live view)
    # and from the quality callback. SET_TEXT clears and redraws its slot, so it
    # is only called while the Low slot does not already start with 'L'.
    ensure_at = APPEND + 0x140
    texts = {value: v5.TEXTS + 0x40 * i for i, value in enumerate(v5.ROW_VALUES)}
    buffer = lambda value: TEXT_SLOT_TABLE + v5.SLOTS[value] * 12 + 4
    fill = ''.join(f"{constant('r0', texts[v])}movs r1,#{v5.SLOTS[v]};movs r2,#{v5.ASCII_STYLE};"
                   f"{constant('r12', v5.SET_TEXT | 1)}blx r12;" for v in v5.ROW_VALUES)
    ensure = assemble(f'''
        push {{r0-r4,lr}};
        {constant('r4', buffer(1))}ldr r0,[r4];cmp r0,#0;beq out;
        {constant('r4', buffer(0))}ldr r0,[r4];cmp r0,#0;beq out;
        {constant('r4', buffer(2))}ldr r0,[r4];cmp r0,#0;beq out;
        ldrb r1,[r0];cmp r1,#{ord(S12_LABELS[2][0])};beq out;
        {fill}
        out:pop {{r0-r4,pc}};''', ensure_at)
    assert len(ensure) <= 0xc0
    call_ensure = f"{constant('r12', ensure_at | 1)}blx r12;" if early_labels else ''
    reader = assemble(f'''
        push {{r3-r7,lr}};{call_ensure}mov r4,r0;mov r5,r1;mov r1,sp;
        {constant('r12', b.INDEX | 1)}blx r12;
        ldrb r6,[sp];movs r2,#28;mul r0,r6,r2;
        {constant('r1', b.TABLE)}add r1,r0;mov r0,r5;
        {constant('r12', MEMCPY)}blx r12;
        ldrb r6,[r4];ldrb r7,[r4,#1];
        {constant('r0', MENU_QUALITY_PROPERTY)}mov r1,sp;
        {constant('r12', GET_PROPERTY | 1)}blx r12;
        cmp r0,#0;beq done;ldr r0,[sp];
        cmp r6,#0;bne fhd;
        cmp r0,#0;beq k4n;cmp r0,#2;beq k4l;b done;
        k4n:{store(k_normal)}
        k4l:{store(k_low)}
        fhd:cmp r6,#1;bne done;cmp r0,#2;bne done;
        cmp r7,#1;bls f60;subs r7,#2;cmp r7,#2;bhi done;
        {store(f30)}
        f60:{store(f60)}
        done:mov r0,r5;pop {{r3-r7,pc}};''', APPEND)
    assert len(reader) <= 0x100
    clamp_at = APPEND + 0x100
    clamp = assemble(f'''
        ldrd r9,r0,[r1];mov r4,r1;mov r11,r2;
        cmp r0,#2;bne keep;movs r0,#0;
        keep:str r0,[sp];{call_ensure}
        {constant('r12', CALLBACK_RESUME | 1)}bx r12;''', clamp_at)
    assert len(clamp) <= 0x40
    code = bytearray(0x400)
    code[:len(reader)] = reader
    code[0x100:0x100 + len(clamp)] = clamp
    if early_labels:
        code[0x140:0x140 + len(ensure)] = ensure
    menu_edits, menu, layout = v5.menu_payload(source, S12_LABELS, ascii_text=True)
    edits = [b.Edit(b.COPY - b.BASE, source[b.COPY - b.BASE:b.COPY - b.BASE + 10],
                    jump(b.COPY, APPEND, 10), 'Record reader -> 0xb04 three-way rate hook'),
             b.Edit(CALLBACK_LOAD - b.BASE, source[CALLBACK_LOAD - b.BASE:CALLBACK_RESUME - b.BASE],
                    jump(CALLBACK_LOAD, clamp_at, 10), 'Quality callback: 0xb04 = 2 stored as 0x151c = 0')]
    return edits + menu_edits, bytes(code) + menu, layout


# S14: readout-type selector 0x1010160a (state -> type, see research/OPEN-GATE-RU.md
# step 10). Movie branch: +0x491 == 1 (1080p) returns 5 when field [4] != 0 and 9
# otherwise. Type 3 is what the selector returns for stills live view.
READOUT_SELECTOR = 0x1010160a
READOUT_SELECTOR_HEAD = bytes.fromhex('427801460320 0ab10e207047'.replace(' ', ''))
FHD_READOUT_EDITS = ((0x10101672, '0520', '0320', 'Readout type 1080p, field [4] != 0: 5 -> 3 (stills LV)'),
                     (0x10101694, '0920', '0320', 'Readout type 1080p recording: 9 -> 3 (stills LV)'))


def readout_type_edits(source):
    """Two movs immediates in the readout-type selector: 1080p uses the stills-LV type 3."""
    at = lambda a, n: source[a - b.BASE:a - b.BASE + n]
    if at(READOUT_SELECTOR, len(READOUT_SELECTOR_HEAD)) != READOUT_SELECTOR_HEAD:
        raise ValueError('Readout-type selector changed')
    # Neighbouring compares: 0x491 == 2 -> 4/8 and == 1 -> 5/9 (cmp r0,#2; beq; cmp r0,#1; beq).
    if at(0x1010165e, 8) != bytes.fromhex('022805d0012805d0') or at(0x10101680, 8) != bytes.fromhex('022805d0012805d0'):
        raise ValueError('Readout-type size compares changed')
    edits = []
    for address, old, new, label in FHD_READOUT_EDITS:
        if at(address, 2) != bytes.fromhex(old):
            raise ValueError(f'Unexpected readout immediate at {address:#x}')
        edits.append(b.Edit(address - b.BASE, bytes.fromhex(old), bytes.fromhex(new), label))
    return edits


def start_check_edit(source):
    """Raise the record-start upper bound from 29:59 to 125:00."""
    at = lambda a, n: source[a - b.BASE:a - b.BASE + n]
    if at(START_CHECK_LOAD, 2) != bytes.fromhex('bd4f') or \
            at(START_CHECK_TEST, 10) != bytes.fromhex('a0f57a70b84200d30125'):
        raise ValueError('Record-start check changed')
    if ((START_CHECK_LOAD + 4) & ~3) + 0xbd * 4 != START_CHECK_LIMIT:
        raise ValueError('Record-start literal mismatch')
    if source.count(struct.pack('<I', STOCK_LIMIT)) != 1:
        raise ValueError('Record-start limit literal is not unique')
    return b.Edit(START_CHECK_LIMIT - b.BASE, struct.pack('<I', STOCK_LIMIT), struct.pack('<I', LONG_LIMIT),
                  f'Record-start check: recordable <= 1799000 -> <= 7500000 ms')


def z30_region_edits(source):
    """Copy Z30 C1.20's 125-minute region into Z50's duration and count tables."""
    z30 = (b.ROOT / 'firmware/extracted/z30-eg-stock.bin').read_bytes()
    if struct.unpack_from('<I', source, 0x1026eff8 - b.BASE)[0] != COUNT_TABLE:
        raise ValueError('Count table binding changed')
    if struct.unpack_from('<I', source, 0x1026f000 - b.BASE)[0] != v2.TIME_TABLE:
        raise ValueError('Duration table binding changed')
    edits = []
    for z50_table, (short, long_), label in ((v2.TIME_TABLE, Z30_DURATIONS, 'Duration'),
                                             (COUNT_TABLE, Z30_COUNTS, 'Files')):
        stock = source[z50_table - b.BASE:z50_table - b.BASE + TABLE_SIZE]
        z30_short = z30[short - b.BASE:short - b.BASE + TABLE_SIZE]
        z30_long = z30[long_ - b.BASE:long_ - b.BASE + TABLE_SIZE]
        for word in range(0, TABLE_SIZE, 4):
            old, ref, new = (struct.unpack_from('<I', t, word)[0] for t in (stock, z30_short, z30_long))
            if not old:
                continue  # mode absent on Z50 (720p rows, 4K slots 0/1)
            if old != ref:
                raise ValueError(f'{label} table differs from Z30 30-minute region at +{word:#x}')
            if new != old:
                res, rest = divmod(word // 4, 14)
                edits.append(b.Edit(z50_table + word - b.BASE, struct.pack('<I', old), struct.pack('<I', new),
                                    f'{label} res={res} fps={rest // 2} quality={rest % 2}: {old} -> {new}'))
    return edits


def duration_edits(source, minutes):
    if struct.unpack_from('<I', source, 0x1026f000 - b.BASE)[0] != v2.TIME_TABLE:
        raise ValueError('Duration table binding changed')
    edits = []
    for resolution, fps in v2.LONG_MODES:
        for quality in (0, 1):
            address = v2.TIME_TABLE + (resolution * 7 + fps) * 8 + quality * 4
            edits.append(b.Edit(address - b.BASE, struct.pack('<I', 1799000),
                                struct.pack('<I', int(minutes * 60000)),
                                f'Duration res={resolution} fps={fps} quality={quality} -> {minutes} min'))
    return edits


def bitrate_edits(source):
    if b.sha(source[b.TABLE - b.BASE:b.TABLE - b.BASE + 840]) != b.TABLE_SHA:
        raise ValueError('Video mode table does not match')
    rate = lambda pair: struct.pack('<2I', *(n * 1000000 for n in pair))
    new = b.PROFILES['balanced']
    return [b.Edit(b.TABLE - b.BASE + i * 28 + 20, rate(old), rate(new[0 if i in (6, 8) else 1]), mode)
            for i, mode, old in b.ROWS]


def build(source, step):
    if len(source) != 31404090 or b.sha(source) != b.EG_SHA:
        raise ValueError('Requires exact stock Z50 C2.60 EG')
    edits = []
    if MINUTES[step]:
        edits += duration_edits(source, MINUTES[step])
    if step in LONG_STEPS:
        edits += z30_region_edits(source)
    if step in LONG_STEPS[1:]:
        edits.append(start_check_edit(source))
    append = b''
    if step in ('S6', 'S7'):
        edits += four_k_edits(source)
    if step == 'S8':
        edits += four_k_edits(source, rows=(0, 2, 4), recorder_gate=False)
        hook, append = four_k_normal_hook(source)
        edits.append(hook)
    if step == 'S9':
        edits += four_k_edits(source, rows=(0, 2, 4), unlock=False)
    if step == 'S10':
        edits += four_k_edits(source, rows=(0, 2, 4), recorder_gate=False)
    if step == 'S11':
        edits += four_k_edits(source, rows=(0, 2, 4), recorder_gate=False, coercion_gate=False)
        hook, append = four_k_normal_hook(source, MENU_QUALITY_PROPERTY)
        edits.append(hook)
    menu_layout = None
    if step in ('S12', 'S13', 'S14'):
        edits += four_k_edits(source, rows=(0, 2, 4), recorder_gate=False, coercion_gate=False)
        extra, append, menu_layout = three_way_parts(source, early_labels=step in ('S13', 'S14'))
        edits += extra
    if step == 'S14':
        edits += readout_type_edits(source)
    if step in ('S2', 'S7', 'S8', 'S9', 'S10', 'S11', 'S12', 'S13', 'S14'):
        edits += bitrate_edits(source)
    if not edits:
        image, report = bytes(source), dict(sha256=b.sha(source), size=len(source), edits=[])
    else:
        image, report = b.apply_patch(source, edits, append, expected_sha256=b.EG_SHA,
                                      base=b.BASE, capacity=len(source) - 2 + len(append))
    # Whole-image proof: CRC residue 0, only listed bytes differ inside the
    # stock body, and restoring them reproduces stock exactly.
    body = len(source) - 2
    allowed = {i for e in edits for i in range(e.offset, e.offset + len(e.expected))}
    assert len(image) == len(source) + len(append) and binascii.crc_hqx(image, 0) == 0
    assert image[body:body + len(append)] == append
    assert all(x == y or i in allowed for i, (x, y) in enumerate(zip(source[:body], image)))
    restored = bytearray(image[:body] + image[-2:])
    for e in edits:
        restored[e.offset:e.offset + len(e.expected)] = e.expected
    restored[-2:] = binascii.crc_hqx(restored[:-2], 0).to_bytes(2, 'big')
    assert restored == source
    report.update(
        artifact_type=f'module-only data-only EG ({step})', firmware='Z50 first generation C2.60',
        step=step, appended_payload=bool(append), quality_value_2=False,
        code_changed=step in ('S6', 'S7', 'S8', 'S10', 'S11', 'S12', 'S13', 'S14'),
        four_k_quality_unlocked=step in ('S6', 'S7', 'S8', 'S10', 'S11', 'S12', 'S13', 'S14'),
        four_k_quality_coercion='stock (0x151c forced to 1 in 4K)' if step in ('S11', 'S12', 'S13', 'S14') else
        'removed' if step in ('S6', 'S7', 'S8', 'S10') else 'stock',
        four_k_recorder_path='high (stock force kept)' if step in ('S8', 'S9', 'S10', 'S11', 'S12', 'S13', 'S14') else
        'menu value (force removed)' if step in ('S6', 'S7') else 'stock',
        four_k_rates_max_average_mbps=FOUR_K_RATES if step in ('S6', 'S7', 'S8', 'S11') else
        dict(FOUR_K_RATES, low=LOW_RATES['4K']) if step in ('S12', 'S13', 'S14') else
        dict(high=FOUR_K_RATES['high']) if step == 'S9' else
        dict(high=FOUR_K_RATES['high'], normal=FOUR_K_RATES['high']) if step == 'S10' else 'stock 144/120',
        duration_minutes=125 if step in LONG_STEPS else MINUTES[step] or 'stock 29:59',
        files_per_recording_table='Z30 125-minute region' if step in LONG_STEPS else 'stock (30-minute)',
        record_start_upper_bound_ms=7500000 if step in LONG_STEPS[1:] else 1799000,
        bitrates_1080='stock' if step not in ('S2', 'S7', 'S8', 'S9', 'S10', 'S11', 'S12', 'S13', 'S14') else
        {mode: dict(stock_max_average_mbps=old,
                    new_max_average_mbps=b.PROFILES['balanced'][0 if i in (6, 8) else 1])
         for i, mode, old in b.ROWS},
        reverse_patch_verified=True, camera_verified=step in ('S5', 'S11', 'S13'))
    if step == 'S14':
        report.update(readout_type_experiment=dict(
            selector=hex(READOUT_SELECTOR), fhd_types='record 9 -> 3, field[4] 5 -> 3',
            untouched='4K 8/4, slow motion 11/7, stills 3',
            not_changed='sensor-mode stats record (0x10174ebc), ISP resize rows, encoder size, video tables',
            hypothesis='selector type drives sensor/ISP readout; unproven'))
    if menu_layout:
        report.update(menu=menu_layout, menu_labels=S12_LABELS, low_rates_max_average_mbps=LOW_RATES,
                      quality_151c_domain='{0,1}: callback stores 0xb04 = 2 as 0')
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--step', choices=STEPS, required=True)
    p.add_argument('--output', type=b.Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        raise ValueError('Refusing to overwrite existing output')
    image, report = build((b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes(), args.step)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
