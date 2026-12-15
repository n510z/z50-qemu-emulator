# SPDX-License-Identifier: GPL-2.0-or-later
"""S110 ЭМ-1: T10 model of the 0x2016 multi-channel input block.

Firmware facts encoded here were verified statically by two independent tools
(Ghidra export on E:\\new\\reports + capstone on the stock EG):
  - poll FUN_10269302 tests bit 1 (lsls #0x1e) of byte 0x2016c010 after
    acquiring channel 2; FUN_10269342 maps bits 4..7 after channel 3;
  - ISR 0x10268efc ACKs the byte by writing it back and drains the sibling
    block 0x2017f880..9c;
  - the firmware never writes 0x2016c010 as data -> hardware-only bits.

The bit-1 semantics are a HYPOTHESIS (never measured on camera; reading the
block's IRQ status crashed USB S86). Every test here drives the opt-in model
only; the default (model off) path must stay untouched.
"""
import ctypes
import unittest

from blind_check_lab import load_c_models_lib

STATUS = 0x2016c010
TRIGGER = 0x2016c098


def rd(lib, m, addr=STATUS, size=1):
    out = ctypes.c_uint64(0)
    ok = lib.z50_v6_input2016_access_export(m, addr, size, False, 0, ctypes.byref(out))
    return ok, out.value


def wr(lib, m, addr, size, val):
    out = ctypes.c_uint64(0)
    return lib.z50_v6_input2016_access_export(m, addr, size, True, val, ctypes.byref(out))


class T2016ModelOff(unittest.TestCase):
    """Default behaviour: the model is opt-in and must not claim anything."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc())

    def test_off_claims_nothing(self):
        for addr in (STATUS, TRIGGER, 0x2016c000, 0x20160400, 0x2017f880):
            ok, _ = rd(self.lib, self.m, addr)
            self.assertFalse(ok, hex(addr))
        self.assertFalse(wr(self.lib, self.m, STATUS, 1, 2))


class T2016HypothesisPower(unittest.TestCase):
    """'power': bit 1 rises at the Nth status read (driver powers the block on
    right before the first poll). Unverified on hardware by design."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))

    def test_01_first_read_ready(self):
        ok, v = rd(self.lib, self.m)
        self.assertTrue(ok)
        self.assertEqual(v, 0x02)
        self.assertEqual(self.lib.z50_v6_input2016_field_export(self.m, b'ready'), 1)

    def test_02_ack_write_back_clears_bit1(self):
        # runs after test_01: the one-shot already fired there, so re-arm via
        # a fresh model to keep the two independent.
        m = ctypes.c_void_p(self.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))
        rd(self.lib, m)                            # arm ready
        self.assertTrue(wr(self.lib, m, STATUS, 1, 0x02))
        ok, v = rd(self.lib, m)
        self.assertEqual(v, 0x00)                  # [HYPOTHESIS] no data source re-arms
        self.assertEqual(self.lib.z50_v6_input2016_field_export(m, b'ready'), 0)
        self.lib.z50_v6_free(m)


class T2016DelayedInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 3, 0x5, 1))

    def test_ready_on_third_read_and_input_lines(self):
        # bits 4..7 are level inputs: visible on every read, not gated by ready
        self.assertEqual(rd(self.lib, self.m)[1], 0x50)
        self.assertEqual(rd(self.lib, self.m)[1], 0x50)
        self.assertEqual(rd(self.lib, self.m)[1], 0x52)   # bit 1 | 5 << 4
        self.assertEqual(self.lib.z50_v6_input2016_field_export(self.m, b'status_reads'), 3)


class T2016HypothesisTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b't', 1000, 0, 1))

    def test_transfer_trigger_raises_bit1(self):
        self.assertEqual(rd(self.lib, self.m)[1], 0x00)   # polls stay low
        self.assertEqual(rd(self.lib, self.m)[1], 0x00)
        self.assertTrue(wr(self.lib, self.m, TRIGGER, 1, 0x10))  # FUN_102693b8 fires
        self.assertEqual(rd(self.lib, self.m)[1], 0x02)


