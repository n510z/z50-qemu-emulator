"""S157b: add the channel-4 type-0x13 bodies (camera) to z50_input BOOT_FRAMES. Idempotent."""
from pathlib import Path

P = Path(r'Z:/proshivka/emulator/emulator/z50_input.py')
text = P.read_text(encoding='utf-8')
if 'CH4_TYPE13_FIRST' in text:
    print('already patched'); raise SystemExit
OLD = '''BOOT_FRAMES = ((500, 0x10, 2, backup_body), (3000, 2, 2, idle_key_body))
'''
NEW = '''# Channel 4, body type 0x13 (0x60 bytes = 24 words): decoder 0x10242bae copies the body as is (the first after
# boot -> buffer 0xc25545c4 as type 0x13, later ones -> 0xc25546b4 as type 0x15). The 0x101f9xxx service
# (events 0x042c00xx) copies 0x4c bytes to 0xc2358390 (0x101f924a) and only then sets the startup result byte
# 0xc18bd0e0 (0x101f8b70) that closes the startup window. Words = the two camera buffers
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


BOOT_FRAMES = ((500, 0x10, 2, backup_body), (200, 4, 2, ch4_first_body), (1000, 4, 2, ch4_later_body),
               (1300, 2, 2, idle_key_body))
'''
assert text.count(OLD) == 1
text = text.replace(OLD, NEW)
P.write_text(text, encoding='utf-8', newline='\n')
print('patched')
