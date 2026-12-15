# SPDX-License-Identifier: GPL-2.0-or-later
"""S154: keys, dials and touch for a live QEMU session, by the paths proven on a camera.

Source: USB remote control of a real Z50 (mv10/apps/fwpatch/rmt152.c FEE8, rmt153.c FEE9,
mv10/docs/04-USB-RU.md 8.3/8.8, camera-verified 2026-11-16 [K]):

  keys/dials  key codec output 0xc25565e8 (12 words, what NKA apps read) + codec message
              0xc18db06c = {0, 0xc25565e8} -> family-2 handler 0x101acc7b(message)
              -> 0x101acb5a copies into the key store 0xc1f94b84 and notifies the UI task.
              The state starts from the camera's idle frame 200 0 0 0 0 0 0 0 3 10000 0 0;
              only key bits change. Word 4 = MAIN (rear) dial delta, word 5 = SUB (front).
  touch       0x3C-byte event in the service's current event 0xc1f94f04, then the
              service's own calls: publisher 0x10214634(0, event) -> every subscriber under
              the service lock, log 0x1021472a(event). Panel 720x480 (service config).

The writes are exactly what the stock key codec and the stock touch driver write; nothing else
in guest memory is changed. In QEMU (2026-11-16) both paths return and the key store / service
log change as on the camera; whether a UI reacts depends on the UI running (it does not yet).
"""
import struct

import record_probe

KEY_STATE = 0xc25565e8
KEY_MESSAGE = 0xc18db06c
KEY_STORE = 0xc1f94b84
FAMILY2 = 0x101acc7b
IDLE = (0x200, 0, 0, 0, 0, 0, 0, 0, 3, 0x10000, 0, 0)

# name -> (word, mask), camera-verified: arrows, OK, MENU, half press, both dials [K]; others from
# the MCU key map (firewere/docs/KEYMAP-Z50-RU.md, codec offset = raw frame offset - 8)
KEYS = {
    'up': (0, 0x20), 'down': (0, 0x10), 'left': (0, 0x40), 'right': (0, 0x80),
    'ok': (1, 0x1), 'menu': (1, 0x8000), 'fn1': (0, 0x4000), 'fn2': (2, 0x4000),
    'i': (1, 0x400), 'ael': (0, 0x2000), 'iso': (1, 0x20000000), 'expcomp': (0, 0x400),
    'delete': (1, 0x4000), 'rec': (1, 0x2000), 'half': (0, 0x80000000), 'shutter': (0, 0x40000000),
}
DIAL_WORD = {'main': 4, 'sub': 5}

TOUCH_SERVICE = 0xc1f94e88          # +4 'TPIS'
TOUCH_EVENT = 0xc1f94f04
TOUCH_COUNTER = 0xc1f95018
TOUCH_PANEL = 0xc1f9501c            # width, height
TOUCH_PUBLISH = 0x10214634
TOUCH_LOG = 0x1021472a
TOUCH_LOG_STATE = 0xc18171a0        # +5 count, +6 start (100-entry ring at 0xc1f95130)


def _words(session, address, count):
    return list(struct.unpack(f'<{count}I', session.remote.memory(address, 4 * count)))


def _call(session, function, args):
    return record_probe.call_on(session, '02', function | 1, args, seconds=30)[0]


def submit_state(session, words):
    """One key frame through the stock path; returns the key store as the firmware copied it."""
    record_probe.write(session, KEY_STATE, struct.pack('<12I', *[w & 0xffffffff for w in words]))
    record_probe.write(session, KEY_MESSAGE, struct.pack('<II', 0, KEY_STATE))
    r0 = _call(session, FAMILY2, [KEY_MESSAGE])
    return r0, _words(session, KEY_STORE, 12)


def key_words(names=(), dial=None):
    words = list(IDLE)
    for name in names:
        if name not in KEYS:
            raise ValueError(f'unknown key {name!r}; known: {", ".join(sorted(KEYS))}')
        word, mask = KEYS[name]
        words[word] |= mask
    if dial:
        which, detents = dial
        words[DIAL_WORD[which]] = detents & 0xffffffff
    return words


def press(session, names):
    words = key_words(names)
    r0, store = submit_state(session, words)
    return dict(sent=[hex(w) for w in words], r0=r0, key_store=[hex(w) for w in store],
                copied=store == words)


def release(session):
    return press(session, ())


def turn(session, which, detents):
    """Dial detents: one frame with the delta, then the idle frame (as FEE8 does on the camera)."""
    if which not in DIAL_WORD:
        raise ValueError('dial is main (rear) or sub (front)')
    words = key_words(dial=(which, detents))
    r0, store = submit_state(session, words)
    _, after = submit_state(session, IDLE)
    return dict(sent=[hex(w) for w in words], r0=r0, copied=store == words,
                released=after == list(IDLE))


def touch_event(down, gesture, x, y, number=0):
    """Minimal single-finger event in the service's layout (mv10/docs/04-USB-RU.md 8.8)."""
    e = bytearray(0x3C)
    struct.pack_into('<I', e, 4, number)
    e[8], e[9], e[11] = int(down), gesture, 1 if down else 0
    struct.pack_into('<HHH', e, 0x10, 0x60 if down else 0, x, y)
    struct.pack_into('<H', e, 0x16, 1)
    struct.pack_into('<HH', e, 0x28, x, y)
    return bytes(e)


def touch_ready(session):
    tag = session.remote.memory(TOUCH_SERVICE + 4, 4)
    width, height = _words(session, TOUCH_PANEL, 2)
    return tag == b'TPIS', (width, height)