class T2016Banks(unittest.TestCase):
    """Retained byte banks: channel bank c000-cfff, IRQ groups, sibling data."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))

    def test_channel_bank_roundtrip(self):
        self.assertTrue(wr(self.lib, self.m, 0x2016c000, 1, 0x55))
        ok, v = rd(self.lib, self.m, 0x2016c000, 1)
        self.assertEqual(v, 0x55)
        self.assertTrue(wr(self.lib, self.m, 0x2016c400, 1, 0x0f))  # 2nd channel bank
        self.assertEqual(rd(self.lib, self.m, 0x2016c400, 1)[1], 0x0f)

    def test_irq_group_word_access(self):
        self.assertTrue(wr(self.lib, self.m, 0x20160400, 4, 0xAABBCCDD))
        ok, v = rd(self.lib, self.m, 0x20160400, 4)
        self.assertTrue(ok)
        self.assertEqual(v, 0xAABBCCDD)

    def test_sibling_data_bank(self):
        self.assertTrue(wr(self.lib, self.m, 0x2017f880, 1, 0x42))
        self.assertEqual(rd(self.lib, self.m, 0x2017f880, 1)[1], 0x42)

    def test_unclaimed_outside_banks(self):
        ok, _ = rd(self.lib, self.m, 0x2016e000, 1)
        self.assertFalse(ok)
        ok, _ = rd(self.lib, self.m, 0x2017f900, 1)
        self.assertFalse(ok)


class T2016DriverContract(unittest.TestCase):
    """The poll/ISR contract from the disassembly, replayed through the model:
    acquire(2) -> poll -> ISR ACK clears -> release. FUN_10269302/0x10268efc."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))

    def test_poll_isr_release_cycle(self):
        # poll: bit 1 observed (service proceeds)
        self.assertEqual(rd(self.lib, self.m)[1], 0x02)
        # ISR: reads the byte, writes it back -> ACK
        ok, v = rd(self.lib, self.m)
        self.assertEqual(v, 0x02)
        self.assertTrue(wr(self.lib, self.m, STATUS, 1, v))
        # after ACK the byte stays low (no data source modeled)
        self.assertEqual(rd(self.lib, self.m)[1], 0x00)


if __name__ == '__main__':
    unittest.main()


DONE = 0x2016c0a8


class T2016DoneByte(unittest.TestCase):
    """FUN_10269176 (disasm-verified): clear 0x2016c0a8 with a zero write,
    then poll up to 0x1000 times; nonzero read = transfer accepted."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))

    def test_clear_then_nonzero(self):
        self.assertTrue(wr(self.lib, self.m, DONE, 1, 0))
        ok, v = rd(self.lib, self.m, DONE)
        self.assertTrue(ok)
        self.assertEqual(v, 1)
        self.assertEqual(rd(self.lib, self.m, DONE)[1], 1)   # stays done


class T2016DoneByteDelayed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 1, 0, 3))

    def test_done_on_third_poll(self):
        self.assertTrue(wr(self.lib, self.m, DONE, 1, 0))
        self.assertEqual(rd(self.lib, self.m, DONE)[1], 0)
        self.assertEqual(rd(self.lib, self.m, DONE)[1], 0)
        self.assertEqual(rd(self.lib, self.m, DONE)[1], 1)

    def test_no_clear_no_done(self):
        # fresh model: without the driver's zero-write the byte is not auto-raised
        m = ctypes.c_void_p(self.lib.z50_v6_alloc_2016(b'p', 1, 0, 3))
        self.assertEqual(rd(self.lib, m, DONE)[1], 0)
        self.lib.z50_v6_free(m)


class T2016SiblingCtl(unittest.TestCase):
    """0x20170000..ff retained; FUN_10269272 reads +4 and writes back with
    bits 0..4 cleared."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))

    def test_retention_and_bic_writeback(self):
        self.assertTrue(wr(self.lib, self.m, 0x20170004, 1, 0x3f))
        ok, v = rd(self.lib, self.m, 0x20170004, 1)
        self.assertEqual(v, 0x3f)
        self.assertTrue(wr(self.lib, self.m, 0x20170004, 1, v & ~0x1f))  # FUN_10269272
        self.assertEqual(rd(self.lib, self.m, 0x20170004, 1)[1], 0x20)


