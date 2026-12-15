import struct
import unittest
from read_finish_trace import decode,MAGIC


class FinishTraceDecode(unittest.TestCase):
    def test_invalid_or_stale_records_do_not_establish_return(self):
        self.assertEqual(decode(bytes(0x230))['outcome'],'not_started')
        data=bytearray(0x230);struct.pack_into('<4I',data,0,MAGIC,12,0,0)
        self.assertEqual(decode(data)['outcome'],'incomplete_or_inconsistent')
        self.assertFalse(decode(data)['finish_return_observed'])

    def test_boundary_is_observed_without_claiming_file_saved(self):
        data=bytearray(0x230);struct.pack_into('<4I',data,0,MAGIC,25,0,1)
        struct.pack_into('<4I',data,0x20+25*16,0,0xc2000000,0x10256f8f,25)
        out=decode(data)
        self.assertEqual(out['last_stage'],25);self.assertEqual(out['outcome'],'observed')
        self.assertFalse(out['recording_verified']);self.assertFalse(out['finish_return_observed'])
        self.assertEqual(len(out['entries']),1)


if __name__=='__main__':unittest.main()
