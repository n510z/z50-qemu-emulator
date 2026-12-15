# SPDX-License-Identifier: GPL-3.0-or-later
"""Z50 C2.60 video research build v4: selectable 4K bitrate + raised time cap.

Builds on v3 (integrated 60/120/180 Mbit/s reader for 4K) and replaces the
flat 60-minute experiment with a PER-MODE recording cap equal to the firmware's
own structural ceiling: the native MP4 sample-index table holds 216000 entries
(proven by verify_video_v2.check_mux_layout), i.e. one entry per frame. The cap
for each mode is therefore floor(216000 * den / num) seconds, computed from the
real frame-rate fields in the mode table. Beyond that ceiling the native index
overflows and the file is corrupted, so this is NOT "unlimited" recording.

NOT an installable update. No menu rewrite, no update container, no signing key,
no sensor/encoder/SD model. 4K60 is absent from the hardware mode table and is
not added. Real recording and long-duration file integrity require the camera.
"""
import argparse
import binascii
import json
import struct
import build_z50 as b
import build_video_v2 as v2
from verify_z50 import MODES
from video_profiles_lab import PROFILES, assemble, constant
from z30_extensions.assembly import jump

PROPERTY = 0x151c
PROPERTY_STORAGE = 0xc24df40c
GET_PROPERTY = 0x100c487c
APPEND = b.BASE + 31404090 - 2
SIZE = 0x400
RATES = APPEND + 0x180
LABEL = APPEND + 0x100
LABEL_POINTERS = APPEND + 0x1a0
# Native stsz sample-index capacity from verify_video_v2.check_mux_layout.
FRAME_CAPACITY = 216000


def invoke(address, thumb=True):
    return constant('r12', address | 1 if thumb else address & ~1) + 'blx r12;'


def mode_caps(source):
    """Per-mode recording cap in ms, bounded by the native frame-index table."""
    caps = {}
    for resolution, fps in v2.LONG_MODES:
        pair = MODES.index((resolution, fps))
        record = source[b.TABLE - b.BASE + pair * 2 * 28:b.TABLE - b.BASE + pair * 2 * 28 + 28]
        num, den = struct.unpack_from('<2I', record, 4)
        seconds = FRAME_CAPACITY * den // num
        caps[(resolution, fps)] = (seconds * 1000, num, den, seconds)
    return caps


def parts(source):
    """Validated v4 edits and appended payload, reusable by later builds."""
    if len(source) != 31404090 or b.sha(source) != b.EG_SHA:
        raise ValueError('Requires exact stock Z50 C2.60 EG')
    # Identity guards inherited from v2/v3: quality callbacks, duration and
    # property-descriptor bindings, and the native record reader prologue.
    if struct.unpack_from('<2I', source, 0x11311d40 - b.BASE) != (0x1014cdb7, 0x1014ce4f):
        raise ValueError('Quality callback binding changed')
    if struct.unpack_from('<I', source, 0x1026f000 - b.BASE)[0] != v2.TIME_TABLE:
        raise ValueError('Duration table binding changed')
    start, count = struct.unpack_from('<2H', source, 0x1131e8d0 - b.BASE + (PROPERTY >> 8) * 28 + 12)
    assert count > (PROPERTY & 255)
    descriptor = 0x11313a30 + (start + (PROPERTY & 255)) * 16
    kind, length, storage, default = struct.unpack_from('<4I', source, descriptor - b.BASE)
    if (kind, length, storage) != (7, 4, PROPERTY_STORAGE):
        raise ValueError('Unexpected native quality-property descriptor')
    if source[b.COPY - b.BASE:b.COPY - b.BASE + len(b.COPY_PREFIX)] != b.COPY_PREFIX:
        raise ValueError('Unexpected native record reader')

    caps = mode_caps(source)
    # Gate edits unlock the existing two 4K quality values (from v2).
    edits = [b.Edit(a - b.BASE, bytes.fromhex(old), bytes.fromhex(new), label)
             for a, old, new, label in v2.GATES]
    # Per-mode time-cap edits replace the 29:59 (1799000 ms) limit.
    for (resolution, fps), (cap_ms, num, den, seconds) in caps.items():
        assert seconds * num <= FRAME_CAPACITY * den, 'Cap exceeds frame-index ceiling'
        for quality in (0, 1):
            address = v2.TIME_TABLE + (resolution * 7 + fps) * 8 + quality * 4
            edits.append(b.Edit(address - b.BASE, struct.pack('<I', 1799000),
                                struct.pack('<I', cap_ms),
                                f'Duration res={resolution} fps={fps} quality={quality} -> {seconds}s'))

    # Appended code: integrated three-profile bitrate reader (identical to v3).
    payload = bytearray(SIZE)
    code = assemble(f'''
        push {{r3-r7,lr}};mov r4,r0;mov r5,r1;mov r1,sp;
        {invoke(b.INDEX)}ldrb r6,[sp];movs r2,#28;mul r0,r6,r2;
        {constant('r1', b.TABLE)}add r1,r0;mov r0,r5;{invoke(0x10172fb4, False)}
        ldrb r0,[r4];cmp r0,#0;bne done;
        ldrb r0,[r4,#1];subs r0,#2;cmp r0,#2;bhi done;
        {constant('r0', PROPERTY)}mov r1,sp;{invoke(GET_PROPERTY)}
        cmp r0,#0;beq fallback;ldr r6,[sp];cmp r6,#2;bls selected;
        fallback:movs r6,#1;
        selected:{constant('r3', RATES)}add r3,r3,r6,lsl #3;
        ldr r0,[r3];ldr r1,[r3,#4];str r0,[r5,#20];str r1,[r5,#24];
        done:mov r0,r5;pop {{r3-r7,pc}};
    ''', APPEND)
    assert len(code) < 0x100
    payload[:len(code)] = code
    labels = assemble(f'''cmp r0,#2;bls selected;movs r0,#1;
        selected:{constant('r1', LABEL_POINTERS)}ldr r0,[r1,r0,lsl #2];bx lr;''', LABEL)
    payload[0x100:0x100 + len(labels)] = labels
    cursor = 0x200
    for index, (text, maximum, average) in enumerate(PROFILES):
        struct.pack_into('<2I', payload, 0x180 + index * 8, maximum * 1000000, average * 1000000)
        struct.pack_into('<I', payload, 0x1a0 + index * 4, APPEND + cursor)
        raw = text.encode('utf-16-le') + b'\0\0'
        payload[cursor:cursor + len(raw)] = raw
        cursor += len(raw)
    edits.append(b.Edit(b.COPY - b.BASE, source[b.COPY - b.BASE:b.COPY - b.BASE + 10],
                        jump(b.COPY, APPEND, 10), 'Integrated bitrate record reader'))
    return edits, payload, caps, descriptor, default


