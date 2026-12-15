# SPDX-License-Identifier: GPL-2.0-or-later
"""Execute generated device handlers with bounded RAM/IRQ spies, not a QEMU boot."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

import prepare_z50
from test_z50_c_models import QEMU_OSDEP_STUB


RAM_SPY = r'''
static uint8_t test_ram[0x10000];
static unsigned test_dma_writes;
static inline void cpu_physical_memory_read(hwaddr addr, void *buf, size_t len) {
    assert(addr >= 0x80000000 && addr + len <= 0x80010000);
    memcpy(buf, test_ram + addr - 0x80000000, len);
}
static inline void cpu_physical_memory_write(hwaddr addr, const void *buf, size_t len) {
    assert(addr >= 0x80000000 && addr + len <= 0x80010000);
    memcpy(test_ram + addr - 0x80000000, buf, len);
    test_dma_writes++;
}
'''

HARNESS = r'''
#include "nikon-z50-display.c"
static void fill_write(Z50LabState *s, unsigned off, uint64_t value) {
    assert(z50_fill_access(s, 0x20070000 + off, 4, true, &value));
}
static uint64_t spi_read(Z50LabState *s, unsigned off) {
    uint64_t value = 0;
    assert(z50_panel_access(s, 0x2c0a0800 + off, 4, false, &value));
    return value;
}
int main(void) {
    Z50LabState *s = calloc(1, sizeof(*s));
    assert(s);
    s->graphics_profile = true;
    uint64_t retained = 0;
    assert(z50_capture_trace_access(s, 0x2006123c, 4, false, &retained));
    assert(retained == 0);
    z50_tg_retain_write(s, 0x2006123c, 4, 0x345);
    assert(z50_capture_trace_access(s, 0x2006123c, 4, false, &retained));
    assert(retained == 0x345 && !s->v6.frame_model);
    for (unsigned enabled = 0; enabled < 2; enabled++) {
        s->v6.gui_fill_model = enabled;
        memset(test_ram, 0xa5, sizeof(test_ram));
        test_dma_writes = 0;
        fill_write(s, 0x14, 1);
        fill_write(s, 0x20, 8);
        fill_write(s, 0x24, 12);
        fill_write(s, 0x28, 2);
        fill_write(s, 0x30, 0x80000000);
        fill_write(s, 0x10, 1);
        assert(test_dma_writes == 2);
        for (unsigned row = 0; row < 2; row++) {
            for (unsigned x = 0; x < 12; x++) {
                assert(test_ram[row * 12 + x] == (x < 8 ? 0 : 0xa5));
            }
        }
        assert(s->fill_regs[2] & 1);
        assert(s->fill_regs[0x10 / 4] == 2);
        fill_write(s, 8, 1);
        assert(!(s->fill_regs[2] & 1));
    }
    s->v6.sensor_model = true;
    s->serial_initialized[8] = true;
    s->driver_fifo_depth = 64;
    Z50SerialSink *p = &s->serial_sink[8];
    p->owner = s;
    p->channel = 8;
    p->active = true;
    assert(spi_read(s, 0x14) == 0x24);
    uint8_t packet[24] = {0x81, 0, 0};
    packet[13] = 308 & 255; packet[14] = 308 >> 8;
    packet[15] = 3174 & 255; packet[16] = 3174 >> 8;
    for (unsigned i = 0; i < sizeof(packet); i++) {
        uint64_t value = packet[i];
        assert(z50_panel_access(s, 0x2c0a0800, 4, true, &value));
    }
    assert(s->v6.sensor_packets_received == 0);
    z50_panel_complete(p);
    assert(s->v6.sensor_packets_received == 1);
    assert(s->v6.sensor_window_rows == 3174);
    assert(spi_read(s, 0x14) == 4);
    /* A parsed write packet must not manufacture a sensor ACK. The inherited
     * idle RX level follows the configured serial word width (one bit here). */
    for (unsigned i = 0; i < sizeof(packet); i++) { assert(spi_read(s, 4) == 1); }
    assert(spi_read(s, 0x14) == 0x24);
    /* Real controller depth: a 24-byte packet spans FIFO completions. Include
     * a one-byte tail so the dispatch cannot accidentally require a header
     * in every completion. No partial packet may change the current window. */
    s->driver_fifo_depth = 16;
    packet[13] = 32; packet[14] = 0;
    packet[15] = 3728 & 255; packet[16] = 3728 >> 8;
    unsigned offset = 0;
    const unsigned chunks[] = {15, 8, 1};
    for (unsigned c = 0; c < 3; c++) {
        for (unsigned i = 0; i < chunks[c]; i++) {
            uint64_t value = packet[offset++];
            assert(z50_panel_access(s, 0x2c0a0800, 4, true, &value));
        }
        z50_panel_complete(p);
        assert(s->v6.sensor_packets_received == (c == 2 ? 2 : 1));
        assert(s->v6.sensor_window_rows == (c == 2 ? 3728 : 3174));
        for (unsigned i = 0; i < chunks[c]; i++) { spi_read(s, 4); }
    }
    z50_v9_sensor_serial_bytes(&s->v6,packet,15);
    z50_v9_sensor_serial_end(&s->v6);
    assert(s->v6.sensor_packets_received == 2);
    assert(s->v6.sensor_unsupported_packets == 1);
    assert(s->v6.sensor_window_y0 == 32 && s->v6.sensor_window_rows == 3728);
    uint8_t short_mode[] = {0x81,0,0,4};
    z50_v9_sensor_serial_bytes(&s->v6,short_mode,sizeof(short_mode));
    assert(s->v6.sensor_packets_received == 2);
    z50_v9_sensor_serial_end(&s->v6);
    assert(s->v6.sensor_packets_received == 3 && s->v6.sensor_unsupported_packets == 1);
    assert(s->v6.sensor_blobs[0].data[0] == 4 && s->v6.reg_0000.data[0] == 4);
    assert(s->v6.sensor_window_y0 == 32 && s->v6.sensor_window_rows == 3728);
    uint8_t auxiliary[] = {0x81,0x08,0x83,6};
    z50_v9_sensor_serial_bytes(&s->v6,auxiliary,sizeof(auxiliary));
    assert(s->v6.sensor_decimation == 3);
    uint8_t movie[] = {0x81,0x08,0,2,0,0x3b,1,0x58,0,8};
    z50_v9_sensor_serial_bytes(&s->v6,movie,sizeof(movie));
    assert(s->v6.sensor_decimation == 1);
    uint8_t other[] = {0x81,0xff,0xfe,0xab,0xcd};
    z50_v9_sensor_serial_bytes(&s->v6,other,sizeof(other));
    assert(!s->v6.sensor_reg_written[0xfffe]);
    z50_v9_sensor_serial_end(&s->v6);
    assert(s->v6.sensor_blobs[0xfffe].len == 2);
    assert(s->v6.sensor_regs[0xfffe] == 0xcdab);
    uint8_t unsupported[] = {0x83,0,0,0};
    z50_v9_sensor_serial_bytes(&s->v6,unsupported,sizeof(unsupported));
    z50_v9_sensor_serial_end(&s->v6);
    assert(s->v6.sensor_unsupported_packets == 2);
    assert(s->v6.sensor_window_rows == 3728);
    /* Read protocol from 1018bb82: three header RX words are discarded;
     * payload bytes then come back through the controller's +04 FIFO. */
    uint8_t request[] = {0x82,0xff,0xfe,0,0,0};
    for (unsigned i = 0; i < sizeof(request); i++) {
        uint64_t value = request[i];
        assert(z50_panel_access(s,0x2c0a0800,4,true,&value));
        z50_panel_complete(p);
        assert(spi_read(s,4) == (i == 3 ? 0xab : i == 4 ? 0xcd : 1));
    }
    assert(s->v6.sensor_unsupported_packets == 3); /* read past known payload */
    uint64_t cs = 0x08000800;
    assert(z50_setup_access(s,0x04282004,4,true,&cs));
    assert(s->v6.sensor_tx_len == 0 && s->v6.sensor_read_offset == 0);
    assert(s->v6.sensor_window_rows == 3728);
    s->v6.sensor_model = false;
    assert(z50_v9_sensor_shift(&s->v6,0x82,0xffff) == 0xffff);
    assert(s->v6.sensor_tx_len == 0);
    free(s);
    return 0;
}
'''


class GeneratedDeviceDispatchTests(unittest.TestCase):
    def test_real_fill_dma_and_single_spi_packet_dispatch(self):
        prepare_z50.main()
        overlay = Path(__file__).parent / 'qemu'
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stub = QEMU_OSDEP_STUB
            start = stub.index('static inline void cpu_physical_memory_read')
            end = stub.index('static inline uint16_t lduw_le_p', start)
            stub = stub[:start] + RAM_SPY + stub[end:]
            # Collect include names from generated sources; all QEMU API symbols
            # needed by these handlers are defined by the stub above.
            import re
            headers = set()
            for source in overlay.glob('*'):
                if source.suffix in ('.c', '.h'):
                    headers.update(re.findall(r'^#include "([^"]+)"', source.read_text(), re.M))
            for header in headers:
                if (overlay / header).exists():
                    continue
                target = root / header
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(stub if header == 'qemu/osdep.h' else '/* API stub */\n')
            src = root / 'test.c'
            src.write_text(HARNESS)
            exe = root / ('test.exe' if os.name == 'nt' else 'test')
            cmd = ['gcc', '-DZ50_NO_BUS_WAIT', '-O1', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                   '-Wno-unused-function', '-Wno-missing-field-initializers',
                   '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
                   '-I' + str(root), '-I' + str(overlay), str(src), '-o', str(exe), '-lm']
            built = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(ran.returncode, 0, ran.stderr)


if __name__ == '__main__':
    unittest.main()
