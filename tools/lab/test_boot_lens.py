# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded MCU boot acknowledgment: generated transport and stock decoder."""
import json
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import test_z50_device_dispatch as dispatch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
#include "nikon-z50-display.c"
static void send_packet(Z50LabState *s, unsigned command, unsigned length,
                        unsigned argument, bool corrupt) {
    memset(s->exmcu_tx, 0, 256);
    uint8_t *p=s->exmcu_tx;
    p[0]=13; p[1]=2; stw_le_p(p+2,length);
    p[8]=command; p[12]=0xa7; p[17]=1; p[20]=argument;
    p[252]=p[253]=1;
    uint8_t sum=0;
    for(unsigned i=0;i<255;i++) sum+=p[i];
    p[255]=0xff-sum;
    if(corrupt) p[255]^=1;
    z50_exmcu_packet(s);
}
int main(void) {
    putenv("Z50_EXMCU_LENS_ACK=1");
    Z50LabState *s=calloc(1,sizeof(*s));
    s->exmcu_bridge_fd=-1;
    for(unsigned cmd=3;cmd<=5;cmd++) {
        send_packet(s,cmd,16,0,false);
        assert(s->exmcu_rx_count==0);
    }
    send_packet(s,2,5,0,false); assert(s->exmcu_rx_count==0);
    send_packet(s,2,16,2,false); assert(s->exmcu_rx_count==0);
    send_packet(s,1,16,1,false); assert(s->exmcu_rx_count==0);
    send_packet(s,2,16,0,true); assert(s->exmcu_rx_count==0);
    for(unsigned cmd=1;cmd<=2;cmd++) {
      for(unsigned arg=0;arg<(cmd==1?1:2);arg++) {
        s->exmcu_rx_head=ARRAY_SIZE(s->exmcu_rx)-1; s->exmcu_rx_count=0;
        send_packet(s,cmd,16,arg,false);
        assert(s->exmcu_rx_count==1 && (s->exmcu_gpio_pending&8));
        uint8_t *p=s->exmcu_rx[s->exmcu_rx_head],sum=0;
        for(unsigned i=0;i<256;i++) sum+=p[i];
        assert(sum==255 && p[0]==13 && p[1]==2 && lduw_le_p(p+2)==16);
        assert(p[8]==(0x80|cmd) && p[12]==0xa7);
        for(unsigned i=13;i<24;i++) assert(p[i]==0);
      }
    }
    s->exmcu_rx_count=ARRAY_SIZE(s->exmcu_rx);
    send_packet(s,2,16,0,false);
    assert(s->exmcu_rx_count==ARRAY_SIZE(s->exmcu_rx));
    free(s); return 0;
}
'''


class BootLens(unittest.TestCase):
    def test_generated_transport_rejects_unmodeled_operations(self):
        with patch.object(dispatch, 'HARNESS', HARNESS):
            dispatch.GeneratedDeviceDispatchTests().test_real_fill_dma_and_single_spi_packet_dispatch()

    def test_stock_decoder_matches_camera_capture(self):
        for command, sequence, offset in ((0x81, 1, 0x14), (0x82, 5, 0x1b)):
            with self.subTest(command=hex(command)):
                self.check_decoder(command, sequence, offset)

    def check_decoder(self, command, sequence, offset):
        camera = json.loads((ROOT / 'hardware-evidence/camera/s159-lens-replies.json').read_text())
        expected = bytes.fromhex(camera['0xc18da900'])[offset:offset+7]
        self.assertEqual(expected, bytes([command,sequence,0,0,0,0,0]))
        fw = (ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes()
        u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        base, body, stop = 0x10020000, 0xd0000000, 0x10000100
        u.mem_map(base, (len(fw)+0xfff)&~0xfff)
        u.mem_write(base, fw)
        u.mem_map(0x10000000, 0x1000)
        u.mem_map(0xc1800000, 0x200000)
        u.mem_map(body, 0x20000)
        u.mem_write(0xc1800000, fw[0x11d0d614-base:0x11d0d614-base+0x101a00])
        wire = bytearray(16); wire[0]=command; wire[4]=sequence
        u.mem_write(body, bytes(wire))
        u.mem_write(0xc18da900+offset, b'\xaa'*7)
        for reg,value in ((UC_ARM_REG_R0,body),(UC_ARM_REG_R1,16),
                          (UC_ARM_REG_R2,body+0x100),(UC_ARM_REG_SP,body+0x10000),
                          (UC_ARM_REG_LR,stop|1)):
            u.reg_write(reg,value)
        u.emu_start(0x102450eb, stop, count=200000)
        self.assertEqual(u.reg_read(UC_ARM_REG_PC),stop)
        self.assertEqual(u.reg_read(UC_ARM_REG_R0),1)
        message=struct.unpack('<I',u.mem_read(body+0x100,4))[0]
        decoded=struct.unpack('<I',u.mem_read(message+4,4))[0]
        self.assertEqual(bytes(u.mem_read(decoded,7)),expected)


if __name__ == '__main__':
    unittest.main()
