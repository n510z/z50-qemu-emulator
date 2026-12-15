"""S157: z50_input.camera_status_env() also supplies the EX MCU power-on frames. Idempotent."""
from pathlib import Path

P = Path(r'Z:/proshivka/emulator/emulator/z50_input.py')
text = P.read_text(encoding='utf-8')
if 'BOOT_FRAMES' in text:
    print('already patched'); raise SystemExit
OLD = '''def camera_status_env():
    """device_env for Session(): the MCU system peer sends the camera's status instead of zeros."""
    return {'Z50_EXMCU_TEST_DEVICE': '1', 'Z50_EXMCU_SYSTEM': '1', 'Z50_EXMCU_SYSTEM_STATUS': '0',
            'Z50_EXMCU_SYSTEM_PUSH': camera_status_body().hex()}
'''
NEW = '''# S157 power-on frames the MCU sends unrequested (camera 2026-11-18, WO, USB FEE0 reads, mv10 evidence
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


BOOT_FRAMES = ((500, 0x10, 2, backup_body), (3000, 2, 2, idle_key_body))


def boot_frames_env():
    return ';'.join(f'{delay}:{channel}:{route}:{body().hex()}' for delay, channel, route, body in BOOT_FRAMES)


def camera_status_env():
    """device_env for Session(): the MCU system peer sends the camera's status instead of zeros,
    then the camera's power-on frames (settings backup, idle keys)."""
    return {'Z50_EXMCU_TEST_DEVICE': '1', 'Z50_EXMCU_SYSTEM': '1', 'Z50_EXMCU_SYSTEM_STATUS': '0',
            'Z50_EXMCU_SYSTEM_PUSH': camera_status_body().hex(), 'Z50_EXMCU_BOOT_FRAMES': boot_frames_env()}
'''
assert text.count(OLD) == 1
text = text.replace(OLD, NEW)
P.write_text(text, encoding='utf-8', newline='\n')
print('patched')
