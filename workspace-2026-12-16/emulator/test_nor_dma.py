# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise actual generated DMA handler with supplied NOR bytes."""
import unittest
from unittest.mock import patch
import test_z50_device_dispatch as dispatch

HARNESS = r'''
#include "nikon-z50-display.c"
static bool start(Z50LabState *s, uint32_t src, uint32_t dst, uint32_t len) {
    memset(s->copy_regs[2],0,sizeof(s->copy_regs[2]));
    s->copy_regs[2][0]=len-1; s->copy_regs[2][1]=src; s->copy_regs[2][2]=dst;
    s->copy_regs[2][3]=s->copy_regs[2][4]=0x30f00;
    uint64_t command=0x11109003;
    return z50_copy_access(s,0x04251088,4,true,&command);
}
int main(void) {
    Z50LabState *s=calloc(1,sizeof(*s)); s->recovery_profile=true;
    s->nor=calloc(1,0x4000000);
    for(unsigned i=0;i<32;i++) s->nor[0x3e80000+i]=0xa7^i;
    assert(!start(s,0x13e80000,0x80000000,32));
    assert(!s->copy_pending[2] && !test_dma_writes);
    s->nor_enabled=true;
    assert(!start(s,0x13fffff0,0x80000000,32));
    assert(!start(s,0xfffffff0,0x80000000,32));
    assert(!start(s,0x12100000,0x80000000,32)); /* unmapped payload extension */
    assert(!start(s,0x13e80000,0x04280000,32)); /* no MMIO destinations */
    s->nor_mode=Z50_NOR_CFI;
    assert(!start(s,0x13e80000,0x80000000,32));
    s->nor_mode=Z50_NOR_ARRAY;
    assert(start(s,0x13e80000,0x80000000,32));
    assert(s->copy_pending[2] && !test_dma_writes);
    z50_copy_complete(s); /* deadline has not elapsed */
    assert(!test_dma_writes);
    s->copy_deadline[2]=0; z50_copy_complete(s);
    assert(test_dma_writes==1 && !s->copy_pending[2]);
    assert(s->copy_regs[2][0]==0 && (s->copy_regs[2][8]&15)==8);
    assert(!memcmp(test_ram,s->nor+0x3e80000,32));
    uint64_t clear=0;
    assert(z50_copy_access(s,0x04251090,4,true,&clear));
    assert(!(s->copy_regs[2][8]&15));
    s->nor[0x3ffffff]=0x5b;
    assert(start(s,0x13ffffff,0x80000020,1));
    s->copy_deadline[2]=0; z50_copy_complete(s);
    assert(test_ram[32]==0x5b && test_dma_writes==2);
    free(s->nor); free(s); return 0;
}
'''


class NorDMA(unittest.TestCase):
    def test_copy_bytes_completion_and_boundaries(self):
        with patch.object(dispatch,'HARNESS',HARNESS):
            dispatch.GeneratedDeviceDispatchTests().test_real_fill_dma_and_single_spi_packet_dispatch()


if __name__ == '__main__':
    unittest.main()
