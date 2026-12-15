import struct
def frame(ch, route, body):
    f = bytearray(256); f[0] = ch; f[1] = route; f[2:4] = struct.pack('<H', len(body)); f[8:8 + len(body)] = body
    f[0xFC] = 1; f[0xFD] = 1; f[255] = (0xFF - sum(f[:255])) & 0xFF; return bytes(f)
VERSION_REQ = frame(1, 2, bytes([1]) + b'02.60.00 Z 50'.ljust(23, b'\0'))
