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


def submit_state(session, words, **diagnostic):
    """One key frame through the stock path; returns the key store as the firmware copied it."""
    record_probe.write(session, KEY_STATE, struct.pack('<12I', *[w & 0xffffffff for w in words]))
    record_probe.write(session, KEY_MESSAGE, struct.pack('<II', 0, KEY_STATE))
    r0 = record_probe.call_on(session, '02', FAMILY2, [KEY_MESSAGE], seconds=30, **diagnostic)[0]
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


def live_key(session, name):
    """Pulse a key while preserving the other switches in the current MCU report."""
    baseline = _words(session, KEY_STORE, 12)
    down = list(baseline)
    half = None
    if name == 'shutter':
        word, mask = KEYS['half']
        down[word] |= mask
        half = list(down)
        submit_state(session, half)
        session.run_for(.25)
    word, mask = KEYS[name]
    down[word] |= mask
    _, pressed = submit_state(session, down)
    session.run_for(.25)
    if half is not None:
        submit_state(session, half)
        session.run_for(.1)
    _, released = submit_state(session, baseline)
    return dict(key=name, edge=down != baseline, press_copied=pressed == down,
                release_copied=released == baseline)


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
# Camera 2026-11-18 POWER-ON journal (WN via SAPP resume-r13, mv10 evidence SAPP-RESUME-R13-2026-11-18,
# mv10 docs 15 section 7.11): st_14 received word 1 = 0x8, not 0x200; the running camera reads 0x8 too.
# Codec 0x10243464: word-1 bit k <- status byte 0x0c + k, so 0x8 = byte 0x0f (0x200 = byte 0x15, the
# 2026-11-16 reading of a camera already on). With 0x8 the camera powers 0 -> 1 -> 2 -> 4 by itself.
CAMERA_STATUS_1116 = {0x15: 1, 0x1c: 2, 0x68: 1}
CAMERA_STATUS = {0x0f: 1, 0x1c: 2, 0x68: 1}


def camera_status_body():
    body = bytearray(0x6a)
    body[0] = 3
    for offset, value in CAMERA_STATUS.items():
        body[offset] = value
    return bytes(body)


# S157 power-on frames the MCU sends unrequested (camera 2026-11-18, WO, USB FEE0 reads, mv10 evidence
# SAPP-RESUME-R13-2026-11-18/emu-inputs). Channel 0x10 = settings backup: EG receiver 0x1008e93a, decoder
# 0x10242608 (body [0]=1 decoder index, [4]=1 valid, +8 {off0, size0, off1, size1} then data) -> event
# 0x03020001 -> groups 0x32 (0xc24f5414, 0x34 B) and 0x33 (0xc24f5448, 0x18 B) restored and setting 0x3400
# = 1, which the startup window 0x101fe95c polls; without it QEMU waits there forever. Group values are the
# camera's (cam-settings-c24df000.bin). Channel 2 = key frame, decoder 0x10245fd6 (body [0]=1, 0x79 bytes;
# solved in Unicorn: [4]=1 -> word0 0x200, [0xf]=3 -> word8 3, [0x57]=1 -> word9 0x10000 = IDLE). Route 2 as
# in the camera's unsolicited frames (raw buffer 0xc1d6c9a4). Delays are QEMU virtual milliseconds.
BACKUP_GROUP_32 = bytes.fromhex('00000000de150000ac1e00000000000060000000db8ec423'
                                '00000000000000000000000000000000000000000000000000000000')
BACKUP_GROUP_33 = bytes.fromhex('00000000010c0c0c0c0c0c0c0c0c0c0c50042003cb5500f4')


def backup_body():
    head = struct.pack('<4I', 0, len(BACKUP_GROUP_32), len(BACKUP_GROUP_32), len(BACKUP_GROUP_33))
    return bytes([1, 0, 0, 0, 1, 0, 0, 0]) + head + BACKUP_GROUP_32 + BACKUP_GROUP_33


def idle_key_body():
    body = bytearray(0x79)
    body[0], body[4], body[0xf], body[0x57] = 1, 1, 3, 1
    return bytes(body)


