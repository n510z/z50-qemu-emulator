from pathlib import Path
import unittest
from irq_callback_lab import run,run_isr,ROOT


class NativeIrqTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.image=(ROOT/'output/open-gate-s78/EG1630UK.BIN').read_bytes()

    def test_captured_imp0_status_sets_error_event(self):
        self.assertEqual(run(self.image,0x100e167e,1,0x2000)['event_masks'],['0x100'])

    def test_dual_imp1_does_not_independently_set_error_event(self):
        self.assertEqual(run(self.image,0x100e159e,1,0x2000)['event_masks'],[])

    def test_group_zero_does_not_take_group_one_error_branch(self):
        self.assertEqual(run(self.image,0x100e167e,0,0x2000)['event_masks'],[])

    def test_partial_done_bit_does_not_take_error_branch(self):
        self.assertEqual(run(self.image,0x100e167e,1,0x20000)['event_masks'],[])

    def test_both_native_isrs_read_and_ack_captured_status(self):
        for unit in (0,1):
            r=run_isr(self.image,unit,0x2000)
            self.assertEqual(r['callback_calls'],[dict(group=1,status='0x2000')])
            self.assertEqual(r['acknowledgement_writes'],[dict(address=hex(0x20380024+unit*0x40000),value='0x2000')])

    def test_nonmatching_status_is_group_zero(self):
        for unit in (0,1):self.assertEqual(run_isr(self.image,unit,8)['callback_calls'],[dict(group=0,status='0x8')])

    def test_driver_flag_overrides_group_classification(self):
        for unit in (0,1):self.assertEqual(run_isr(self.image,unit,0x2000,1)['callback_calls'],[dict(group=2,status='0x2000')])


if __name__=='__main__':unittest.main()
