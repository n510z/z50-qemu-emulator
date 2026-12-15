"""S164: compile the bridge only when the real qemu/sockets.h is present (host model tests use API stubs)."""
from pathlib import Path
BS = chr(92)
p = Path(r'Z:\proshivka\emulator\emulator\prepare_z50.py'); t = p.read_text(encoding='utf-8')
if 'S164 bridge guard' in t:
    raise SystemExit('already guarded')
head = "= '''static bool z50_exmcu_bridge_io(Z50LabState *s, uint8_t *buf, size_t len, bool out)\n"
assert t.count(head) == 1
t = t.replace(head, "= '''#ifdef QEMU_SOCKETS_H /* S164 bridge guard: host tests stub qemu/sockets.h */\nstatic bool z50_exmcu_bridge_io(Z50LabState *s, uint8_t *buf, size_t len, bool out)\n")
tail = """    timer_mod(s->exmcu_bridge_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000LL);
}

/* Z50_EXMCU_BOOT_FRAMES"""
assert t.count(tail) == 1
t = t.replace(tail, """    timer_mod(s->exmcu_bridge_timer, qemu_clock_get_ns(QEMU_CLOCK_VIRTUAL) + 1000000LL);
}
#else
static void z50_exmcu_bridge_send(Z50LabState *s, const uint8_t *tx) { (void)s; (void)tx; }
static void z50_exmcu_bridge_init(Z50LabState *s) { s->exmcu_bridge_fd = -1; }
#endif

/* Z50_EXMCU_BOOT_FRAMES""")
p.write_text(t, encoding='utf-8')
print('ok')
