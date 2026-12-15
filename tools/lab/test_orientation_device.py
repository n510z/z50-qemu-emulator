# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile and exercise the generated controller and timed sensor model."""
import unittest
from unittest.mock import patch
import test_z50_device_dispatch as dispatch

HARNESS = r'''
#include "nikon-z50-display.c"
static void wr(Z50LabState *s, unsigned ch, unsigned off, uint64_t v) {
    assert(z50_i2c_access(s, 0x2c018000 + ch*0x1000 + off, 4, true, &v));
}
static uint64_t rd(Z50LabState *s, unsigned off) {
    uint64_t v=0;
    assert(z50_i2c_access(s, 0x2c01a000 + off, 4, false, &v));
    return v;
}
static void complete(Z50LabState *s, unsigned ch) {
    s->i2c_deadline[ch]=0;
    z50_i2c_complete(s);
}
int main(void) {
    Z50Orientation d = {0}; uint8_t b[16];
    uint8_t ptr[] = {0}, active[] = {0x2a,1}, standby[] = {0x2a,0};
    assert(z50_orientation_write(&d,ptr,1,0));
    assert(z50_orientation_read(&d,b,1,10000000) && b[0]==0);
    assert(z50_orientation_write(&d,active,2,0));
    assert(z50_orientation_write(&d,ptr,1,0));
    assert(z50_orientation_read(&d,b,1,1249999) && b[0]==0);
    assert(z50_orientation_read(&d,b,1,1250000) && b[0]==0x0f);
    ptr[0]=1; assert(z50_orientation_write(&d,ptr,1,1250000));
    assert(z50_orientation_read(&d,b,6,1250000));
    assert(b[0]==0x40 && b[1]==0 && b[2]==0 && b[5]==0);
    ptr[0]=0; assert(z50_orientation_write(&d,ptr,1,1250000));
    assert(z50_orientation_read(&d,b,1,1250000) && b[0]==0);
    assert(z50_orientation_read(&d,b,1,5000000) && b[0]==0xff);
    assert(z50_orientation_write(&d,standby,2,5000000));
    assert(z50_orientation_write(&d,ptr,1,5000000));
    assert(z50_orientation_read(&d,b,1,10000000) && b[0]==0);
    uint8_t range[]={0x0e,1};
    assert(z50_orientation_write(&d,range,2,0));
    assert(z50_orientation_write(&d,active,2,0));
    ptr[0]=1; assert(z50_orientation_write(&d,ptr,1,1250000));
    assert(z50_orientation_read(&d,b,6,1250000) && b[0]==0x20);
    assert(!z50_orientation_write(&d,range,2,0)); /* config requires standby */
    assert(z50_orientation_write(&d,standby,2,0));
    uint8_t bad[]={0x0e,0x10};
    assert(!z50_orientation_write(&d,bad,2,0)); /* HPF not implemented */
    uint8_t reset[]={0x2b,0x40};
    assert(z50_orientation_write(&d,reset,2,0));
    assert(d.reg[0x0e]==0 && d.reg[0x2a]==0 && d.reg[0x0d]==0x2a);
    uint8_t transient[]={0x1d,0,0xff,2,3};
    assert(z50_orientation_write(&d,transient,sizeof(transient),0));
    assert(d.reg[0x1e]==0 && d.reg[0x1f]==2 && d.reg[0x20]==3);

    Z50LabState *s=calloc(1,sizeof(*s)); s->recovery_profile=true;
    /* Opt-out remains an empty bus. */
    putenv("Z50_ORIENTATION_MODEL=0");
    wr(s,2,0,2); wr(s,2,0xc,0); wr(s,2,8,0x1d); complete(s,2);
    assert(rd(s,0x10)&4);
    wr(s,2,0x10,0x2ff); wr(s,2,0,0x42);
    putenv("Z50_ORIENTATION_MODEL=1");
    wr(s,2,0,0xb3e); /* actual Nikon CTRL: bit5 set during data transfer */
    wr(s,2,0xc,0x0d); wr(s,2,8,0x1d); complete(s,2);
    assert(rd(s,0x10)==1 && rd(s,0x14)==0);
    wr(s,2,0x10,1); wr(s,2,0,3); wr(s,2,0x14,1); wr(s,2,8,0x1d);
    complete(s,2);
    assert(rd(s,0x10)==1 && (rd(s,4)&0x20));
    assert(rd(s,0xc)==0x2a && !(rd(s,4)&0x20));
    uint64_t v=0;
    assert(!z50_i2c_access(s,0x2c01a00c,4,false,&v)); /* FIFO consumed */
    wr(s,2,0x10,0x2ff); wr(s,2,0,0x22); wr(s,2,8,0x1d); complete(s,2);
    assert(rd(s,0x10)==0x10); /* slave monitor */
    wr(s,2,0x10,0x2ff); wr(s,2,0,2); wr(s,2,8,0x68); complete(s,2);
    assert(rd(s,0x10)==4); /* unrelated address remains absent */
    wr(s,1,0,2); wr(s,1,8,0x1d); complete(s,1);
    assert(s->i2c_regs[1][4]==4); /* unrelated bus remains absent */
    wr(s,2,0x10,0x2ff); wr(s,2,0,3); wr(s,2,0x14,17); wr(s,2,8,0x1d);
    complete(s,2); assert(rd(s,0x10)==4 && !(rd(s,4)&0x20));
    free(s); return 0;
}
'''


class OrientationDevice(unittest.TestCase):
    def test_generated_controller_and_sensor(self):
        with patch.object(dispatch, 'HARNESS', HARNESS):
            dispatch.GeneratedDeviceDispatchTests().test_real_fill_dma_and_single_spi_packet_dispatch()


if __name__ == '__main__':
    unittest.main()
