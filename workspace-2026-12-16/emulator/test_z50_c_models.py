# SPDX-License-Identifier: GPL-3.0-or-later
"""C unit and isolated native-helper regressions, not T1-T7 acceptance.

Verifies:
  1. `prepare_z50.py` generates a private board and `gcc -fsyntax-only -Wall -Wextra -Werror`
     compiles both `nikon-z50-v6-models.h` and the entire `nikon-z50-display.c` with 0 errors.
  2. T1: `z50_image_dummy_ready` in `nikon-z50-isp.h` matches `upstream/z6-qemu/qemu/nikon-functional-isp.h`.
  3. T2: Sensor channel 8 (`0x2c0a0800`) parses big-endian register addresses (`0x81, reg_hi, reg_lo, data...`)
     and decodes the S48-diag window from register `0x0000` (`data+10 = first_row`, `data+12 = row_count`, u16 LE).
  4. Unconfigured sensor geometry/cadence remain unknown rather than defaulting to 4K/29.97.
  5. T4: ISP resizer (`0x20069d00..0x20069efc`) polyphase filter validation and 10-line stall behavior.
  6. Codec never fabricates completion; cache interval bookkeeping is correct.
  7. Selected native helpers execute actual EG images in Unicorn; recording stays unknown.
Generated-handler DMA/SPI tests are in test_z50_device_dispatch.py. Full QEMU
build, boot, MMIO regression and live-view reports are separate evidence.
"""
from pathlib import Path
import struct
import ctypes
from unittest.mock import patch
import subprocess
from host_gcc import gcc_command
import tempfile
import unittest

from overlay_fixture import generate_overlay
from blind_check_lab import (
    BASE,
    BlindCheckLab,
    RAW_HOOK_PROLOGUE,
    RAW_WRITER,
    ROOT,
    evaluate_firmware,
    load_c_models_lib,
    load_hardware_inputs,
    patch_image,
    send_sensor_mode_packets,
)

