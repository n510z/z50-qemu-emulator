# SPDX-License-Identifier: GPL-3.0-or-later
"""HIDH926 (tools/nka/bt/hidh926.c) on the stock ARM926 blob in Unicorn (fixture: emulator/arm926_hidh_model.py).

Covers our ARM926 code: the command entry as the stack calls it, the order and arguments of the stack calls, the
answer, the L2CAP callback path to READY, reports into the shared ring, and the stack log hook (the real
L2CAP_RegisterPsm logs through a patched BL site). Not covered: the radio, pairing, the real CMGR and L2CAP state.
"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'emulator'), str(ROOT/'tools')]
import arm926_hidh_model as model  # noqa: E402
import build_hidh926 as hb  # noqa: E402

PAD = bytes.fromhex('e417d8631040')              # 8BitDo Pro 2 address from the camera inquiry (BTSCAN v5)
HID_EVENT, TAG_STATUS, TAG_REPORT = 0x4009, 0x53, 0x52


class Hidh926(unittest.TestCase):
    def test_patch_is_what_the_stock_blob_allows(self):
        stock = model.blob()
        image, info = hb.build(model.EG)
        self.assertLessEqual(hb.BASE + len(image), hb.LIMIT)
        self.assertEqual(len(info['sites']), 566)
        self.assertEqual(stock[hb.BASE - model.RUN:hb.LIMIT - model.RUN], bytes(hb.LIMIT - hb.BASE))
        self.assertEqual(struct.unpack('<II', image[:8]), (0x48444948, 1))
        self.assertEqual(struct.unpack('<II', image[8:16]), (info['command'], info['log']))
        for at, old, new in info['sites']:                  # every hook decodes back to hidh_log
            blob = bytearray(stock)
            struct.pack_into('<HH', blob, at - model.RUN, *new)
            self.assertEqual(hb.bl_target(bytes(blob), at - model.RUN), info['log'] & ~1)

    def test_open_link_channels_reports(self):
        a = model.Arm926()
        answer = a.command(1, PAD)
        self.assertEqual(answer, (2, 0x0b, 1, 2, 4))                    # CAM answer 0x1009, result 2 = pending
        names = [n for n, _ in a.calls if n not in ('lock', 'unlock')]
        self.assertEqual(names[:3], ['cmgr_register', 'cmgr_link', 'answer'])
        self.assertEqual(a.links[0][1], PAD[::-1])                      # stack order: least significant first
        psm = a.sym['psm']
        callback, word1, word2 = struct.unpack('<III', bytes(a.u.mem_read(psm, 12)))
        self.assertEqual(word1, 0x11 | 672 << 16)
        self.assertEqual(word2 & 0xffff, 48)
        self.assertEqual(a.word(psm + 0x10), 0xc1076ba9)                # the public register put its allocator
        log = a.log()
        self.assertIn(('L2CAP', 'PSM Registered %04x.'), [(t, f) for _, t, f, _ in log])
        self.assertEqual([x[3][0] for x in log if x[2] == 'PSM Registered %04x.'], [0x11])
        self.assertEqual(a.status()['state'], 1)                        # LINKING

        a.link(1, 0)                                                    # ACL link up
        self.assertEqual(a.cids[0]['psm'], 0x11)
        self.assertEqual(a.cids[0]['remote'], model.REMOTE)
        self.assertEqual(a.cids[0]['psm_struct'], psm)
        self.assertEqual(a.status()['cid_control'], 0x40)
        self.assertEqual(a.status()['state'], 2)
        a.channel(0x40, 2)                                              # control channel connected
        self.assertEqual(a.cids[1]['psm'], 0x13)
        self.assertEqual(a.status()['state'], 3)
        a.channel(0x41, 2)                                              # interrupt channel connected
        self.assertEqual(a.status()['state'], 4)
        states = [(p1 & 0xffff, p2 >> 24) for code, p1, p2 in a.events if code == HID_EVENT]
        self.assertEqual(states[-1], (4, TAG_STATUS))

        report = bytes.fromhex('a1030f80807f8000000000')
        a.channel(0x41, 5, data=report)
        a.channel(0x41, 5, data=bytes.fromhex('a2ffff'))                # not an input report
        a.channel(0x40, 5, data=report)                                 # control channel: ignored
        reports = [(p1, p2) for code, p1, p2 in a.events if code == HID_EVENT and p2 >> 24 == TAG_REPORT]
        self.assertEqual(len(reports), 1)
        slot, p2 = reports[0]
        self.assertEqual(p2 & 0xff, len(report) - 1)
        self.assertEqual(bytes(a.u.mem_read(slot, 2 + len(report) - 1)), bytes((len(report) - 1, 0)) + report[1:])
        self.assertEqual(a.status()['reports'], 1)

        answer = a.command(2, PAD, seq=2)                               # close
        self.assertEqual(answer[3], 0)
        self.assertEqual([r[0] for n, r in a.calls if n == 'disconnect'], [0x41, 0x40])
        a.channel(0x41, 4)
        a.channel(0x40, 4)
        self.assertEqual(a.status()['state'], 0)

    def test_refused_and_bad_commands_still_answer(self):
        a = model.Arm926()
        self.assertEqual(a.command(1, PAD, stock_status=1)[3], 1)       # the stack marked the message failed
        self.assertEqual(a.command(9, PAD)[3], 0x12)                    # unknown operation
        a.u.mem_write(hb.BASE + 0x20, bytes(4))                         # no command line written by the EG
        body = model.STACK + 0x100
        a.u.mem_write(body, struct.pack('<II', 0, 1))
        a.call(a.info['command'], 0, body)
        self.assertEqual(a.answers[-1][3], 1)
        self.assertEqual([n for n, _ in a.calls if n.startswith('cmgr')], [])

    def test_link_failure_and_existing_link(self):
        a = model.Arm926(link_result=0x0c)
        self.assertEqual(a.command(1, PAD)[3], 0x300c)
        self.assertEqual(a.status()['state'], 14)
        a = model.Arm926(link_result=0)                                 # link already up: control channel at once
        self.assertEqual(a.command(1, PAD)[3], 0)
        self.assertEqual(a.cids[0]['psm'], 0x11)
        a = model.Arm926(connect_result=0x11)
        a.command(1, PAD)
        a.link(1, 0)
        self.assertEqual(a.status()['state'], 14)
        self.assertEqual(a.status()['status'], 0x11)

    def test_pad_opens_the_channels_itself(self):
        a = model.Arm926()
        a.command(1, PAD)
        a.channel(0x50, 1)                                              # connect indication (reconnection)
        a.channel(0x51, 1)
        self.assertEqual([r[:2] for n, r in a.calls if n == 'connect_rsp'], [[0x50, 0], [0x51, 0]])
        a.channel(0x50, 2)
        a.channel(0x51, 2)
        self.assertEqual(a.status()['state'], 4)

    def test_log_ring_wraps(self):
        a = model.Arm926()
        tag, fmt = 0xc1076fdc, 0xc1076fc4                                # "L2CAP", "PSM Registered %04x."
        for i in range(200):
            a.call(a.info['log'], tag, fmt, i, 7, 8, 9, 10)
        log = a.log()
        self.assertEqual(len(log), 128)
        self.assertEqual(log[-1][3], [199, 7, 8, 9, 10])
        self.assertEqual(log[0][3][0], 72)


if __name__ == '__main__':
    unittest.main()
