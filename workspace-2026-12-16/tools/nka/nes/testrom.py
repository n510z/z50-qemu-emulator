# SPDX-License-Identifier: GPL-3.0-or-later
"""Our own NES test cartridge (mapper 0, 16 KiB PRG + 8 KiB CHR), assembled here: no third-party ROM.

Picture: rows 0-3 a solid bar (unscrolled, split by the sprite 0 hit like a status bar), below it a field of
tile 5 (left half colour 3) that scrolls horizontally with the pad (Right +1, Left -1 per frame), second
nametable solid colour 2, a marker tile, four sprites (in front, behind, flipped, sprite 0). Pad A moves
sprite 1 up. Zero page: 0x10 frame flag, 0x11 scroll, 0x12 pad (A=0x80 B=0x40 Select=0x20 Start=0x10
Up=8 Down=4 Left=2 Right=1), 0x13 frame counter.
"""
import re
from ref6502 import OPS

ENCODE = {(name, mode): code for code, (name, mode, _, _) in OPS.items()}
BRANCHES = {'BCC', 'BCS', 'BEQ', 'BMI', 'BNE', 'BPL', 'BVC', 'BVS'}

SOURCE = '''
reset:  sei
        cld
        ldx #$ff
        txs
        lda #$00
        sta $2000
        sta $2001
wait1:  bit $2002
        bpl wait1
wait2:  bit $2002
        bpl wait2
        lda #$3f
        sta $2006
        lda #$00
        sta $2006
        ldx #$00
pal:    lda palette,x
        sta $2007
        inx
        cpx #$20
        bne pal
        lda #$20
        sta $2006
        lda #$00
        sta $2006
        lda #$01
        ldx #$80
bar:    sta $2007
        dex
        bne bar
        lda #$05
        ldy #$04
field:  ldx #$d0
field1: sta $2007
        dex
        bne field1
        dey
        bne field
        lda #$00
        ldx #$40
attr:   sta $2007
        dex
        bne attr
        lda #$02
        ldy #$03
second: ldx #$00
sec1:   sta $2007
        dex
        bne sec1
        dey
        bne second
        ldx #$c0
sec2:   sta $2007
        dex
        bne sec2
        lda #$00
        ldx #$40
sec3:   sta $2007
        dex
        bne sec3
        lda #$21
        sta $2006
        lda #$45
        sta $2006
        lda #$03
        sta $2007
        lda #$23
        sta $2006
        lda #$d1
        sta $2006
        lda #$10
        sta $2007
        ldx #$00
        lda #$f8
hide:   sta $0200,x
        inx
        bne hide
        ldx #$00
spr:    lda sprites,x
        sta $0200,x
        inx
        cpx #$10
        bne spr
        lda #$00
        sta $10
        sta $11
        sta $13
        sta $2005
        sta $2005
        lda #$80
        sta $2000
        lda #$1e
        sta $2001
main:   lda $10
        beq main
        lda #$00
        sta $10
clear:  bit $2002
        bvs clear
hit:    bit $2002
        bvc hit
        lda $11
        sta $2005
        lda #$00
        sta $2005
        jmp main
nmi:    pha
        txa
        pha
        lda #$00
        sta $2003
        lda #$02
        sta $4014
        lda #$01
        sta $4016
        lda #$00
        sta $4016
        ldx #$08
pad:    lda $4016
        lsr a
        rol $12
        dex
        bne pad
        lda $12
        and #$01
        beq noright
        inc $11
noright: lda $12
        and #$02
        beq noleft
        dec $11
noleft: lda $12
        and #$80
        beq noa
        dec $0204
noa:    inc $13
        lda #$00
        sta $2005
        sta $2005
        lda #$80
        sta $2000
        lda #$01
        sta $10
        pla
        tax
        pla
irq:    rti
palette: .byte $0f,$11,$21,$30, $0f,$16,$26,$36, $0f,$19,$29,$39, $0f,$12,$22,$32
        .byte $0f,$27,$17,$07, $0f,$14,$24,$34, $0f,$1a,$2a,$3a, $0f,$15,$25,$35
sprites: .byte $17,$01,$00,$64, $63,$03,$02,$32, $63,$03,$20,$3c, $77,$05,$40,$50
'''
PALETTE = [0x0f, 0x11, 0x21, 0x30, 0x0f, 0x16, 0x26, 0x36, 0x0f, 0x19, 0x29, 0x39, 0x0f, 0x12, 0x22, 0x32,
           0x0f, 0x27, 0x17, 0x07, 0x0f, 0x14, 0x24, 0x34, 0x0f, 0x1a, 0x2a, 0x3a, 0x0f, 0x15, 0x25, 0x35]


