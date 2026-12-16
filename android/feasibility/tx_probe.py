"""Q7 (optional, TRANSMITS): PTT over CAT and transmit audio to the codec.

    termux-usb -r -E -e "python tx_probe.py --dummy-load" /dev/bus/usb/001/002

**This keys the transmitter.** Run it with a dummy load on the antenna jack,
nothing else. It refuses to start without --dummy-load and a typed
confirmation, refuses an SPA-1 amplifier, sets the field head to its 5 W
minimum, and keys for about five seconds in DATA-U.

What it proves: Android plays audio into the FTX-1's codec (not the phone
speaker) and CAT keys and unkeys the radio. In DATA-U with no audio the
radio puts out nearly nothing, so the PO meter (RM5) rising while the tone
plays is the evidence that the audio arrived.

Same rules as `src/wsprtx.py`: PTT is read back rather than assumed, every
path out unkeys, and the keyed time is bounded. What this script cannot
cover is Android killing the process while keyed; that is design.md's
first open risk.
"""
from __future__ import annotations

import argparse
import array
import math
import os
import subprocess
import time
import wave

from ftx1_usb import Cat, UsbDevice, cmd_set_freq, cmd_set_mode

ap = argparse.ArgumentParser()
ap.add_argument("--dummy-load", action="store_true", help="required: a dummy load is connected")
ap.add_argument("--freq", type=int, default=14_095_600,
                help="dial, Hz (default 20 m WSPR dial; the 1500 Hz tone lands at 14.0971)")
a = ap.parse_args()
if not a.dummy_load:
    raise SystemExit("refusing: this transmits. Connect a dummy load and pass --dummy-load.")
if input("Type DUMMY LOAD to confirm the antenna jack has a dummy load on it: ") != "DUMMY LOAD":
    raise SystemExit("not confirmed; nothing sent")

# A 1500 Hz tone, 4 s, 48 kHz, as wsprtx.tone_samples does.
tone = os.path.expanduser("~/ftx1-feasibility/tone1500.wav")
os.makedirs(os.path.dirname(tone), exist_ok=True)
rate = 48000
frames = array.array("h", (int(0.4 * 32000 * math.sin(2 * math.pi * 1500 * i / rate))
                           for i in range(4 * rate)))
with wave.open(tone, "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(frames.tobytes())


def meter(cat, n=4, gap=0.25):
    vals = []
    for _ in range(n):
        r = cat.query("RM5;")
        if r.startswith("RM5") and len(r) >= 7:
            vals.append(int(r[3:6]))
        time.sleep(gap)
    return vals


cat = Cat(UsbDevice())
orig = {c: cat.query(c) for c in ("FA;", "MD0;", "PC;")}
print(f"radio was {orig}; will restore")
if not orig["PC;"].startswith("PC1"):
    cat.close()
    raise SystemExit(f"refusing: {orig['PC;']!r} is not the field head alone (PC1...)")
if cat.query("TX;") != "TX0;":
    cat.close()
    raise SystemExit("refusing: the radio does not report receive (TX0;) before keying")

keyed_ok = False
try:
    cat.send("PC1005;")
    cat.send(cmd_set_mode("DATA-U"))
    cat.send(cmd_set_freq(a.freq))
    print(f"set {cat.query('FA;')} {cat.query('MD0;')} {cat.query('PC;')}")

    cat.send("TX1;")
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and cat.query("TX;") != "TX1;":
        time.sleep(0.05)
    state = cat.query("TX;")
    if state != "TX1;":
        raise RuntimeError(f"radio did not key (TX; -> {state!r})")
    keyed_ok = True
    silent = meter(cat)
    subprocess.run(["termux-media-player", "play", tone], check=False)
    time.sleep(0.8)
    with_tone = meter(cat, n=6)
    subprocess.run(["termux-media-player", "stop"], check=False)
finally:
    unkeyed = False
    for _ in range(5):
        cat.send("TX0;")
        time.sleep(0.2)
        if cat.query("TX;") == "TX0;":
            unkeyed = True
            break
    subprocess.run(["termux-media-player", "stop"], check=False)
    if not unkeyed:
        print("!" * 60 + "\nTHE RADIO MAY STILL BE TRANSMITTING. UNKEY IT BY HAND NOW.\n" + "!" * 60)
    for c in ("PC;", "MD0;", "FA;"):
        if orig[c]:
            cat.send(orig[c])
    print(f"unkeyed: {unkeyed}; restored {cat.query('FA;')} {cat.query('MD0;')} {cat.query('PC;')}")
    cat.close()

if keyed_ok:
    print(f"PO meter keyed, silent: {silent}")
    print(f"PO meter keyed, tone:   {with_tone}")
    rise = (max(with_tone) if with_tone else 0) - (max(silent) if silent else 0)
    print("Q7 PASS: CAT keyed and unkeyed, and the tone reached the radio" if rise >= 20 and unkeyed
          else "Q7 FAIL: no clear PO rise with the tone (audio went elsewhere?) or unkey not confirmed")
