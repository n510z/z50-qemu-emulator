# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded native Z50 ARM execution. No sensor, encoder, RTOS or SD model."""
import struct
import build_z50 as b
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_PROT_READ, UC_PROT_EXEC
from unicorn.arm_const import *

RAM, STACK, STOP = 0x50000000, 0x60000000, 0x600ff000
SAVED = (UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7,
         UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11)

class Context:
    def __init__(self, image):
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        u.mem_map(b.BASE, (len(image)+4095)&~4095)
        u.mem_write(b.BASE, image)
        u.mem_protect(b.BASE, (len(image)+4095)&~4095, UC_PROT_READ|UC_PROT_EXEC)
        u.mem_map(RAM, 0x100000)
        u.mem_map(STACK, 0x100000)
        self.pages = {p for a,z,_ in u.mem_regions() for p in range(a,z+1,4096)}
        # Three initialized-data ranges from the stock scatter table. No BSS,
        # device register or boot execution is invented by this fixture.
        for offset in (0x14000,0x14010,0x14020):
            source,destination,size,handler=struct.unpack_from('<4I',image,offset)
            assert handler==0x1002006c
            assert b.BASE<=source and source+size<=b.BASE+len(image)
            self.map(destination,size)
            self.write(destination,image[source-b.BASE:source-b.BASE+size])

    def map(self, address, size):
        for page in range(address&~4095, (address+size+4095)&~4095, 4096):
            if page not in self.pages:
                self.u.mem_map(page,4096)
                self.pages.add(page)

    def write(self, address, data):
        self.u.mem_write(address, bytes(data))

    def word(self, address, value):
        self.write(address, struct.pack('<I',value))

    def read_word(self, address):
        return struct.unpack('<I',self.u.mem_read(address,4))[0]

    def call(self, address, args=(), limit=1000000):
        u=self.u
        saved=[0x11223300+i for i in range(8)]
        for r,v in zip(SAVED,saved): u.reg_write(r,v)
        for r,v in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3),args):
            u.reg_write(r,v)
        u.reg_write(UC_ARM_REG_SP,STACK+0xf0000)
        for i,value in enumerate(args[4:]): self.word(STACK+0xf0000+4*i,value)
        u.reg_write(UC_ARM_REG_LR,STOP|1)
        u.emu_start(address|1,STOP,timeout=3000000,count=limit)
        assert u.reg_read(UC_ARM_REG_PC)==STOP, f'No return: {u.reg_read(UC_ARM_REG_PC):#x}'
        assert u.reg_read(UC_ARM_REG_SP)==STACK+0xf0000,'Stack corrupted'
        assert [u.reg_read(r) for r in SAVED]==saved,'Preserved register corrupted'
        return u.reg_read(UC_ARM_REG_R0)