def check_reverse(source, image, edits):
    """Exact reverse-patch proof: restoring every edited byte reproduces stock."""
    restored = bytearray(image[:len(source) - 2])
    allowed = set()
    for edit in edits:
        restored[edit.offset:edit.offset + len(edit.expected)] = edit.expected
        allowed.update(range(edit.offset, edit.offset + len(edit.expected)))
    restored += binascii.crc_hqx(restored, 0).to_bytes(2, 'big')
    assert restored == source
    assert all(x == y or i in allowed for i, (x, y) in enumerate(zip(source[:-2], image)))
    assert binascii.crc_hqx(image, 0) == 0


def build(source):
    edits, payload, caps, descriptor, default = parts(source)
    image, report = b.apply_patch(source, edits, payload, expected_sha256=b.EG_SHA,
                                  base=b.BASE, capacity=len(source) - 2 + SIZE)
    check_reverse(source, image, edits)

    report.update(
        artifact_type='integrated decoded EG research image (v4)',
        firmware='Z50 first generation C2.60', native_entry=hex(b.COPY),
        profile_property=hex(PROPERTY), native_property_getter=hex(GET_PROPERTY),
        label_entry=hex(LABEL), property_descriptor=hex(descriptor),
        default_value_address=hex(default),
        profiles=[dict(label=n, maximum_mbps=m, average_mbps=a) for n, m, a in PROFILES],
        frame_index_capacity=FRAME_CAPACITY,
        recording_caps=[dict(resolution=r, fps_id=f, fps=round(caps[(r, f)][1] / caps[(r, f)][2], 2),
                             seconds=caps[(r, f)][3], minutes=round(caps[(r, f)][3] / 60, 1))
                        for (r, f) in v2.LONG_MODES],
        stock_cap_seconds=1799, unlimited_recording=False,
        cap_is_structural_frame_index_ceiling=True,
        three_choice_menu_implemented=False,
        profile_2_requires_diagnostic_property_injection=True,
        labels_rendered=False, flash_append_capacity_verified=False,
        installability_verified=False, full_update_container=False,
        signing_key_recovered=False, full_camera_boot_verified=False,
        video_recorded=False, four_k_60_exists_in_hardware=False,
        four_k_60_implemented=False, reverse_patch_verified=True)
    return image, report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=b.Path, required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.with_suffix('.json').exists():
        raise ValueError('Refusing to overwrite existing output')
    image, report = build((b.ROOT / 'firmware/extracted/z50-eg-stock.bin').read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as f:
        f.write(image)
    with args.output.with_suffix('.json').open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({'artifact': str(args.output), 'sha256': b.sha(image), 'size': len(image)}))


if __name__ == '__main__':
    main()