QEMU_OSDEP_STUB = r'''
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include <assert.h>
#include <sys/stat.h>
typedef char gchar;
typedef unsigned char guchar;
typedef size_t gsize;
typedef int gboolean;
typedef unsigned int guint;
typedef void* gpointer;
typedef const void* gconstpointer;
typedef int (*GCompareFunc)(gconstpointer a, gconstpointer b);
typedef struct { char *message; } GError;
typedef struct { uint8_t *data; guint len; } GByteArray;
typedef struct { char *data; guint len; } GArray;
typedef struct { char *str; gsize len; } GString;
typedef struct GHashTable GHashTable;
#define G_CHECKSUM_SHA256 0
#define G_GNUC_UNUSED __attribute__((unused))
#define g_autofree
#define g_autoptr(x) x*
#define g_assert(x) do { if (!(x)) abort(); } while (0)
#ifndef CLAMP
#define CLAMP(x, low, high) (((x) > (high)) ? (high) : (((x) < (low)) ? (low) : (x)))
#endif
#define GINT_TO_POINTER(i) ((gpointer)(intptr_t)(i))
#define GUINT_TO_POINTER(i) ((gpointer)(uintptr_t)(i))
static inline void *g_malloc(size_t n) { return malloc(n); }
static inline void *g_memdup2(const void *data, size_t n) {
    void *copy = malloc(n);
    if (copy) { memcpy(copy, data, n); }
    return copy;
}
static inline void *g_malloc0(size_t n) { return calloc(1, n); }
static inline void g_free(void *p) { free(p); }
static inline void g_error_free(GError *e) { free(e); }
#define g_new(T, n) ((T *)malloc((n) * sizeof(T)))
#define g_new0(T, n) ((T *)calloc((n), sizeof(T)))
#define g_clear_pointer(pp, destroy) do { if (*(pp)) { destroy(*(pp)); *(pp) = NULL; } } while (0)
static inline const char *g_getenv(const char *k) { return getenv(k); }
static inline int g_strcmp0(const char *a, const char *b) { if (!a || !b) return a == b ? 0 : (a ? 1 : -1); return strcmp(a, b); }
static inline uint64_t g_ascii_strtoull(const char *s, char **end, unsigned base) { return strtoull(s, end, base); }
static inline int64_t g_ascii_strtoll(const char *s, char **end, unsigned base) { return strtoll(s, end, base); }
static inline char *g_strdup_printf(const char *fmt, ...) { (void)fmt; return NULL; }
static inline char *g_compute_checksum_for_data(int t, const guchar *d, gsize l) { (void)t; (void)d; (void)l; return NULL; }
static inline gboolean g_file_get_contents(const char *f, gchar **c, gsize *l, GError **e) { (void)f; (void)c; (void)l; (void)e; return 0; }
static inline gboolean g_file_set_contents(const char *f, const gchar *c, long l, GError **e) { (void)f; (void)c; (void)l; (void)e; return 1; }
static inline int64_t g_get_monotonic_time(void) { return 0; }
static inline GByteArray *g_byte_array_new(void) { return NULL; }
static inline void g_byte_array_free(GByteArray *a, gboolean f) { (void)a; (void)f; }
static inline void g_byte_array_unref(GByteArray *a) { (void)a; }
static inline void g_byte_array_set_size(GByteArray *a, guint l) { (void)a; (void)l; }
static inline void g_byte_array_append(GByteArray *a, const uint8_t *d, guint l) { (void)a; (void)d; (void)l; }
static inline GArray *g_array_new(gboolean z, gboolean c, guint es) { (void)z; (void)c; (void)es; return NULL; }
static inline void g_array_free(GArray *a, gboolean f) { (void)a; (void)f; }
static inline void g_array_unref(GArray *a) { (void)a; }
static inline void g_array_set_size(GArray *a, guint l) { (void)a; (void)l; }
#define g_array_append_val(a, v) ((void)(a), (void)(v))
#define g_array_index(a, T, i) (((T *)((a)->data))[i])
static inline void g_array_sort(GArray *a, GCompareFunc f) { (void)a; (void)f; }
static inline GString *g_string_new(const char *init) { (void)init; return NULL; }
static inline void g_string_append_len(GString *s, const char *v, long l) { (void)s; (void)v; (void)l; }
static inline void g_string_append_printf(GString *s, const char *fmt, ...) { (void)s; (void)fmt; }
static inline char *g_string_free(GString *s, gboolean free_seg) { (void)s; (void)free_seg; return NULL; }
static inline GHashTable *g_hash_table_new_full(void *h, void *e, void *kd, void (*vd)(gpointer)) { (void)h; (void)e; (void)kd; (void)vd; return NULL; }
static inline gpointer g_hash_table_lookup(GHashTable *ht, gconstpointer k) { (void)ht; (void)k; return NULL; }
static inline void g_hash_table_insert(GHashTable *ht, gpointer k, gpointer v) { (void)ht; (void)k; (void)v; }
static inline void g_hash_table_replace(GHashTable *ht, gpointer k, gpointer v) { (void)ht; (void)k; (void)v; }
static inline gboolean g_hash_table_remove(GHashTable *ht, gconstpointer k) { (void)ht; (void)k; return 0; }
static inline void g_hash_table_remove_all(GHashTable *ht) { (void)ht; }
static inline guint g_hash_table_size(GHashTable *ht) { (void)ht; return 0; }
#define g_direct_hash NULL
#define g_direct_equal NULL
#ifndef CLAMP
#define CLAMP(x, lo, hi) ((x) < (lo) ? (lo) : ((x) > (hi) ? (hi) : (x)))
#endif

typedef uint64_t hwaddr;
#define HWADDR_PRIx PRIx64
typedef int MemTxResult;
typedef struct { unsigned int unspecified; } MemTxAttrs;
#define MEMTX_OK 0
#define MEMTX_DECODE_ERROR 2
#ifndef ARRAY_SIZE
#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
#endif
#ifndef MIN
#define MIN(a, b) (((a) < (b)) ? (a) : (b))
#endif
#ifndef MAX
#define MAX(a, b) (((int64_t)(a) > (int64_t)(b)) ? (a) : (b))
#endif
#define QEMU_BUILD_BUG_ON(x) _Static_assert(!(x), "build bug")
static inline int ctz32(uint32_t val) { return val ? __builtin_ctz(val) : 32; }
static inline uint64_t muldiv64(uint64_t a, uint32_t b, uint32_t c) { return (a * b) / c; }
static inline int qemu_strtou64(const char *s, const char **end, int base, uint64_t *res) { *res = strtoull(s, (char **)end, base); return 0; }
typedef struct Object { int dummy; } Object;
typedef struct DeviceState { Object parent; } DeviceState;
typedef struct SysBusDevice { DeviceState parent; } SysBusDevice;
typedef struct MemoryRegion { int dummy; } MemoryRegion;
typedef struct MemoryRegionOps {
    uint64_t (*read)(void *opaque, hwaddr addr, unsigned size);
    void (*write)(void *opaque, hwaddr addr, uint64_t data, unsigned size);
    MemTxResult (*read_with_attrs)(void *opaque, hwaddr addr, uint64_t *data, unsigned size, MemTxAttrs attrs);
    MemTxResult (*write_with_attrs)(void *opaque, hwaddr addr, uint64_t data, unsigned size, MemTxAttrs attrs);
    int endianness;
    struct { unsigned min_access_size, max_access_size; } valid;
    struct { unsigned min_access_size, max_access_size; } impl;
} MemoryRegionOps;
#define DEVICE_LITTLE_ENDIAN 0
typedef struct QEMUTimer { int dummy; } QEMUTimer;
typedef struct CharFrontend { int dummy; } CharFrontend;
typedef struct GICState {
    uint32_t ctlr, cpu_ctlr[2], priority_mask[2], running_priority[2], current_pending[2];
    struct { int enabled, pending, level, active, group; } irq_state[256];
    uint8_t priority1[256][2];
} GICState;
typedef struct A15MPPrivState { GICState gic; } A15MPPrivState;
typedef struct DriveInfo { int dummy; } DriveInfo;
typedef struct QemuConsole { int dummy; } QemuConsole;
typedef struct DisplaySurface { int dummy; } DisplaySurface;
typedef struct GraphicHwOps { void (*gfx_update)(void *opaque); } GraphicHwOps;
static inline QemuConsole *graphic_console_init(DeviceState *dev, uint32_t head, const GraphicHwOps *ops, void *opaque) { (void)dev; (void)head; (void)ops; (void)opaque; return NULL; }
static inline DisplaySurface *qemu_console_surface(QemuConsole *con) { (void)con; return NULL; }
static inline void *surface_data(DisplaySurface *s) { (void)s; return NULL; }
static inline int surface_width(DisplaySurface *s) { (void)s; return 640; }
static inline int surface_height(DisplaySurface *s) { (void)s; return 480; }
static inline int surface_stride(DisplaySurface *s) { (void)s; return 640 * 4; }
static inline void dpy_gfx_update_full(QemuConsole *con) { (void)con; }
static inline void dpy_gfx_update(QemuConsole *con, int x, int y, int w, int h) { (void)con; (void)x; (void)y; (void)w; (void)h; }
static inline void qemu_console_resize(QemuConsole *con, int w, int h) { (void)con; (void)w; (void)h; }
static inline DisplaySurface *qemu_create_displaysurface(int w, int h) { (void)w; (void)h; return NULL; }
static inline void dpy_gfx_replace_surface(QemuConsole *con, DisplaySurface *s) { (void)con; (void)s; }
typedef struct MachineState {
    const char *cpu_type;
    const char *firmware;
    struct { unsigned cpus; } smp;
} MachineState;
typedef struct MachineClass {
    const char *name;
    const char *desc;
    int max_cpus, min_cpus, default_cpus;
    bool no_serial, no_parallel;
    const char *default_cpu_type;
    void (*init)(MachineState *ms);
} MachineClass;
static MachineClass stub_mc = { .name = "nikon-z50-display" };
#define MACHINE_GET_CLASS(m) (&stub_mc)
#define NUM_GTIMERS 4
typedef struct CPUARMState {
    uint32_t regs[16], cpsr;
    bool thumb;
    struct { struct { uint64_t ctl; uint64_t cval; } c14_timer[NUM_GTIMERS]; } cp15;
} CPUARMState;
static inline uint32_t cpsr_read(CPUARMState *env) { return env->cpsr; }
typedef struct ARMCPU { CPUARMState env; } ARMCPU;
typedef struct CPUState { int cpu_index; bool halted; uint32_t interrupt_request; ARMCPU arm; } CPUState;
static CPUState *current_cpu = NULL;
#define CPU_FOREACH(cs) for (cs = current_cpu; cs != NULL; cs = NULL)
#define ARM_CPU(c) (&(c)->arm)
#define OBJECT(x) ((Object *)(x))
#define DEVICE(x) ((DeviceState *)(x))
#define SYS_BUS_DEVICE(x) ((SysBusDevice *)(x))
#define A15MPCORE_PRIV(x) ((A15MPPrivState *)(x))
#define TYPE_A15MPCORE_PRIV "a15mpcore_priv"
#define TYPE_SYSBUS_SDHCI "sysbus-sdhci"
#define TYPE_SD_CARD "sd-card"
#define IF_SD 0
#define ARM_CPU_IRQ 0
#define ARM_CPU_FIQ 1
#define ARM_CPU_VIRQ 2
#define ARM_CPU_VFIQ 3
#define QEMU_CLOCK_VIRTUAL 0
#define RUN_STATE_PAUSED 0
static int error_fatal;
static inline void vm_stop(int r) { (void)r; }
static inline void cpu_exit(CPUState *c) { (void)c; }
static inline void error_report(const char *fmt, ...) { (void)fmt; }
static inline int64_t qemu_clock_get_ns(int type) { (void)type; return 0; }
static inline QEMUTimer *timer_new_ns(int type, void (*cb)(void *), void *opaque) { (void)type; (void)cb; (void)opaque; return NULL; }
static inline void timer_mod(QEMUTimer *t, int64_t expire) { (void)t; (void)expire; }
static inline void timer_del(QEMUTimer *t) { (void)t; }
static inline void timer_free(QEMUTimer *t) { (void)t; }
static inline bool timer_pending(QEMUTimer *t) { (void)t; return false; }
static inline void *qdev_get_gpio_in(DeviceState *d, int n) { (void)d; (void)n; return NULL; }
static inline void qemu_set_irq(void *irq, int level) { (void)irq; (void)level; }
static inline void cpu_physical_memory_read(hwaddr addr, void *buf, size_t len) { (void)addr; memset(buf, 0, len); }
static inline void cpu_physical_memory_write(hwaddr addr, const void *buf, size_t len) { (void)addr; (void)buf; (void)len; }
static inline uint16_t lduw_le_p(const void *p) { uint16_t v; memcpy(&v, p, 2); return v; }
static inline uint32_t ldl_le_p(const void *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static inline uint32_t ldl_p(const void *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static inline void stw_le_p(void *p, uint16_t v) { memcpy(p, &v, 2); }
static inline void stl_le_p(void *p, uint32_t v) { memcpy(p, &v, 4); }
static inline void stl_p(void *p, uint32_t v) { memcpy(p, &v, 4); }
static inline DriveInfo *drive_get(int type, int bus, int unit) { (void)type; (void)bus; (void)unit; return NULL; }
static inline void *blk_by_legacy_dinfo(DriveInfo *di) { return di; }
static inline int qemu_chr_fe_write_all(CharFrontend *c, const uint8_t *buf, int len) { (void)c; (void)buf; return len; }
static inline bool qemu_chr_fe_backend_connected(CharFrontend *c) { (void)c; return false; }
static inline void qemu_chr_fe_init(CharFrontend *c, void *s, int *err) { (void)c; (void)s; (void)err; }
static inline void *qemu_chr_find(const char *name) { (void)name; return NULL; }
static inline void qemu_system_shutdown_request(int reason) { (void)reason; }
#define SHUTDOWN_CAUSE_GUEST_SHUTDOWN 0
static inline bool qtest_enabled(void) { return false; }
static inline MemoryRegion *get_system_memory(void) { return NULL; }
static inline Object *object_new(const char *t) { (void)t; return NULL; }
static inline void object_property_set_int(Object *o, const char *n, int64_t v, int *e) { (void)o; (void)n; (void)v; (void)e; }
static inline void object_property_set_bool(Object *o, const char *n, bool v, int *e) { (void)o; (void)n; (void)v; (void)e; }
static inline void qdev_realize(DeviceState *d, void *b, int *e) { (void)d; (void)b; (void)e; }
static inline void qdev_realize_and_unref(DeviceState *d, void *b, int *e) { (void)d; (void)b; (void)e; }
static inline DeviceState *qdev_new(const char *t) { (void)t; return NULL; }
static inline void qdev_prop_set_uint32(void *d, const char *n, uint32_t v) { (void)d; (void)n; (void)v; }
static inline void qdev_prop_set_drive_err(DeviceState *d, const char *n, void *v, int *e) { (void)d; (void)n; (void)v; (void)e; }
static inline void *qdev_get_child_bus(DeviceState *d, const char *n) { (void)d; (void)n; return NULL; }
static inline void sysbus_realize_and_unref(SysBusDevice *d, int *e) { (void)d; (void)e; }
static inline void sysbus_mmio_map(SysBusDevice *d, int n, hwaddr a) { (void)d; (void)n; (void)a; }
static inline void sysbus_connect_irq(SysBusDevice *d, int n, void *irq) { (void)d; (void)n; (void)irq; }
static inline DeviceState *qemu_get_cpu(int i) { (void)i; return NULL; }
static inline void memory_region_init_io(MemoryRegion *mr, Object *o, const MemoryRegionOps *ops, void *op, const char *n, uint64_t s) { (void)mr; (void)o; (void)ops; (void)op; (void)n; (void)s; }
static inline void memory_region_add_subregion_overlap(MemoryRegion *mr, hwaddr a, MemoryRegion *sub, int prio) { (void)mr; (void)a; (void)sub; (void)prio; }
static inline void memory_region_add_subregion(MemoryRegion *mr, hwaddr a, MemoryRegion *sub) { (void)mr; (void)a; (void)sub; }
static inline void memory_region_init_rom(MemoryRegion *mr, Object *o, const char *n, uint64_t s, int *e) { (void)mr; (void)o; (void)n; (void)s; (void)e; }
static inline void memory_region_init_ram(MemoryRegion *mr, Object *o, const char *n, uint64_t s, int *e) { (void)mr; (void)o; (void)n; (void)s; (void)e; }
static inline void memory_region_init_alias(MemoryRegion *mr, Object *o, const char *n, MemoryRegion *orig, hwaddr off, uint64_t s) { (void)mr; (void)o; (void)n; (void)orig; (void)off; (void)s; }
static inline void *memory_region_get_ram_ptr(MemoryRegion *mr) { (void)mr; return NULL; }
static inline void rom_add_blob_fixed(const char *n, const void *d, size_t l, hwaddr a) { (void)n; (void)d; (void)l; (void)a; }
typedef struct { uint32_t version; } SDHCIStub;
static SDHCIStub sdhci_stub;
#define SYSBUS_SDHCI(x) (&sdhci_stub)
#define ARM_CPU_TYPE_NAME(x) x
#define DEFINE_MACHINE_ARM(namestr, initfn) static void __attribute__((unused)) _reg_machine(MachineClass *mc) { initfn(mc); }
'''


