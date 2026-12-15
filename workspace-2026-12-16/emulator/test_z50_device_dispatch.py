# SPDX-License-Identifier: GPL-2.0-or-later
"""Execute generated device handlers with bounded RAM/IRQ spies, not a QEMU boot."""
from pathlib import Path
import os
import subprocess
from host_gcc import gcc_command
import tempfile
import unittest

from overlay_fixture import generate_overlay
from test_z50_c_models import QEMU_OSDEP_STUB


RAM_SPY = r'''
static uint8_t test_ram[0x10000];
static unsigned test_dma_writes;
static inline void cpu_physical_memory_read(hwaddr addr, void *buf, size_t len) {
    /* No configured movie ISP row in this dispatch fixture. */
    if (addr == 0xc18fa850 && len == 32) { memset(buf, 0, len); return; }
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
    /* Virtual RTC, Feb 28 23:59:59 on a leap year. No host time dependency. */
    s->exmcu_bridge_fd = -1;
    s->exmcu_rtc_next_ns = 1000000000;
    memcpy(s->exmcu_rtc, (uint8_t[]){1,0,0,0,24,1,27,23,59,59}, 10);
    z50_exmcu_rtc_tick(s);
    assert(s->exmcu_rx_count == 1 && s->exmcu_gpio_pending == 8);
    uint8_t *report = s->exmcu_rx[0];
    assert(report[0] == 7 && report[1] == 2 && lduw_le_p(report + 2) == 10);
    assert(!memcmp(report+8, (uint8_t[]){1,0,0,0,24,1,28,0,0,0}, 10));
    uint8_t sum = 0;
    for (unsigned i = 0; i < 256; ++i) { sum += report[i]; }
    assert(sum == 255 && s->exmcu_rtc_next_ns == 2000000000LL);
    s->exmcu_rx_count = ARRAY_SIZE(s->exmcu_rx);
    memcpy(s->exmcu_rtc+4, (uint8_t[]){25,1,27,23,59,59}, 6);
    z50_exmcu_rtc_tick(s);
    assert(s->exmcu_rx_count == ARRAY_SIZE(s->exmcu_rx) && report[12] == 24);
    assert(!memcmp(s->exmcu_rtc+4, (uint8_t[]){25,2,0,0,0,0}, 6));
    memcpy(s->exmcu_rtc+4, (uint8_t[]){26,11,30,23,59,59}, 6);
    z50_exmcu_rtc_tick(s);
    assert(!memcmp(s->exmcu_rtc+4, (uint8_t[]){27,0,0,0,0,0}, 6));
    s->exmcu_bridge_fd = 1;
    z50_exmcu_rtc_tick(s);
    assert(s->exmcu_rtc[9] == 0);
    memset(s, 0, sizeof(*s));
    s->graphics_profile = true;
    /* WI IRQ 99/100. Do not disturb the legacy IMP register file. */
    s->v6.imp_model = true;
    uint64_t val = 1;
    assert(!z50_imp_stream_access(s, 0x20380008, 4, true, &val));
    s->imp_stream = true;
    assert(!z50_imp_stream_access(s, 0x20380008, 2, true, &val));
    assert(!z50_imp_stream_access(s, 0x20380009, 4, true, &val));
    assert(!z50_imp_stream_access(s, 0x20380048, 4, true, &val));
    for (unsigned unit=0; unit<2; ++unit) {
        uint32_t base = 0x20380000u + 0x40000u * unit;
        unsigned line = 99 + unit;
        val = 1;
        assert(z50_h264_trace_access(s, base+8, 4, true, &val));
        s->frame_scene = NULL;
        z50_imp_stream_tick(s);
        assert(!s->v6.imp[unit].regs[9]);
        s->frame_scene = "imp-test";
        z50_imp_stream_tick(s);
        assert(!irq_levels[line] && s->v6.imp[unit].regs[9] == 0x1000);
        val = 0x3fffbfff;
        assert(z50_h264_trace_access(s, base+32, 4, true, &val));
        assert(irq_levels[line] && !irq_levels[100-unit]);
        val = 1;
        assert(z50_h264_trace_access(s, base+36, 4, true, &val));
        assert(z50_h264_trace_access(s, base+36, 4, false, &val));
        assert(val == 0x1000 && irq_levels[line]);
        assert(z50_h264_trace_access(s, base+36, 4, true, &val));
        assert(!irq_levels[line]);
        z50_imp_stream_tick(s);
        assert(irq_levels[line]);
        val = unit ? 0 : 1;
        assert(z50_h264_trace_access(s, base+(unit ? 0x84 : 12), 4, true, &val));
        assert(!s->imp_active[unit] && s->v6.imp[unit].regs[9] == (unit ? 0x14a1002 : 0x1001));
        val = 3;
        assert(z50_h264_trace_access(s, base, 4, true, &val));
        z50_imp_stream_tick(s);
        assert(!irq_levels[line] && !s->v6.imp[unit].regs[9]);
    }
    s->imp_uhd = true;
    val = 1;
    assert(z50_imp_stream_access(s, 0x20380084, 4, true, &val));
    assert(z50_imp_stream_access(s, 0x203c0084, 4, true, &val));
    assert(z50_imp_stream_access(s, 0x20380008, 4, true, &val));
    assert(s->imp_pair && s->imp_active[1]);
    z50_imp_stream_tick(s);
    assert(irq_levels[99] && irq_levels[100]);
    val = 0;
    assert(z50_imp_stream_access(s, 0x20380084, 4, true, &val));
    assert(!s->imp_pair && !s->imp_active[0] && !s->imp_active[1]);
    for (unsigned i = 0; i < 2; ++i) {
        assert(s->v6.imp[i].regs[9] == 0x14a1002);
        val = 0x14a1002;
        assert(z50_imp_stream_access(s, 0x20380024u + 0x40000u*i, 4, true, &val));
        assert(!irq_levels[99+i]);
    }
    s->imp_uhd = s->imp_stream = s->v6.imp_model = false;
    s->frame_scene = NULL;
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
    /* IMPTRAN0 WI zero destination at 720 x 480 x 4.
       Invalid commands must never report success or write to guest RAM. */
    s->idmac_error_irq = true;
    test_dma_writes = 0;
    fill_write(s, 4, 1);
    fill_write(s, 0x20, 2880);
    fill_write(s, 0x24, 2880);
    fill_write(s, 0x28, 480);
    fill_write(s, 0x30, 0);
    fill_write(s, 0x10, 1);
    assert(s->fill_regs[2] == 0x10 && !irq_levels[103] && s->fill_regs[4] == 2);
    fill_write(s, 4, 0x11);
    assert(irq_levels[103]);
    fill_write(s, 8, 1);
    assert(irq_levels[103]);
    fill_write(s, 8, 0x10);
    assert(!irq_levels[103] && !s->fill_regs[2]);
    fill_write(s, 0x30, 0xffffff00);
    fill_write(s, 0x10, 1);
    assert(irq_levels[103] && s->fill_regs[2] == 0x10 && !test_dma_writes);
    fill_write(s, 8, 0x10);
    s->v6.sensor_model = true;
    s->serial_initialized[8] = true;
    s->driver_fifo_depth = 64;
    /* S175 C2.60 SPI3 burst. Disconnected MISO returns all ones.
       Verify pending interrupts and RX are not hidden by the idle model. */
    Z50SerialSink *spi3 = &s->serial_sink[3];
    spi3->owner = s;
    spi3->channel = 3;
    uint64_t word = 1;
    assert(!z50_panel_access(s, 0x2c0a033c, 4, true, &word));
    s->serial_initialized[3] = true;
    assert(!z50_panel_access(s, 0x2c0a033c, 4, true, &word));
    s->spi3_fifo = true;
    s->serial_config[3][4] = 15 << 8;
    assert(z50_panel_access(s, 0x2c0a033c, 4, true, &word));
    uint16_t burst[] = {0x55,0x1fff,0x100,0x8c00};
    for (unsigned i=0; i<4; ++i) {
        word = burst[i];
        assert(z50_panel_access(s, 0x2c0a0300, 4, true, &word));
    }
    assert(spi3->count == 4 && !spi3->rx_count);
    z50_panel_complete(spi3);
    assert(!spi3->count && spi3->rx_count == 4 && spi3->pending == 7);
    for (unsigned i=0; i<4; ++i) {
        assert(z50_panel_access(s, 0x2c0a0304, 4, false, &word) && word == 0xffff);
    }
    assert(spi3->pending == 3);
    word = 3;
    assert(z50_panel_access(s, 0x2c0a0328, 4, true, &word) && !spi3->pending);
    word = 0;
    assert(z50_panel_access(s, 0x2c0a033c, 4, true, &word) && !spi3->active);
    /* S176: repeat via the virtual endpoint. Exercise masked GPIO, W1C,
     * invalid DMA, a real 2-word RAM transfer and both IRQ acknowledgments. */
    s->lens_enabled = s->exmcu_test_device = s->recovery_profile = true;
    s->exmcu_gpio_mask = s->exmcu_gpio_mode = 0x200;
    word = 1;
    assert(z50_panel_access(s, 0x2c0a033c, 4, true, &word));
    for (unsigned i=0; i<4; ++i) {
        word = burst[i];
        assert(z50_panel_access(s, 0x2c0a0300, 4, true, &word));
    }
    z50_panel_complete(spi3);
    assert(s->lens.waiting && s->lens_high && !s->exmcu_gpio_pending);
    z50_lens_phase(s);
    assert(!s->lens_high && s->exmcu_gpio_pending == 0x200 && !irq_levels[74]);
    word = 0;
    assert(z50_exmcu_access(s, 0x0426f000, 4, true, &word) && irq_levels[74]);
    assert(z50_panel_access(s, 0x2c0a033c, 4, true, &word));
    word = 0x200;
    assert(z50_exmcu_access(s, 0x0426f010, 4, true, &word) && !irq_levels[74]);
    s->serial_config[3][3] = 0x400;
    s->driver_control[0] = 0x80000000;
    const uint32_t desc[8] = {0x89000001,0x25180000,0x80000000,0x2c0a0300,
                              0x8a000001,0x26180000,0x2c0a0304,0x8000fffe};
    for (unsigned i=0; i<8; i++) {
        word = desc[i];
        assert(z50_peripheral_dma_access(s,0x2c020030+4*i,4,true,&word));
    }
    test_dma_writes = 0;
    memcpy(test_ram, "\x55\x01\x00\xaa", 4);
    word = 1;
    assert(z50_panel_access(s, 0x2c0a033c, 4, true, &word));
    z50_panel_complete(spi3);
    assert(!test_dma_writes && !s->lens.packets && !irq_levels[152] && !irq_levels[153]);
    word = 0x80000040;
    assert(z50_peripheral_dma_access(s,0x2c02004c,4,true,&word));
    z50_panel_complete(spi3);
    assert(test_dma_writes == 1 && !memcmp(test_ram+64,"\x55\x00\x01\xaa",4));
    assert(s->lens.packets == 1 && s->lens.waiting && !irq_levels[74]);
    assert(irq_levels[152] && irq_levels[153]);
    for (unsigned i=0; i<2; i++) {
        word = desc[4*i+1];
        assert(z50_peripheral_dma_access(s,0x2c020034+16*i,4,true,&word));
        assert(!irq_levels[152+i]);
    }
    z50_lens_phase(s);
    assert(irq_levels[74] && !s->lens.waiting);
    z50_panel_complete(spi3);
    assert(test_dma_writes == 1);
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
    /* S182: both channels use the same ring. A shadow read must
       never rearm a consumed slot, but rewriting the address must. */
    s->recovery_profile = true;
    s->frame_video = "test";
    s->iip_lv_clock = s->iip_fe_sync = s->iip_fresh_rows = true;
    s->engine_regs[4] = 0x71;
    for (unsigned ch = 0; ch < 2; ++ch) {
        s->image_command_config[ch][0] = 1;
        s->image_command_config[ch][4] = ch ? 0x604087e0 : 0x74011;
        s->image_command_config[ch][6] = ch ? 0x179 : 7;
        s->image_sequence_config[16*ch + 2] = 3;
    }
    uint64_t data = 0x81000000;
    assert(z50_capture_processing_access(s, 0x20102200, 4, true, &data));
    assert(z50_capture_processing_access(s, 0x201023e0, 4, true, &data));
    z50_iip_lv_tick(s);
    assert(irq_levels[102] && s->engine_regs[7] == 0x71);
    data = 0x71;
    assert(z50_engine_access(s, 0x2010001c, 4, true, &data));
    assert(!irq_levels[102]);
    assert(z50_capture_processing_access(s, 0x20102200, 4, false, &data));
    assert(data == 0x81000000);
    for (unsigned i=0; i<7; ++i) z50_iip_lv_tick(s);
    assert(s->engine_regs[7] == 0x61);
    data = 0x61;
    assert(z50_engine_access(s, 0x2010001c, 4, true, &data));
    z50_iip_lv_tick(s);
    assert(!irq_levels[102] && !s->engine_regs[7]);
    data = 0x81000000;
    assert(z50_capture_processing_access(s, 0x20102244, 4, true, &data));
    z50_iip_lv_tick(s);
    assert(s->engine_regs[7] == 0x10 && s->iip_frame_count == 10);
    data = 0x10;
    assert(z50_engine_access(s, 0x2010001c, 4, true, &data));
    data = 0x81000000;
    assert(z50_capture_processing_access(s, 0x20102200, 4, true, &data));
    for (unsigned i=0; i<6; ++i) z50_iip_lv_tick(s);
    assert(!irq_levels[102]);
    z50_iip_lv_tick(s);
    assert(irq_levels[102] && s->engine_regs[7] == 0x71);
    free(s);
    return 0;
}
'''


class GeneratedDeviceDispatchTests(unittest.TestCase):
    def test_real_fill_dma_and_single_spi_packet_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            overlay = generate_overlay(root)
            stub = QEMU_OSDEP_STUB
            stub = stub.replace('static inline void *qdev_get_gpio_in(', 'static int irq_levels[512];\nstatic inline void *qdev_get_gpio_in(')
            stub = stub.replace('qdev_get_gpio_in(DeviceState *d, int n) { (void)d; (void)n; return NULL;',
                                'qdev_get_gpio_in(DeviceState *d, int n) { (void)d; return &irq_levels[n + 32];')
            stub = stub.replace('(void)irq; (void)level;', 'if (irq) *(int *)irq = level;')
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
            cmd = [*gcc_command(), '-DZ50_NO_BUS_WAIT', '-O1', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter',
                   '-Wno-unused-function', '-Wno-missing-field-initializers',
                   '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
                   '-I' + str(root), '-I' + str(overlay), str(src), '-o', str(exe), '-lm']
            built = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            self.assertEqual(ran.returncode, 0, ran.stderr)


if __name__ == '__main__':
    unittest.main()
