# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the virtual SPI3 lens directly, without QEMU or a firmware image."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command


HARNESS = r'''
#include <assert.h>
#include <stdio.h>
#include "nikon-z50-lens.h"

static Z50Lens lens;
static uint8_t reply[7426];
static int64_t now;

/* Independent byte checksum and little-endian serialization for the host. */
static void seal(uint8_t *b, unsigned n)
{
    unsigned sum = 0;
    for (unsigned i = 0; i < n - 1; i++) { sum += b[i]; }
    b[n - 1] = (uint8_t)-sum;
}

static Z50LensEvent transfer(const uint8_t *bytes, unsigned n)
{
    assert(n && !(n & 1) && n <= sizeof(reply));
    Z50LensEvent event = Z50_LENS_MORE;
    for (unsigned i = 0; i < n; i += 2) {
        uint16_t rx;
        assert(event == Z50_LENS_MORE && !lens.waiting);
        event = z50_lens_shift(&lens, bytes[i] | (bytes[i+1] << 8), now, &rx);
        reply[i] = rx;
        reply[i+1] = rx >> 8;
    }
    return event;
}

static void release_phase(void)
{
    uint16_t rx;
    unsigned size = lens.length, count = lens.packets;
    assert(lens.waiting && !lens.offset);
    assert(z50_lens_shift(&lens, 0xffff, now, &rx) == Z50_LENS_BUSY);
    assert(lens.waiting && !lens.offset && size == lens.length && count == lens.packets);
    lens.waiting = false;  /* Board delivers the falling edge. */
}

static void header(unsigned cmd, unsigned sub, unsigned n)
{
    unsigned words = n / 2 - 1;
    uint8_t h[8] = {0x55, lens.packets, cmd == 0x1f ? 0xff : 1,
                    cmd, sub, words, words >> 8, 0};
    seal(h, sizeof(h));
    assert(transfer(h, sizeof(h)) == Z50_LENS_HEADER);
    assert(lens.length == n);
    release_phase();
}

static void payload(const uint8_t *data)
{
    unsigned n = lens.length, count = lens.packets, sum = 0;
    uint8_t tx[7426] = {0x55};
    if (data) { memcpy(tx + 1, data, n - 2); }
    seal(tx, n);
    assert(transfer(tx, n) == Z50_LENS_PACKET);
    assert(lens.packets == count + 1 && !lens.length && reply[0] == 0x55);
    for (unsigned i = 0; i < n; i++) { sum += reply[i]; }
    assert(!(sum & 255));
    release_phase();
}

static void probes(void)
{
    /* s175-spi-wo/devices.log: seq 0 and 0x1e, the latter split in two. */
    const uint8_t first[] = {0x55,0,0xff,0x1f,0,1,0,0x8c};
    const uint8_t split[] = {0x55,0x1e,0xff,0x1f,0,1,0,0x6e};
    assert(transfer(first, 8) == Z50_LENS_HEADER);
    release_phase();
    payload((uint8_t[]){1,0});
    assert(lens.probe == 1 && !memcmp(reply, "\x55\x00\x01\xaa", 4));
    assert(transfer(split, 4) == Z50_LENS_MORE);
    assert(!lens.waiting && lens.offset == 4);
    assert(transfer(split + 4, 4) == Z50_LENS_HEADER);
    release_phase();
    payload((uint8_t[]){2,0});
    assert(lens.probe == 2 && lens.packets == 2);
}

static void errors(void)
{
    uint8_t bad[][8] = {
        {0x54,0,0xff,0x1f,0,1}, {0x55,0,0xff,0x1f,0,1},
        {0x55,0,0,0x1f,0,1}, {0x55,0,2,0x10,0,13},
        {0x55,0,1,0xff,0,1}, {0x55,0,1,0x24,1,1},
        {0x55,0,1,0x24,0,0xff,0xff}, {0x55,0,1,0x10,0,0},
    };
    for (unsigned i = 0; i < sizeof(bad)/sizeof(*bad); i++) {
        seal(bad[i], 8);
        if (i == 1) { bad[i][7] ^= 1; }
        assert(transfer(bad[i], 8) == Z50_LENS_BAD_HEADER);
        assert(!lens.waiting && !lens.length && !lens.offset);
    }
    const uint8_t invalid[][4] = {
        {0x55,1,0,0}, {0x54,1,0,0xab}, {0x55,3,0,0xa8}, {0x55,1,1,0xa9}
    };
    for (unsigned i = 0; i < sizeof(invalid)/sizeof(*invalid); i++) {
        header(0x1f, 0, 4);
        assert(transfer(invalid[i], 4) == Z50_LENS_BAD_DATA);
        assert(!lens.waiting && !lens.packets && !lens.probe && !lens.length);
    }
    probes();  /* Recover without reinitializing the endpoint. */
}

static void state(void)
{
    const uint8_t config[12] = {0x1f,0,0,0x3f,1,2,3,4,5,6,7,8};
    header(0x13, 0, 14);
    payload(config);
    assert(!lens.configured && !memcmp(config, lens.config, 12));
    now = 1000000;
    header(0x50, 0, 4);
    payload((uint8_t[]){2,0});
    header(0x50, 0, 4);
    assert(transfer((uint8_t[]){0x55,1,0,0xaa}, 4) == Z50_LENS_BAD_DATA);
    now = 1999999;
    header(0x15, 0, 6);
    now++;
    payload(NULL);
    assert(lens.configured && !lens.mode);
    assert(reply[1] == 1 && reply[2] == 1);  /* Frozen at header time. */
    header(0x15, 0, 6);
    payload(NULL);
    assert(!reply[1] && !reply[2]);
    now = 2999999;
    header(0x51, 0, 4);
    payload(NULL);
    assert(reply[1] == 0x80 && !lens.mode);
    now++;
    header(0x51, 0, 4);
    payload(NULL);
    assert(!reply[1] && lens.mode == 2);
    header(0x21, 0, 6);
    payload((uint8_t[]){1,2,3,4});
    header(0x27, 0, 6);
    payload(NULL);
    assert(!memcmp(reply + 1, "\x01\x02\x03\x04", 4));
}

static void motors(void)
{
    uint8_t tx[14] = {0x55,0,0,0x10};
    seal(tx, sizeof(tx));
    header(0x70, 0, 14);
    assert(transfer(tx, 14) == Z50_LENS_BAD_DATA);
    header(0x13, 0, 14);
    payload(NULL);
    now = 2000000;
    header(0xa0, 2, 24);
    payload((uint8_t[22]){192});
    header(0x70, 0, 14);
    payload((uint8_t[12]){0,0x9c,0xff,0xff,0xff});
    now += 5000000;
    header(0x20, 0, 258);
    payload(NULL);
    assert(reply[203] == 0x1a && reply[197] == 48);
    assert(reply[201] == 206 && reply[202] == 255);
    header(0x70, 0, 14);
    assert(transfer(tx, 14) == Z50_LENS_BAD_DATA && lens.focus.target == -100);
    now += 15000000;
    header(0x20, 0, 258);
    payload(NULL);
    assert(!reply[203] && reply[197] == 192 && lens.focus.current == -100);
    header(0x70, 0, 14);
    payload((uint8_t[12]){1,125});
    now += 12500000;
    header(0x71, 0, 14);
    payload(NULL);
    assert(!reply[1] && reply[2] == 25);
    tx[2] = 1;
    seal(tx, sizeof(tx));
    header(0x70, 0, 14);
    assert(transfer(tx, 14) == Z50_LENS_BAD_DATA && !lens.focus.duration);
    uint8_t bad[4] = {0x55,0x81,4};
    seal(bad, 4);
    header(0xa3, 0, 4);
    assert(transfer(bad, 4) == Z50_LENS_BAD_DATA && !lens.iris.duration);
    header(0xa1, 0, 10);
    payload((uint8_t[8]){0,0,0xff,0xff});
    now += 20000000;
    header(0x20, 0, 258);
    payload(NULL);
    assert(!reply[197] && !reply[203]);
}

static void split(void)
{
    static const unsigned sizes[][3] = {
        {0x40,12,14}, {0x41,6,8}, {0x28,6,50}, {0xc2,6,10}, {0x26,6,14}, {0xe7,8,6}, {0xea,8,6}
    };
    lens.ftz = true;
    for (unsigned i = 0; i < sizeof(sizes)/sizeof(sizes[0]); ++i) {
        unsigned sub = sizes[i][0], n = sizes[i][1], m = sizes[i][2];
        uint8_t tx[12] = {0x55,1};
        header(0x70, sub, n);
        assert(transfer(tx, n) == Z50_LENS_BAD_DATA);
        assert(!lens.length && !lens.reply_length && !lens.waiting);
        header(0x70, sub, n);
        seal(tx, n);
        assert(transfer(tx, n) == Z50_LENS_REQUEST);
        for (unsigned j = 0; j < n; ++j) { assert(reply[j] == 0); }
        assert(lens.packets == i && lens.length == m && !lens.reply_length);
        release_phase();
        payload(NULL);
        assert(lens.packets == i+1 && !lens.focus.duration);
        printf("70%02x ", sub);
        for (unsigned j = 0; j < m; ++j) { printf("%02x", (unsigned)reply[j]); }
        putchar('\n');
    }
    assert(!z50_lens_wire_size(&lens, 0x70, 0x37));
}

static void ftz(void)
{
    /* Captures with valid checksums from S177, Z50 WI through FTZ. */
    const uint8_t id[] = {0x55,5,0,0,3,0x10,1,1,0,0x80,0,0,0,0,0xfe,0xff,0xff,
                          0xff,0,0x24,0x83,0x1d,0x49,0,0,0,0,9};
    assert(!z50_lens_wire_size(&lens, 0x74, 0));
    lens.ftz = true;
    header(0x10, 0, 28);
    payload((uint8_t[26]){0x66,0,2,0,0,0,1,1});
    assert(!memcmp(reply, id, 28));
    header(0x74, 0, 8);
    payload(NULL);
    assert(!memcmp(reply, (uint8_t[]){0x55,1,0x23,0,3,1,0,0x83}, 8));
    header(0x78, 0, 4);
    payload((uint8_t[]){1,0});
    header(0x75, 0, 8);
    payload((uint8_t[]){0x10,8,0x8b,0x4b,0,0});
    assert(reply[7] == 0xab);
    header(0x76, 0, 12);
    payload(NULL);
    assert(!memcmp(reply, (uint8_t[]){0x55,2,2,0x80,0x40,8,4,0,0,0,0,0xdb}, 12));
    header(0x7e, 2, 16);
    uint8_t tx[16] = {0x55,6,8,0x2d,0x28,0xa3,0xff,0xff,0xff,0x56,0xfa,0,1,0x4a,0x0a};
    seal(tx, 16);
    assert(transfer(tx, 16) == Z50_LENS_REQUEST && lens.length == 6);
    release_phase();
    payload(NULL);
    assert(!memcmp(reply, (uint8_t[]){0x55,0,0x10,0,0,0x9b}, 6));
    header(0x7e, 6, 14);
    uint8_t tx6[14] = {0x55,1,4};
    seal(tx6, 14);
    assert(transfer(tx6, 14) == Z50_LENS_REQUEST && lens.length == 8);
    release_phase();
    payload(NULL);
    assert(!memcmp(reply, (uint8_t[]){0x55,0,0,0,0,0x19,0,0x92}, 8));
    assert(!z50_lens_wire_size(&lens, 0x7e, 7));
    assert(!z50_lens_wire_size(&lens, 0x74, 1));
}

static void pages(void)
{
    header(0x24, 0, 7426);
    payload(NULL);
    assert(reply[7385] == 1);
    header(0x24, 0x10, 3468);
    payload(NULL);
    header(0x10, 0, 28);
    payload(NULL);
    assert(reply[1] == 0xfe && reply[2] == 0x7f);
    header(0x11, 0, 74);
    payload(NULL);
    for (unsigned i = 1; i < 73; i++) { assert(!reply[i]); }
    header(0x12, 0, 66);
    payload(NULL);
    assert(reply[7] == 50 && reply[11] == 50);
    header(0x20, 0, 258);
    payload(NULL);
    assert(reply[169] == 0x20 && reply[216] == 3);
    header(0x20, 1, 24);
    payload(NULL);
    assert(reply[7] == 50);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "probes")) { probes(); }
    else if (!strcmp(argv[1], "errors")) { errors(); }
    else if (!strcmp(argv[1], "state")) { state(); }
    else if (!strcmp(argv[1], "pages")) { pages(); }
    else if (!strcmp(argv[1], "motors")) { motors(); }
    else if (!strcmp(argv[1], "ftz")) { ftz(); }
    else if (!strcmp(argv[1], "split")) { split(); }
    else { return 1; }
    return 0;
}
'''


class LensTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name == 'nt':
            set_mode = ctypes.windll.kernel32.SetErrorMode
            cls.addClassCleanup(set_mode, set_mode(0x8003))
        work = tempfile.TemporaryDirectory(prefix='z50-lens-')
        cls.addClassCleanup(work.cleanup)
        root = Path(work.name)
        cls.exe = root / ('lens.exe' if os.name == 'nt' else 'lens')
        (root / 'lens.c').write_text(HARNESS, encoding='ascii')
        models = Path(__file__).resolve().parent / 'models'
        subprocess.run([*gcc_command(), '-std=c11', '-Wall', '-Wextra', '-Werror',
                        '-I', str(models), 'lens.c', '-o', cls.exe.name],
                       cwd=root, check=True, timeout=90)

    def check_case(self, case):
        subprocess.run([str(self.exe), case], cwd=self.exe.parent, check=True, timeout=15)

    def test_split_probe_and_busy(self):
        self.check_case('probes')

    def test_malformed_packets_and_recovery(self):
        self.check_case('errors')

    def test_independent_deadlines_and_anchor(self):
        self.check_case('state')

    def test_motor_travel_limits_and_overlaps(self):
        self.check_case('motors')

    def test_ftz_camera_packets(self):
        self.check_case('ftz')

    def test_ftz_three_phase_requests(self):
        output = subprocess.check_output([str(self.exe), 'split'], cwd=self.exe.parent,
                                         timeout=15, text=True)
        received = dict(line.split() for line in output.splitlines())
        evidence = Path(__file__).resolve().parents[1] / 'hardware-evidence/camera/s181-lens70-valid.json'
        slots = json.loads(evidence.read_text(encoding='utf8'))['slots']
        self.assertEqual(set(slots), {'7040', '7041', '7028', '70c2', '70e7'})
        extra = evidence.with_name('s181-lens70-extra.json')
        slots['70ea'] = json.loads(extra.read_text(encoding='utf8'))['slots']['70ea']
        for key, slot in slots.items():
            raw = bytes.fromhex(received[key])
            self.assertEqual(raw[0], 0x55)
            self.assertEqual(sum(raw) % 256, 0)
            self.assertEqual(received[key], slot['reply'])
        # No valid 70:26 was captured. Its provisional reply stays separate.
        self.assertEqual(received['7026'], '55' + '00' * 12 + 'ab')

    def test_identity_and_calibration_sizes(self):
        self.check_case('pages')


if __name__ == '__main__':
    unittest.main()