def assemble(source, origin):
    items, labels, at = [], {}, origin
    for line in source.splitlines():
        line = line.split(';')[0].strip()
        while ':' in line:
            label, line = line.split(':', 1)
            labels[label.strip()] = at
            line = line.strip()
        if not line:
            continue
        if line.startswith('.byte'):
            data = bytes(int(v.strip().lstrip('$'), 16) for v in line[5:].split(','))
            items.append((at, data, None))
            at += len(data)
            continue
        name, _, operand = line.partition(' ')
        name, operand = name.upper(), operand.strip()
        index = ''
        if re.fullmatch(r'.*,[xy]', operand) and not operand.startswith('('):
            operand, index = operand[:-2], operand[-1]
        if name in BRANCHES:
            mode, value = 'rel', operand
        elif not operand:
            mode, value = 'imp', None
        elif operand == 'a':
            mode, value = 'acc', None
        elif operand.startswith('#'):
            mode, value = 'imm', int(operand[2:], 16)
        elif re.fullmatch(r'\$[0-9a-f]{2}', operand):
            mode, value = 'zp' + index, int(operand[1:], 16)
        elif re.fullmatch(r'\$[0-9a-f]{4}', operand):
            mode, value = 'abs' + index, int(operand[1:], 16)
        else:
            mode, value = 'abs' + index, operand
        code = ENCODE[(name, mode)]
        size = 1 if mode in ('imp', 'acc') else 2 if mode in ('imm', 'rel') or mode.startswith('zp') else 3
        items.append((at, bytes([code]), (mode, value, size)))
        at += size
    out = bytearray()
    for at, data, operand in items:
        out += data
        if operand:
            mode, value, size = operand
            if isinstance(value, str):
                value = labels[value]
            if mode == 'rel':
                offset = value - (at + 2)
                assert -128 <= offset < 128, hex(at)
                out.append(offset & 0xff)
            elif size == 2:
                out.append(value)
            elif size == 3:
                out += value.to_bytes(2, 'little')
    return bytes(out), labels


def tile(low, high):
    return bytes([low]*8 + [high]*8)


def build():
    code, labels = assemble(SOURCE, 0xc000)
    prg = bytearray(b'\xff'*0x4000)
    prg[:len(code)] = code
    prg[0x3ffa:0x4000] = b''.join(labels[k].to_bytes(2, 'little') for k in ('nmi', 'reset', 'irq'))
    chr_rom = bytearray(0x2000)
    for i, (low, high) in enumerate(((0, 0), (0xff, 0), (0, 0xff), (0xff, 0xff), (0xaa, 0), (0xf0, 0xf0))):
        chr_rom[i*16:i*16 + 16] = tile(low, high)
    header = b'NES\x1a' + bytes([1, 1, 1, 0]) + bytes(8)        # vertical mirroring: two nametables side by side
    return header + bytes(prg) + bytes(chr_rom)


def expected(scroll, sprite1_y=0x63):
    """Colour numbers of the frame for a scroll value (the model of what the cartridge draws)."""
    rows = []
    hit_line = 0x17 + 1                                    # sprite 0 top line: the bar is opaque everywhere
    for y in range(240):
        s = scroll if y > hit_line else 0                  # scroll written during the hit line applies to the next
        row = []
        for x in range(256):
            wx = x + s
            table, wx = (wx // 256) & 1, wx % 256
            if table:
                b = 2                                      # second nametable: solid colour 2, palette 0
            elif y < 32:
                b = 1
            else:
                high = 4 if y // 8 in (10, 11) and wx // 8 in (4, 5) else 0   # attribute quadrant with palette 1
                marker = (y // 8, wx // 8) == (10, 5)                         # tile 3 (solid) instead of tile 5
                b = high | 3 if marker or wx % 8 < 4 else 0
            colour = PALETTE[b] if b & 3 else PALETTE[0]
            opaque = bool(b & 3)
            if 0x18 <= y < 0x20 and 0x64 <= x < 0x6c:
                colour = PALETTE[0x10 + 1]                 # sprite 0: tile 1, palette 0
            if sprite1_y + 1 <= y < sprite1_y + 9 and 0x32 <= x < 0x3a:
                colour = PALETTE[0x10 + 8 + 3]             # sprite 1: tile 3, palette 2, in front
            if 0x64 <= y < 0x6c and 0x3c <= x < 0x44 and not opaque:
                colour = PALETTE[0x10 + 3]                 # sprite 2: behind the background
            if 0x78 <= y < 0x80 and 0x54 <= x < 0x58:
                colour = PALETTE[0x10 + 3]                 # sprite 3: tile 5 flipped: right half
            row.append(colour)
        rows.append(row)
    return rows
