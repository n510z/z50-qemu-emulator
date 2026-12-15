"""S164: EX MCU side of the QEMU co-simulation bridge (Z50_EXMCU_BRIDGE=port in the QEMU env).

Runs the real MCU firmware ex1630 in Unicorn (ex_mcu.CoMcu) in lockstep with QEMU virtual time.
Protocol over one TCP connection (QEMU is the client):
  QEMU -> MCU  'T' + u64 LE virtual ms   run the MCU up to that time, then answer
  QEMU -> MCU  'F' + 256 B               SoC frame, clocked into SPI1 (DMA2 S0) when the MCU has RX armed
  MCU -> QEMU  'F' + 256 B               MCU frame, taken from the mem->SPI4_DR DMA stream (DMA2 S1)
S165: the main firmware's SoC link is SPI1 (SoC->MCU) + SPI4 (MCU->SoC), slave, 256-byte DMA frames;
USART2 only serves the 9600-baud service path.
  MCU -> QEMU  'A'                       done for this tick
Emulator-only shortcuts (logged, opt-in): --wake-at posts PowMg 0x10 (POWER-ON) like the ON lever
would; --skip-pmic makes the PMIC precondition 0x0802E3E8 report success.
"""
import argparse, os, socket, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ex_mcu import CoMcu, USART2, synthetic_call


def recv_all(c, n):
    b = bytearray()
    while len(b) < n:
        part = c.recv(n - len(b))
        if not part:
            raise EOFError
        b += part
    return bytes(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=47150)
    ap.add_argument('--wake-at', type=int, default=0, help='MCU ms at which to post PowMg 0x10 (0 = never)')
    ap.add_argument('--skip-pmic', action='store_true')
    ap.add_argument('--log', default='')
    a = ap.parse_args()
    log = open(a.log, 'a') if a.log else sys.stderr
    def say(*x):
        print(time.strftime('%H:%M:%S'), *x, file=log, flush=True)
    m = CoMcu(trace_gpio=False)
    if a.skip_pmic:
        say('S165 NOTE --skip-pmic ignored: 0x0802E3E8 is the TIM10 init for the power-on delays, not a PMIC check')
    m.boot()
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('127.0.0.1', a.port)); srv.listen(1)
    say('S164_BRIDGE listening', a.port)
    c, _ = srv.accept(); c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    say('S164_BRIDGE connected')
    base_vms = None
    pend_in = []
    fin = fout = 0
    woke = False
    last_report = 0
    try:
        while True:
            kind = recv_all(c, 1)
            if kind == b'F':
                frame = recv_all(c, 256)
                pend_in.append(frame)
                fin += 1
                say('SOC_FRAME ch=%d route=%d len=%d cmd=0x%02x mcu_ms=%d' % (frame[0], frame[1], frame[2] | frame[3] << 8, frame[8], m.ms))
                continue
            if kind != b'T':
                raise RuntimeError('bad record %r' % kind)
            vms = struct.unpack('<Q', recv_all(c, 8))[0]
            if base_vms is None:
                base_vms = vms
            target = vms - base_vms
            while m.ms < target:
                if a.wake_at and not woke and m.ms >= a.wake_at and m.idle():
                    r0, _ = synthetic_call(m, 0x080213AE, 0x2000F8D0, 0x10)
                    woke = True
                    say('S164_SHORTCUT wake PowMg post 0x10 r0=%x mcu_ms=%d' % (r0, m.ms))
                if pend_in and m.link_rx_ready():
                    m.link_exchange(pend_in.pop(0))
                m.run_ms(1)
                chunk = m.link_tx_poll()
                if chunk:
                    c.sendall(b'F' + chunk)
                    fout += 1
                    say('MCU_FRAME ch=%d route=%d len=%d body=%s mcu_ms=%d' % (chunk[0], chunk[1], chunk[2] | chunk[3] << 8, chunk[8:8 + 16].hex(), m.ms))
            c.sendall(b'A')
            if m.ms - last_report >= 1000:
                last_report = m.ms
                say('S164_BRIDGE mcu_ms=%d qemu_vms=%d frames_in=%d frames_out=%d queued_in=%d rx_armed=%d powmg=%s pc=%08x' % (
                    m.ms, vms, fin, fout, len(pend_in), m.link_rx_ready(), bytes(m.uc.mem_read(0x2000F878, 2)).hex(), m.pc()))
    except EOFError:
        say('S164_BRIDGE qemu closed at mcu_ms=%d frames_in=%d frames_out=%d' % (m.ms, fin, fout))


if __name__ == '__main__':
    main()
