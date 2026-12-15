"""Reproduce S132's missing-source-callback transition with native T1 writer."""
import binascii
import struct
import unittest
from test_open_gate_s132 import LCD as BaseLCD, RAM
import build_open_gate_s132 as old
import build_open_gate_s133 as new
import build_open_gate_s73 as s73


class LCD(BaseLCD):
    @classmethod
    def setUpClass(cls):
        cls.image,cls.manifest=new.build()

    def write_t1(self,c,record):
        c.map(s73.OVR,s73.OVR_LEN)
        c.write(s73.OVR,bytes(s73.OVR_LEN))
        c.call(new.T1_HOOK,(1,record+0xd0))

    def test_only_source_writer_and_append_changed(self):
        source=new.SOURCE.read_bytes()
        differences={i+new.b.BASE for i in range(len(source)-2) if source[i]!=self.image[i]}
        allowed=set(range(old.HOOK,old.RESUME))|set(range(new.T1_HOOK,new.T1_RESUME))
        self.assertTrue(differences and differences<=allowed)
        self.assertEqual(binascii.crc_hqx(self.image,0),0)
        old.s127.check_width(self.image,3216)

    def test_repeated_frames_do_not_reenable_scaler(self):
        c,_,writes=self.context();self.call(c)
        writes.clear()
        for _ in range(10):self.call(c)
        self.assertFalse(any(a in (0x20144400,0x20144404,0x20144408) for a,_,_ in writes))
        self.assertEqual(c.read_word(0x20144204),(480<<16)|600)

    def test_stop_without_lcd_callback_restores(self):
        c,_,writes=self.context();self.call(c)
        writes.clear()
        # Actual S131 preview record; no source-writer call follows this.
        self.write_t1(c,0x1136cce4)
        self.assertEqual(c.read_word(0x20069e70),0x57815e0)
        self.assertEqual(c.read_word(0x20144204),(480<<16)|720)
        self.assertEqual(c.read_word(0x20144400),0)
        self.assertEqual(c.read_word(0x20144404),0x101)
        allowed={0x20144204,0x20144400,0x20144404,0x20144408}
        self.assertTrue(all(a in allowed for a,_,_ in writes if 0x20140000<=a<0x2014c000))

    def test_record_reconfiguration_keeps_scale(self):
        c,_,writes=self.context();self.call(c);writes.clear()
        self.write_t1(c,0x1136d14c)
        self.assertEqual(c.read_word(0x20069e70),0xd2015e0)
        self.assertEqual(c.read_word(0x20144400),1)
        self.assertFalse(any(0x20140000<=a<0x2014c000 for a,_,_ in writes))

    def test_unowned_display_not_touched_by_t1(self):
        c,_,writes=self.context()
        self.write_t1(c,0x1136cce4)
        self.assertFalse(any(0x20140000<=a<0x2014c000 for a,_,_ in writes))

    def test_native_t1_registers_unchanged(self):
        c,_,_=self.context()
        self.write_t1(c,0x1136d14c)
        record=self.image[0x1136d14c-new.b.BASE:0x1136d14c-new.b.BASE+0x178]
        self.assertEqual(bytes(c.u.mem_read(0x20069dd0,0xa0)),record[0xd0:0x170])
        self.assertEqual(c.read_word(0x20069e74),(10<<16)|(8<<8)|20)


if __name__=='__main__':unittest.main()
