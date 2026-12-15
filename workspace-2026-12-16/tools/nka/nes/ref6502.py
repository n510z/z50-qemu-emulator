# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference 6502 (NES variant: no decimal mode) for the differential test of tools/nka/nes/nes_core.c.

Written from the instruction set table, one row per official opcode, on a flat 64 KiB memory. It shares no
code with the C core: the C core decodes by bit fields, this one by table.
"""
TABLE = '''
69 ADC imm 2|65 ADC zp 3|75 ADC zpx 4|6D ADC abs 4|7D ADC absx 4+|79 ADC absy 4+|61 ADC indx 6|71 ADC indy 5+
29 AND imm 2|25 AND zp 3|35 AND zpx 4|2D AND abs 4|3D AND absx 4+|39 AND absy 4+|21 AND indx 6|31 AND indy 5+
0A ASL acc 2|06 ASL zp 5|16 ASL zpx 6|0E ASL abs 6|1E ASL absx 7
90 BCC rel 2|B0 BCS rel 2|F0 BEQ rel 2|30 BMI rel 2|D0 BNE rel 2|10 BPL rel 2|50 BVC rel 2|70 BVS rel 2
24 BIT zp 3|2C BIT abs 4|00 BRK imp 7
18 CLC imp 2|D8 CLD imp 2|58 CLI imp 2|B8 CLV imp 2
C9 CMP imm 2|C5 CMP zp 3|D5 CMP zpx 4|CD CMP abs 4|DD CMP absx 4+|D9 CMP absy 4+|C1 CMP indx 6|D1 CMP indy 5+
E0 CPX imm 2|E4 CPX zp 3|EC CPX abs 4|C0 CPY imm 2|C4 CPY zp 3|CC CPY abs 4
C6 DEC zp 5|D6 DEC zpx 6|CE DEC abs 6|DE DEC absx 7|CA DEX imp 2|88 DEY imp 2
49 EOR imm 2|45 EOR zp 3|55 EOR zpx 4|4D EOR abs 4|5D EOR absx 4+|59 EOR absy 4+|41 EOR indx 6|51 EOR indy 5+
E6 INC zp 5|F6 INC zpx 6|EE INC abs 6|FE INC absx 7|E8 INX imp 2|C8 INY imp 2
4C JMP abs 3|6C JMP ind 5|20 JSR abs 6
A9 LDA imm 2|A5 LDA zp 3|B5 LDA zpx 4|AD LDA abs 4|BD LDA absx 4+|B9 LDA absy 4+|A1 LDA indx 6|B1 LDA indy 5+
A2 LDX imm 2|A6 LDX zp 3|B6 LDX zpy 4|AE LDX abs 4|BE LDX absy 4+
A0 LDY imm 2|A4 LDY zp 3|B4 LDY zpx 4|AC LDY abs 4|BC LDY absx 4+
4A LSR acc 2|46 LSR zp 5|56 LSR zpx 6|4E LSR abs 6|5E LSR absx 7|EA NOP imp 2
09 ORA imm 2|05 ORA zp 3|15 ORA zpx 4|0D ORA abs 4|1D ORA absx 4+|19 ORA absy 4+|01 ORA indx 6|11 ORA indy 5+
48 PHA imp 3|08 PHP imp 3|68 PLA imp 4|28 PLP imp 4
2A ROL acc 2|26 ROL zp 5|36 ROL zpx 6|2E ROL abs 6|3E ROL absx 7
6A ROR acc 2|66 ROR zp 5|76 ROR zpx 6|6E ROR abs 6|7E ROR absx 7
40 RTI imp 6|60 RTS imp 6
E9 SBC imm 2|E5 SBC zp 3|F5 SBC zpx 4|ED SBC abs 4|FD SBC absx 4+|F9 SBC absy 4+|E1 SBC indx 6|F1 SBC indy 5+
38 SEC imp 2|F8 SED imp 2|78 SEI imp 2
85 STA zp 3|95 STA zpx 4|8D STA abs 4|9D STA absx 5|99 STA absy 5|81 STA indx 6|91 STA indy 6
86 STX zp 3|96 STX zpy 4|8E STX abs 4|84 STY zp 3|94 STY zpx 4|8C STY abs 4
AA TAX imp 2|A8 TAY imp 2|BA TSX imp 2|8A TXA imp 2|9A TXS imp 2|98 TYA imp 2
'''
OPS = {}
for item in TABLE.replace('\n', '|').split('|'):
    if item.strip():
        code, name, mode, cycles = item.split()
        OPS[int(code, 16)] = (name, mode, int(cycles.rstrip('+')), cycles.endswith('+'))
assert len(OPS) == 151
LENGTH = dict(imp=1, acc=1, imm=2, zp=2, zpx=2, zpy=2, rel=2, indx=2, indy=2, abs=3, absx=3, absy=3, ind=3)
C, Z, I, D, B, U, V, N = 1, 2, 4, 8, 16, 32, 64, 128


class Cpu:
    def __init__(self, memory, pc, a, x, y, s, p):
        self.m, self.pc, self.a, self.x, self.y, self.s, self.p = bytearray(memory), pc, a, x, y, s, p

    def nz(self, v):
        self.p = self.p & ~(Z | N) & 0xff | (0 if v else Z) | (v & N)
        return v

    def push(self, v):
        self.m[0x100 | self.s] = v
        self.s = (self.s - 1) & 0xff

    def pop(self):
        self.s = (self.s + 1) & 0xff
        return self.m[0x100 | self.s]

    def word(self, at):
        return self.m[at] | self.m[(at + 1) & 0xffff] << 8

    def step(self):
        m = self.m
        name, mode, cycles, penalty = OPS[m[self.pc]]
        op1 = m[(self.pc + 1) & 0xffff]
        op2 = op1 | m[(self.pc + 2) & 0xffff] << 8
        self.pc = (self.pc + LENGTH[mode]) & 0xffff
        crossed, at = False, None
        if mode == 'imm': at = (self.pc - 1) & 0xffff
        elif mode == 'zp': at = op1
        elif mode == 'zpx': at = (op1 + self.x) & 0xff
        elif mode == 'zpy': at = (op1 + self.y) & 0xff
        elif mode == 'abs': at = op2
        elif mode in ('absx', 'absy'):
            at = (op2 + (self.x if mode == 'absx' else self.y)) & 0xffff
            crossed = (at ^ op2) & 0xff00 != 0
        elif mode == 'indx':
            z = (op1 + self.x) & 0xff
            at = m[z] | m[(z + 1) & 0xff] << 8
        elif mode == 'indy':
            base = m[op1] | m[(op1 + 1) & 0xff] << 8
            at = (base + self.y) & 0xffff
            crossed = (at ^ base) & 0xff00 != 0
        if penalty and crossed:
            cycles += 1
        carry = self.p & C

        def setc(on):
            self.p = self.p | C if on else self.p & ~C & 0xff

        def add(v):
            total = self.a + v + carry
            setc(total > 0xff)
            overflow = (~(self.a ^ v) & (self.a ^ total) & 0x80) != 0
            self.p = self.p | V if overflow else self.p & ~V & 0xff
            self.a = self.nz(total & 0xff)

        def rmw(fn):
            if mode == 'acc':
                self.a = self.nz(fn(self.a))
            else:
                m[at] = self.nz(fn(m[at]))

        if name == 'ADC': add(m[at])
        elif name == 'SBC': add(m[at] ^ 0xff)
        elif name == 'AND': self.a = self.nz(self.a & m[at])
        elif name == 'ORA': self.a = self.nz(self.a | m[at])
        elif name == 'EOR': self.a = self.nz(self.a ^ m[at])
        elif name == 'ASL': rmw(lambda v: (setc(v & 0x80), (v << 1) & 0xff)[1])
        elif name == 'LSR': rmw(lambda v: (setc(v & 1), v >> 1)[1])
        elif name == 'ROL': rmw(lambda v: (setc(v & 0x80), (v << 1 | carry) & 0xff)[1])
        elif name == 'ROR': rmw(lambda v: (setc(v & 1), v >> 1 | carry << 7)[1])
        elif name in ('BCC', 'BCS', 'BEQ', 'BMI', 'BNE', 'BPL', 'BVC', 'BVS'):
            bit, want = dict(BCC=(C, 0), BCS=(C, 1), BEQ=(Z, 1), BNE=(Z, 0), BMI=(N, 1), BPL=(N, 0), BVC=(V, 0), BVS=(V, 1))[name]
            if bool(self.p & bit) == bool(want):
                to = (self.pc + (op1 - 256 if op1 & 0x80 else op1)) & 0xffff
                cycles += 2 if (to ^ self.pc) & 0xff00 else 1
                self.pc = to
        elif name == 'BIT':
            v = m[at]
            self.p = (self.p & ~(Z | N | V) & 0xff) | (0 if self.a & v else Z) | (v & 0xc0)
        elif name == 'BRK':
            self.pc = (self.pc + 1) & 0xffff
            self.push(self.pc >> 8); self.push(self.pc & 0xff); self.push(self.p | B | U)
            self.p |= I
            self.pc = self.word(0xfffe)
        elif name == 'CLC': setc(0)
        elif name == 'SEC': setc(1)
        elif name == 'CLD': self.p &= ~D & 0xff
        elif name == 'SED': self.p |= D
        elif name == 'CLI': self.p &= ~I & 0xff
        elif name == 'SEI': self.p |= I
        elif name == 'CLV': self.p &= ~V & 0xff
        elif name in ('CMP', 'CPX', 'CPY'):
            reg = dict(CMP=self.a, CPX=self.x, CPY=self.y)[name]
            setc(reg >= m[at])
            self.nz((reg - m[at]) & 0xff)
        elif name == 'DEC': m[at] = self.nz((m[at] - 1) & 0xff)
        elif name == 'INC': m[at] = self.nz((m[at] + 1) & 0xff)
        elif name == 'DEX': self.x = self.nz((self.x - 1) & 0xff)
        elif name == 'DEY': self.y = self.nz((self.y - 1) & 0xff)
        elif name == 'INX': self.x = self.nz((self.x + 1) & 0xff)
        elif name == 'INY': self.y = self.nz((self.y + 1) & 0xff)
        elif name == 'JMP':
            self.pc = op2 if mode == 'abs' else m[op2] | m[(op2 & 0xff00) | ((op2 + 1) & 0xff)] << 8
        elif name == 'JSR':
            back = (self.pc - 1) & 0xffff
            self.push(back >> 8); self.push(back & 0xff)
            self.pc = op2
        elif name == 'LDA': self.a = self.nz(m[at])
        elif name == 'LDX': self.x = self.nz(m[at])
        elif name == 'LDY': self.y = self.nz(m[at])
        elif name == 'NOP': pass
        elif name == 'PHA': self.push(self.a)
        elif name == 'PHP': self.push(self.p | B | U)
        elif name == 'PLA': self.a = self.nz(self.pop())
        elif name == 'PLP': self.p = self.pop() & ~B & 0xff | U
        elif name == 'RTI':
            self.p = self.pop() & ~B & 0xff | U
            self.pc = self.pop(); self.pc |= self.pop() << 8
        elif name == 'RTS':
            self.pc = self.pop(); self.pc |= self.pop() << 8
            self.pc = (self.pc + 1) & 0xffff
        elif name == 'STA': m[at] = self.a
        elif name == 'STX': m[at] = self.x
        elif name == 'STY': m[at] = self.y
        elif name == 'TAX': self.x = self.nz(self.a)
        elif name == 'TAY': self.y = self.nz(self.a)
        elif name == 'TSX': self.x = self.nz(self.s)
        elif name == 'TXA': self.a = self.nz(self.x)
        elif name == 'TXS': self.s = self.x
        elif name == 'TYA': self.a = self.nz(self.y)
        else: raise AssertionError(name)
        return cycles
