"""Q5: is the phone's clock good enough for WSPR? Standard library only.

    python clock_probe.py [server]

One SNTP query (default pool.ntp.org) and the phone's offset from it. WSPR
decoders tolerate a few seconds of error, but transmissions should start
within about one second of the even minute, so PASS is |offset| < 0.5 s.
"""
import socket
import struct
import sys
import time

NTP_EPOCH = 2208988800  # seconds from 1900 to 1970

server = sys.argv[1] if len(sys.argv) > 1 else "pool.ntp.org"
packet = b"\x1b" + 47 * b"\0"  # LI 0, version 3, mode 3 (client)
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    s.settimeout(3)
    t1 = time.time()
    s.sendto(packet, (server, 123))
    data, _ = s.recvfrom(48)
    t4 = time.time()
secs, frac = struct.unpack("!II", data[40:48])  # transmit timestamp
t3 = secs - NTP_EPOCH + frac / 2**32
offset = t3 - (t1 + t4) / 2  # server time minus phone time, midpoint estimate
print(f"server {server}: phone clock is {-offset:+.3f} s from it (round trip {t4 - t1:.3f} s)")
print("Q5 PASS" if abs(offset) < 0.5 else "Q5 FAIL: phone clock off by more than 0.5 s")