def tap(session, x, y):
    """Pressed + released 'touch' gesture through the service publisher and log."""
    ready, (width, height) = touch_ready(session)
    if not ready:
        raise RuntimeError('touch service object (TPIS) is not initialised')
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError(f'({x},{y}) is outside the {width}x{height} panel')
    number = _words(session, TOUCH_COUNTER, 1)[0]
    results = []
    for down in (1, 0):
        record_probe.write(session, TOUCH_EVENT, touch_event(down, 1, x, y, number))
        results.append(_call(session, TOUCH_PUBLISH, [0, TOUCH_EVENT]))
        _call(session, TOUCH_LOG, [TOUCH_EVENT])
    record_probe.write(session, TOUCH_COUNTER, struct.pack('<I', number + 1))   # as the service does
    log_count = session.remote.memory(TOUCH_LOG_STATE + 5, 1)[0]
    return dict(number=number, publish_r0=results, log_count=log_count, panel=[width, height])


def state(session):
    return dict(key_state=[hex(w) for w in _words(session, KEY_STATE, 12)],
                key_store=[hex(w) for w in _words(session, KEY_STORE, 12)],
                touch_ready=touch_ready(session)[0],
                touch_log_count=session.remote.memory(TOUCH_LOG_STATE + 5, 1)[0])


LCD = 0x20144000
LCD_REGISTERS = {'live_on': 0x110, 'live_format': 0x200, 'live_size': 0x204, 'live_position': 0x600,
                 'osd_on': 0x2110, 'osd_format': 0x2200, 'osd_size': 0x2204, 'osd_color': 0x2440,
                 'osd_alpha': 0x24c0}


def lcd(session):
    """The LCD controller registers the camera layout uses (all zero: the display was never set up)."""
    return {name: hex(_words(session, LCD + off, 1)[0]) for name, off in LCD_REGISTERS.items()}


# EX MCU status (family 1, reply id 3, 0x6a bytes) that reproduces the camera's APPCTL status.
# Camera 2026-11-16 (movie mode, USB FEE0): APPCTL ctx+0x13c = power-state object 0xc181bb64+0xe4 =
# 0 0x200 0 1 0 2 0 0 0x10000. The stock codec 0x10243464 (run per byte in Unicorn) maps status byte
# 0x15 -> bit 0x200 of word 1, byte 0x1c = 2 -> byte 12 bit 0 and byte 20 = 2, byte 0x68 = 1 -> byte 34.
# In QEMU (Z50_EXMCU_TEST_DEVICE + Z50_EXMCU_SYSTEM) st_14 0x1006b9c4 then receives exactly the camera's
# status and power SM 0x1005d4e0 gets event 3, but the power state byte ctx+0x138 stays 0 (camera 4):
# more MCU answers are missing (docs 15 section 7.6).
CAMERA_STATUS = {0x15: 1, 0x1c: 2, 0x68: 1}


def camera_status_body():
    body = bytearray(0x6a)
    body[0] = 3
    for offset, value in CAMERA_STATUS.items():
        body[offset] = value
    return bytes(body)


def camera_status_env():
    """device_env for Session(): the MCU system peer sends the camera's status instead of zeros."""
    return {'Z50_EXMCU_TEST_DEVICE': '1', 'Z50_EXMCU_SYSTEM': '1', 'Z50_EXMCU_SYSTEM_STATUS': '0',
            'Z50_EXMCU_SYSTEM_PUSH': camera_status_body().hex()}


APPCTL = 0xc181b090
APPCTL_CONTINUE = 0x1005d136        # APPCTL interface slot +0x14: posts message 0x02000001 -> state[+0x18]
APPCTL_REQUEST = 0x10099ec8         # (ctx, event, arg): event to the power SM 0x1005d4e0
POWER_STATES = (0xc181bb64, 0xc181b884, 0xc181bc78, 0xc181b6b0, 0xc181b96c,
                0xc181ba7c, 0xc181b49c, 0xc181b79c, 0xc181b584)   # table 0xc181b3e8, read on a camera


def power_state(session):
    """(state index ctx+0x138, previous +0x139, current state object ctx+0x134). Camera: 4, 2, 0xc181b96c."""
    raw = session.remote.memory(APPCTL + 0x134, 6)
    return raw[4], raw[5], struct.unpack('<I', raw[:4])[0]


def force_power_on(session, settle=8):
    """DIAGNOSTIC BYPASS, not a model: drive the power SM 0 -> 1 -> 2 -> 4 with the firmware's own calls.

    Needs camera_status_env() (st_14 must have run: power object +0xe0 == 2). Steps, QEMU 2026-11-16:
      0x1005d136(ctx, 0)          message 0x02000001 -> st_18 -> event 1        state 0 -> 1
      0x10099ec8(ctx, 8, 0)       event 8 (normally from a handler in table 0x11d28df0)  1 -> 2
      0x10099ec8(ctx, 1, 0)       event 1                                       2 -> 4
    State 4 = the camera's (shooting object 0xc181b96c, previous 2), but the display is still not started:
    the next gate is the device groups switched on by state 4 (0x1005c7f4 / 0x10097fc4), likely
    waiting for the unanswered MCU requests (channel 10 cmd 1, channel 17 cmd 3)."""
    steps = []
    for function, args in ((APPCTL_CONTINUE, [APPCTL, 0]), (APPCTL_REQUEST, [APPCTL, 8, 0]),
                           (APPCTL_REQUEST, [APPCTL, 1, 0])):
        _call(session, function, args)
        session.run_for(settle)
        steps.append(power_state(session)[:2])
    return steps