ACK2 = 0x2017f824


class T2016AckRegSibling(unittest.TestCase):
    """0x2017f824 (sibling command register): driver writes a command byte
    (0x10269160) then polls the same address for nonzero (0x10269166)."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.m = ctypes.c_void_p(cls.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))

    def test_command_then_nonzero(self):
        self.assertTrue(wr(self.lib, self.m, ACK2, 1, 0x5a))   # command byte
        self.assertEqual(rd(self.lib, self.m, ACK2)[1], 1)
        # other registers are not auto-raised
        self.assertEqual(rd(self.lib, self.m, 0x2017f820)[1], 0)

    def test_non_ack_register_not_armed(self):
        self.assertTrue(wr(self.lib, self.m, 0x2017f828, 1, 0x33))
        self.assertEqual(rd(self.lib, self.m, 0x2017f828)[1], 0x33)  # plain retention


SIB_CMD = 0x2017f850
MCAUSE = 0x201605c0
SUB = 0x20160414
RESP0 = 0x2017f8c0
RESP1 = 0x2017f8c4


class T2016IrqDelivery(unittest.TestCase):
    """S111 Ф1/Ф2: command write -> master-cause/sub latches -> (device layer
    raises GIC INTID 132/133, kernel-enabled per step-40 ISER4=0x7fffc03e) ->
    dispatcher 0x10268fd2 reads 0x201605c0 bit 2 -> ISR 0x10268efc reads
    0x20160414 bit 2 -> tk_set_flg -> waiter reads response bytes.

    All latch semantics are [HYPOTHESIS]: the dispatcher/ISR pair writes no
    ACK back to these registers (Ghidra), so the model self-clears each latch
    on its second read (bounded at two IRQ deliveries per command)."""

    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()

    def alloc(self, irq=132, resp0=0, resp1=0):
        return ctypes.c_void_p(self.lib.z50_v6_alloc_2016_irq(
            b'p', 1, 0, 1, irq, resp0, resp1))

    def field(self, m, name):
        return self.lib.z50_v6_input2016_field_export(m, name)

    def test_01_command_arms_cause_sub_line_and_response(self):
        m = self.alloc(132, 0x12, 0x34)
        try:
            self.assertEqual(self.field(m, b'irq_id'), 132)
            self.assertTrue(wr(self.lib, m, SIB_CMD, 1, 0x11))
            self.assertEqual(self.field(m, b'irq_asserts'), 1)
            self.assertEqual(self.field(m, b'cause'), 0x04)
            self.assertEqual(self.field(m, b'sub'), 0x04)
            self.assertEqual(self.field(m, b'irq_level'), 1)
            self.assertEqual(rd(self.lib, m, RESP0)[1], 0x12)   # [SYNTHETIC]
            self.assertEqual(rd(self.lib, m, RESP1)[1], 0x34)
        finally:
            self.lib.z50_v6_free(m)

    def test_02_dispatcher_read_sees_bit2_then_guard_clears(self):
        m = self.alloc()
        try:
            wr(self.lib, m, SIB_CMD, 1, 0x11)
            ok, v = rd(self.lib, m, MCAUSE, 4)                 # word read
            self.assertTrue(ok)
            self.assertEqual(v & 0x04, 0x04)                   # first delivery
            self.assertEqual(self.field(m, b'irq_level'), 1)
            ok, v = rd(self.lib, m, MCAUSE, 4)                 # re-delivery
            self.assertEqual(v & 0x04, 0x04)                   # value pre-clear
            self.assertEqual(self.field(m, b'cause'), 0)       # guard cleared
            self.assertEqual(self.field(m, b'irq_level'), 0)   # line dropped
        finally:
            self.lib.z50_v6_free(m)

    def test_03_isr_sub_read_then_guard(self):
        m = self.alloc()
        try:
            wr(self.lib, m, SIB_CMD, 1, 0x11)
            self.assertEqual(rd(self.lib, m, SUB)[1] & 0x04, 0x04)
            self.assertEqual(rd(self.lib, m, SUB)[1] & 0x04, 0x04)
            self.assertEqual(self.field(m, b'sub'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_04_ack_write_clears_latch(self):
        m = self.alloc()
        try:
            wr(self.lib, m, SIB_CMD, 1, 0x11)
            self.assertTrue(wr(self.lib, m, MCAUSE, 1, 0x04))  # write-1-to-clear
            self.assertEqual(self.field(m, b'cause'), 0)
            self.assertEqual(self.field(m, b'irq_level'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_05_no_irq_knobs_no_delivery(self):
        m = ctypes.c_void_p(self.lib.z50_v6_alloc_2016(b'p', 1, 0, 1))
        try:
            self.assertTrue(wr(self.lib, m, SIB_CMD, 1, 0x11))
            self.assertEqual(self.field(m, b'irq_id'), 0)
            self.assertEqual(self.field(m, b'irq_level'), 0)
            self.assertEqual(self.field(m, b'cause'), 0)       # banks inert
        finally:
            self.lib.z50_v6_free(m)

    def test_06_dispatcher_bit3_registers_retained(self):
        """0x20160420 and 0x201605c0 bank extension: dispatcher bit-3 path
        reads DAT_20160410 / DAT_20160420 -> event bits {2,4,8}."""
        m = self.alloc()
        try:
            self.assertTrue(wr(self.lib, m, 0x20160420, 1, 0x03))
            self.assertEqual(rd(self.lib, m, 0x20160420)[1], 0x03)
            self.assertTrue(wr(self.lib, m, 0x201605c8, 2, 0x1234))
            ok, v = rd(self.lib, m, 0x201605c8, 2)
            self.assertEqual(v, 0x1234)
        finally:
            self.lib.z50_v6_free(m)

    def test_07_live_go_trigger_sets_sub_bit1(self):
        """LIVE path (lv-step42 runs): FUN_10269708 f810 |= 0x20 waits event
        0x10, which the ISR derives from sub-status bit 1 (0x20160414 bit 1),
        not bit 2. FUN_10268eaa's other f810 writes (bits 0/4, no 0x20) must
        NOT arm delivery."""
        m = self.alloc()
        try:
            self.assertTrue(wr(self.lib, m, 0x2017f810, 1, 0x20))
            self.assertEqual(self.field(m, b'cause'), 0x04)
            self.assertEqual(self.field(m, b'sub'), 0x02)    # bit 1 -> event 0x10
            self.assertEqual(self.field(m, b'irq_level'), 1)
            ok, v = rd(self.lib, m, SUB)
            self.assertEqual(v & 0x02, 0x02)                 # ISR 1st read sees it
            ok, v = rd(self.lib, m, SUB)
            self.assertEqual(self.field(m, b'sub'), 0)       # guard cleared
            # the line follows the MASTER cause, not the sub latch
            self.assertEqual(self.field(m, b'irq_level'), 1)
            rd(self.lib, m, MCAUSE, 4)
            rd(self.lib, m, MCAUSE, 4)
            self.assertEqual(self.field(m, b'irq_level'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_08_go_write_without_cmd_bit_inert(self):
        m = self.alloc()
        try:
            self.assertTrue(wr(self.lib, m, 0x2017f810, 1, 0x10))  # FUN_10268eaa bit 4
            self.assertEqual(self.field(m, b'cause'), 0)
            self.assertEqual(self.field(m, b'irq_level'), 0)
            self.assertEqual(self.field(m, b'irq_asserts'), 0)
        finally:
            self.lib.z50_v6_free(m)