# Channel 4, body type 0x13 (0x60 bytes = 24 words): decoder 0x10242bae copies the body as is (the first after
# boot -> buffer 0xc25545c4 as type 0x13, later ones -> 0xc25546b4 as type 0x15). The 0x101f9xxx service
# (events 0x042c00xx) copies 0x4c bytes to 0xc2358390 (0x101f924a). This alone does NOT set the startup
# result byte 0xc18bd0e0: the separate type-3 battery information below supplies the missing flag.
# Words = the two camera buffers
# (cam-ch4-bodies.json); field meanings are not modeled (battery-like values).
CH4_TYPE13_FIRST = {0: 0x13, 1: 0xf1, 2: 0xbdd, 4: 0x0b110b11, 5: 0x0b110b11, 10: 0x1e, 11: 0x07130000,
                    12: 0x054405d2, 13: 0x783}
CH4_TYPE13_LATER = {0: 0x13, 10: 0xf, 11: 0x05b2099b, 12: 0x04a005b9}


def _words24(words):
    return struct.pack('<24I', *(words.get(i, 0) for i in range(24)))


def ch4_first_body():
    return _words24(CH4_TYPE13_FIRST)


def ch4_later_body():
    return _words24(CH4_TYPE13_LATER)


# S158: camera read-only FEE2 capture hardware-evidence/camera/s158-battery-info.json:
# 0xc2554458 == 0xc1d896d4 == 0xc2358338 (72-byte decoded battery information).
# Invert the stock decoder 0x102428e2: output byte +7 <- body +8,
# output +0x45 <- body +0x25; output word 0 = 1 for a 40-byte body.
# Wire type 3 becomes receiver type 0x0c, event 0x43090001 -> 0x43090010
# -> 0x101f93de -> task flag 0x10. Type 0x13 alone cannot supply this event.
# Reserved wire bytes are zero; this is a reconstructed frame, not a raw capture.
def battery_info_body():
    body = bytearray(0x28)
    body[0], body[8], body[0x25] = 3, 1, 0x10
    return bytes(body)


BOOT_FRAMES = ((500, 0x10, 2, backup_body), (200, 4, 2, ch4_first_body),
               (200, 4, 2, battery_info_body), (800, 4, 2, ch4_later_body),
               (1300, 2, 2, idle_key_body))


def boot_frames_env():
    return ';'.join(f'{delay}:{channel}:{route}:{body().hex()}' for delay, channel, route, body in BOOT_FRAMES)


def camera_status_env():
    """device_env for Session(): the MCU system peer sends the camera's status instead of zeros,
    then power-on frames (settings backup, battery information/status, idle keys).
    Battery/key wire frames are reconstructed from camera decoder output; this
    profile includes an experimental MMA8452Q-compatible static +X gravity
    source. Exact chip identity/motion interrupts are unverified; this does not
    establish autonomous display/live-view readiness."""
    return {'Z50_ORIENTATION_VARIANT': '1', 'Z50_ORIENTATION_MODEL': '1',
            'Z50_EXMCU_TEST_DEVICE': '1', 'Z50_EXMCU_SYSTEM': '1', 'Z50_EXMCU_SYSTEM_STATUS': '0',
            'Z50_EXMCU_SYSTEM_PUSH': camera_status_body().hex(), 'Z50_EXMCU_BOOT_FRAMES': boot_frames_env()}


def shooting_env():
    env = camera_status_env()
    # SYSTEM_PUSH repeats its packet after every answered command. Queue the
    # power-on status once with the other unsolicited boot packets.
    status = env.pop('Z50_EXMCU_SYSTEM_PUSH')
    env['Z50_EXMCU_BOOT_FRAMES'] = '1:1:2:' + status + ';' + env['Z50_EXMCU_BOOT_FRAMES']
    env.update(Z50_EXMCU_LENS_ACK='1', Z50_LCD_SCANOUT_TEST='1',
               Z50_TG_PERIODIC_TEST='1', Z50_TG_PAIRED_TEST='1')
    return env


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
