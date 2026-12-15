# SPDX-License-Identifier: GPL-3.0-or-later
"""Z50 C2.60 video research build v6: three bitrate profiles for 4K and Full HD.

v5 (three-row movie-quality menu, per-mode recording caps) with a reader that
applies the selected profile to 4K 30/25/24 and also to 1080p 60/50 and
1080p 30/25/24. Profiles 0 and 1 equal stock "normal" and "high" in every
group; only profile 2 exceeds stock. Slow motion, 120/100p and 720p untouched.

No new resolutions or frame rates: those are separate camera modes (sensor
readout, ISP and encoder setup) that this project cannot model or test.
NOT an installable update container; see output/install-v6 for the module.
"""
import argparse
import json
import struct
import build_z50 as b
import build_video_v4 as v4
import build_video_v5 as v5
from video_profiles_lab import assemble, constant

RATES = v5.MENU + 0x340
GROUPS = ('4K 30/25/24p', '1080 60/50p', '1080 30/25/24p')
# (maximum, average) Mbit/s per profile value 0/1/2 and group.
PROFILES = {
    0: ((72, 60), (28, 24), (14, 12)),
    1: ((144, 120), (56, 48), (28, 24)),
    2: ((216, 180), (108, 90), (72, 60)),
}
LABELS = {0: 'Низкий 4K60 FHD24/12',
          1: 'Средний 4K120 FHD48/24',
          2: 'Высокий 4K180 FHD90/60'}


def reader():
    invoke = v4.invoke
    return assemble(f'''
        push {{r3-r7,lr}};mov r4,r0;mov r5,r1;mov r1,sp;
        {invoke(b.INDEX)}ldrb r6,[sp];movs r2,#28;mul r0,r6,r2;
        {constant('r1', b.TABLE)}add r1,r0;mov r0,r5;{invoke(0x10172fb4, False)}
        ldrb r0,[r4];ldrb r1,[r4,#1];
        cmp r0,#0;bne fhd;
        subs r1,#2;cmp r1,#2;bhi done;movs r7,#0;b profile;
        fhd:cmp r0,#1;bne done;
        cmp r1,#1;bls fhd60;
        subs r1,#2;cmp r1,#2;bhi done;movs r7,#2;b profile;
        fhd60:movs r7,#1;
        profile:{constant('r0', v4.PROPERTY)}mov r1,sp;{invoke(v4.GET_PROPERTY)}
        cmp r0,#0;beq fallback;ldr r6,[sp];cmp r6,#2;bls selected;
        fallback:movs r6,#1;
        selected:movs r2,#3;mul r7,r7,r2;add r7,r6;
        {constant('r3', RATES)}add r3,r3,r7,lsl #3;
        ldr r0,[r3];ldr r1,[r3,#4];str r0,[r5,#20];str r1,[r5,#24];
        done:mov r0,r5;pop {{r3-r7,pc}};''', v4.APPEND)


def build(source, extra_edits=(), labels=LABELS, ascii_text=False):
    edits, payload, caps, descriptor, default = v4.parts(source)
    edits += list(extra_edits)
    code = reader()
    assert len(code) <= 0x100
    payload[:0x100] = code.ljust(0x100, b'\0')
    menu_edits, menu, layout = v5.menu_payload(source, labels, ascii_text)
    menu = bytearray(menu)
    assert not any(menu[RATES - v5.MENU:RATES - v5.MENU + 72]), 'Rate table overlaps menu data'
    for group in range(3):
        for value in range(3):
            maximum, average = PROFILES[value][group]
            struct.pack_into('<2I', menu, RATES - v5.MENU + (group * 3 + value) * 8,
                             maximum * 1000000, average * 1000000)
    edits += menu_edits
    image, report = b.apply_patch(source, edits, bytes(payload) + bytes(menu),
                                  expected_sha256=b.EG_SHA, base=b.BASE,
                                  capacity=len(source) - 2 + v5.SIZE)
    v4.check_reverse(source, image, edits)
    report.update(
        artifact_type='integrated decoded EG research image (v6)',
        firmware='Z50 first generation C2.60', menu=layout, menu_rows=3,
        rate_table=hex(RATES),
        profiles={labels[v]: {g: dict(maximum_mbps=m, average_mbps=a)
                              for g, (m, a) in zip(GROUPS, PROFILES[v])} for v in PROFILES},
        unchanged_modes=['1080 120/100p', 'slow motion', '720p'],
        recording_caps=[dict(resolution=r, fps_id=f, seconds=caps[(r, f)][3],
                             minutes=round(caps[(r, f)][3] / 60, 1)) for (r, f) in caps],
        new_resolutions_or_frame_rates=False, unlimited_recording=False,
        ui_property_accepts_value_2_verified=False, menu_rendered=False,
        installability_verified=False, signing_key_recovered=False,
        video_recorded=False, four_k_60_exists_in_hardware=False, reverse_patch_verified=True)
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