class Z50CModelsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_c_models_lib()
        cls.sensor_modes, cls.win_doc = load_hardware_inputs()

    def test_prepare_z50_and_gcc_compile_nikon_z50_display_c(self):
        """prepare_z50.py generates nikon-z50-display.c and nikon-z50-isp.h that compile cleanly with gcc -Werror."""
        with tempfile.TemporaryDirectory() as d:
            dp = Path(d)
            qemu_dir = generate_overlay(dp)
            for sub in ('qemu', 'qapi', 'hw/arm', 'hw/cpu', 'hw/sd', 'system', 'chardev', 'target/arm', 'ui'):
                (dp / sub).mkdir(parents=True, exist_ok=True)
            (dp / 'qemu/osdep.h').write_text(QEMU_OSDEP_STUB, encoding='utf-8')
            for h in (
                'qemu/cutils.h', 'qemu/error-report.h', 'qapi/error.h', 'hw/boards.h',
                'hw/arm/machines-qom.h', 'hw/loader.h', 'hw/cpu/a15mpcore.h',
                'hw/qdev-properties.h', 'hw/irq.h', 'hw/sd/sdhci.h', 'hw/sd/sd.h',
                'hw/qdev-properties-system.h', 'system/blockdev.h', 'chardev/char-fe.h',
                'qemu/timer.h', 'qemu/host-utils.h', 'qemu/sockets.h', 'target/arm/cpu.h', 'system/runstate.h',
                'ui/console.h',
            ):
                (dp / h).write_text('/* stub */\n', encoding='utf-8')
            cmd = [
                *gcc_command(), '-fsyntax-only', '-DZ50_NO_BUS_WAIT', '-Wall', '-Wextra', '-Werror',
                '-Wno-unused-parameter', '-Wno-unused-function', '-Wno-missing-field-initializers',
                f'-I{dp}', f'-I{qemu_dir}',
                str(qemu_dir / 'nikon-z50-display.c'),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_t1_z6_isp_dummy_drain_ported(self):
        """nikon-z50-isp.h implements the 448-byte format-2 dummy drain from upstream/z6-qemu."""
        isp_h = (ROOT / 'emulator/qemu/nikon-z50-isp.h').read_text(encoding='utf-8')
        self.assertIn('z50_image_dummy_ready', isp_h)
        self.assertIn('r[0x48 / 4] == 0x0014000e && r[0x300 / 4] == 2', isp_h)
        self.assertIn('z50_copy_ram_range(r[0x310 / 4], 448)', isp_h)

    def test_t2_sensor_channel8_wire_order_and_reg_0000_window(self):
        """Channel 8 parses 0x81,reg_hi,reg_lo,data... and extracts window from register 0x0000 (+10, +12)."""
        m = self.lib.z50_v6_alloc()
        try:
            send_sensor_mode_packets(self.lib, m, self.win_doc, 'uhd_4k')
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_y0'), 308)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_rows'), 3174)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_active_rows'), 3174)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_decimation'), 1)

            send_sensor_mode_packets(self.lib, m, self.win_doc, 'photo_lv')
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_y0'), 106)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_rows'), 1132)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_active_rows'), 1132)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_decimation'), 3)
        finally:
            self.lib.z50_v6_free(m)

    def test_t7_cache_coherency_s28_violation_vs_s29_clean(self):
        """Isolated cache contract detects dirty DMA; this does not test CP15 integration."""
        m = self.lib.z50_v6_alloc()
        try:
            buf_addr = 0xc2900000
            self.lib.z50_v6_cache_cpu_write(m, buf_addr + 0x3c, 4, 0x11e14020)
            v1 = self.lib.z50_v6_cache_dma_read(m, buf_addr, 0x40, b'sdhci_adma2')
            self.assertEqual(v1, 1)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'cache_dma_violations'), 1)

            # S29 cleans the buffer before SD card DMA write
            self.lib.z50_v6_cache_clean(m, buf_addr, 0x40)
            v2 = self.lib.z50_v6_cache_dma_read(m, buf_addr, 0x40, b'sdhci_adma2')
            self.assertEqual(v2, 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_native_stages_do_not_claim_recording(self):
        lab = BlindCheckLab()
        for name in ('S13', 'S24', 'S33', 'S34', 'S35', 'S37', 'S40', 'S42', 'S44', 'S45'):
            with self.subTest(firmware=name):
                res = evaluate_firmware(lab.images[name], 'fhd_record' if name == 'S24' else '4k_record')
                self.assertEqual(res['execution_backend'], 'unicorn')
                self.assertIsNone(res['mov_created'])
                self.assertIsNone(res['unique_mov_fps'])
                self.assertFalse(res['recording_verified'])
                self.assertTrue(res['native_mmio_writes'])
                self.assertEqual(res['isp_stalled'], name in ('S42', 'S44'))
                if name in ('S42', 'S44'):
                    self.assertEqual(res['isp_line_count_0x20069548'], 10)
                    self.assertEqual(res['status_0x20068210'], '0x100')
                elif name != 'S24':
                    self.assertEqual(res['isp_line_count_0x20069548'], 2268)

        hooked = evaluate_firmware(lab.images['S40'])
        unhooked = patch_image(lab.images['S40'], [(RAW_WRITER - BASE, RAW_HOOK_PROLOGUE)])
        self.assertEqual(hooked['raw_rows'], 3728)
        self.assertEqual(evaluate_firmware(unhooked)['raw_rows'], 3174)

    def test_missing_images_cannot_be_replaced_by_synthetic_firmware(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch('blind_check_lab.ROOT', Path(directory)):
                with self.assertRaises(FileNotFoundError):
                    BlindCheckLab()

    def test_execution_requires_unicorn_and_valid_mode(self):
        with patch('blind_check_lab.HAS_UNICORN', False):
            with self.assertRaisesRegex(RuntimeError, 'Unicorn is required'):
                evaluate_firmware(bytes(64))
        with self.assertRaises(ValueError):
            evaluate_firmware(bytes(64), 'misspelled_mode')

    def test_cache_middle_clean_and_slot_reuse(self):
        m = self.lib.z50_v6_alloc()
        try:
            base = 0xc2900000
            self.lib.z50_v6_cache_cpu_write(m, base, 192, 0x10020000)
            self.lib.z50_v6_cache_clean(m, base + 64, 64)
            self.assertEqual(self.lib.z50_v6_cache_dma_read(m, base + 64, 64, b'test'), 0)
            self.assertEqual(self.lib.z50_v6_cache_dma_read(m, base, 64, b'test'), 1)
            self.assertEqual(self.lib.z50_v6_cache_dma_read(m, base + 128, 64, b'test'), 1)
            self.lib.z50_v6_cache_clean(m, base, 192)
            for i in range(4100):
                self.lib.z50_v6_cache_cpu_write(m, base, 64, 0x10020000 + i)
                self.lib.z50_v6_cache_clean(m, base, 64)
            self.lib.z50_v6_cache_cpu_write(m, base, 64, 0x10020000)
            self.assertEqual(self.lib.z50_v6_cache_dma_read(m, base, 64, b'test'), 1)
        finally:
            self.lib.z50_v6_free(m)

    def test_cache_top_address_and_zero_length_clean(self):
        m = self.lib.z50_v6_alloc()
        try:
            self.lib.z50_v6_cache_cpu_write(m, 0xfffffffc, 4, 0x10020000)
            self.lib.z50_v6_cache_clean(m, 0xfffffffc, 0)
            self.assertEqual(self.lib.z50_v6_cache_dma_read(m, 0xfffffffc, 4, b'test'), 1)
            self.lib.z50_v6_cache_clean(m, 0xfffffffc, 4)
            self.assertEqual(self.lib.z50_v6_cache_dma_read(m, 0xfffffffc, 4, b'test'), 0)
        finally:
            self.lib.z50_v6_free(m)

    def test_identity_filter_packs_every_pixel_and_guards_output(self):
        m = self.lib.z50_v6_alloc()
        try:
            packet = bytearray([0x81, 0, 0] + [0] * 21)
            struct.pack_into('<HH', packet, 13, 0, 5)
            wire = (ctypes.c_uint8 * len(packet)).from_buffer_copy(packet)
            self.lib.z50_v6_send_sensor_packet(m, wire, len(wire))
            # Real stock geometry so the (out_w, b) acceptance table can judge
            # the frame: Z50 1/1 record 0x1136e034 is 1866 wide with b=333.
            width, height, out_stride, in_stride = 1866, 2, 2799, 3732
            regs = {0x20069d00: height << 16, 0x20069e78: height << 16,
                    0x20069e70: (width << 16) | width, 0x20069ed4: height,
                    0x20069ee8: 1, 0x20069eec: (333 << 16) | 2, 0x20069a08: out_stride,
                    0x20069e84: 1, 0x20069eac: 1,
                    0x20069e94: 128, 0x20069ebc: 128}
            for addr, val in regs.items():
                self.lib.z50_v6_mmio_write(m, addr, 4, val)
            src = (ctypes.c_uint8 * (in_stride * height))()
            samples = []
            for y in range(height):
                row = [(1000 + y * width + x) & 4095 for x in range(width)]
                samples.append(row)
                for x in range(width):
                    struct.pack_into('<H', src, y * in_stride + 2 * x, row[x])
            need = out_stride * height
            dst = (ctypes.c_uint8 * (need + 1))(*([0xa5] * (need + 1)))
            self.assertEqual(self.lib.z50_v6_process_buffer(m, src, len(src), in_stride, dst, need - 1), 0)
            self.assertEqual(bytes(dst), bytes([0xa5] * (need + 1)))
            self.assertEqual(self.lib.z50_v6_process_buffer(m, src, len(src), in_stride, dst, need), 1)
            self.assertEqual(dst[need], 0xa5)
            for y in range(height):
                packed = int.from_bytes(bytes(dst[y*out_stride:(y+1)*out_stride]), 'little')
                self.assertEqual([(packed >> (12*x)) & 4095 for x in range(width)], samples[y])
            # Missing evidence blocks completion without inventing hardware IRQs.
            before = bytes(dst)
            self.lib.z50_v6_mmio_write(m, 0x20069eec, 4, (600 << 16) | 2)
            self.assertEqual(self.lib.z50_v6_process_buffer(m, src, len(src), in_stride, dst, need), 0)
            self.assertEqual(bytes(dst), before)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'isp_stalled'), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'isp_failure'), 6)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'imp_b_unknown_pair'), (1866 << 16) | 600)
            self.lib.z50_v6_mmio_write(m, 0x20069eec, 4, (333 << 16) | 2)
            self.lib.z50_v6_mmio_write(m, 0x20069e94, 4, 127)
            self.assertEqual(self.lib.z50_v6_process_buffer(m, src, len(src), in_stride, dst, need), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'isp_stalled'), 1)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'isp_failure'), 3)
        finally:
            self.lib.z50_v6_free(m)

    def test_no_sensor_window_or_codec_completion_at_reset(self):
        m = self.lib.z50_v6_alloc()
        try:
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_active_rows'), 0)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'frame_period_ns'), 0)
            # A mode hint alone must not manufacture the missing window packet.
            pkt = (ctypes.c_uint8 * 5)(0x81, 8, 0, 2, 0)
            self.lib.z50_v6_send_sensor_packet(m, pkt, len(pkt))
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'sensor_window_rows'), 0)
            for addr in (0x24070000, 0x24070004, 0x24070010, 0x24070100):
                self.lib.z50_v6_mmio_write(m, addr, 4, 1)
            self.assertEqual(self.lib.z50_v6_get_u32(m, b'h264_frames_encoded'), 0)
            self.assertEqual(self.lib.z50_v6_mmio_read(m, 0x240704f4, 4), 0)
            self.assertEqual(self.lib.z50_v6_mmio_read(m, 0x240704f0, 4), 0)
        finally:
            self.lib.z50_v6_free(m)


if __name__ == '__main__':
    unittest.main()
