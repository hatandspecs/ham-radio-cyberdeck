"""Q3 and Q4: receive audio comes from the FTX-1's codec, with CAT running at once.

    termux-usb -r -E -e "python audio_probe.py" /dev/bus/usb/001/002          # Q3, ~30 s
    termux-usb -r -E -e "python audio_probe.py --minutes 10" /dev/bus/usb/001/002   # Q4

Receive only; the radio never transmits. It tunes USB 1000 Hz below a WWV
carrier so the carrier is heard as a 1000 Hz tone, records with
`termux-microphone-record`, and halfway through retunes over CAT so the tone
moves to 1500 Hz. A recording that follows the retune can only have come
from the radio, not the phone's microphone, and proves CAT and audio work
at the same time. With --minutes it holds one tone for that long instead,
for running with the screen off.

The radio's frequency and mode are read first and put back at the end.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

import analyze_audio
from ftx1_usb import Cat, UsbDevice, cmd_set_freq, cmd_set_mode

ap = argparse.ArgumentParser()
ap.add_argument("--wwv", type=float, default=10e6, help="WWV carrier, Hz (5, 10, 15 MHz)")
ap.add_argument("--seconds", type=int, default=30, help="Q3 recording length")
ap.add_argument("--minutes", type=float, default=0, help="Q4: hold one tone this long")
ap.add_argument("--out", default=os.path.expanduser("~/ftx1-feasibility"))
a = ap.parse_args()

os.makedirs(a.out, exist_ok=True)
stamp = time.strftime("%Y%m%d-%H%M%S")
m4a = os.path.join(a.out, f"rx-{stamp}.m4a")
wav = m4a[:-4] + ".wav"
total = int(a.minutes * 60) if a.minutes else a.seconds
half = total // 2

cat = Cat(UsbDevice())
orig_fa, orig_md = cat.query("FA;"), cat.query("MD0;")
print(f"radio was {orig_fa} {orig_md}; will restore")
try:
    cat.send(cmd_set_mode("USB"))
    cat.send(cmd_set_freq(int(a.wwv - 1000)))
    print(f"tuned {cat.query('FA;')} USB; carrier should be a 1000 Hz tone")
    subprocess.run(["termux-microphone-record", "-f", m4a, "-l", str(total + 2)], check=True)
    t0 = time.monotonic()
    if a.minutes:
        print(f"recording {a.minutes:g} min; lock the screen now and leave the phone alone")
        time.sleep(total + 1)
    else:
        time.sleep(half)
        cat.send(cmd_set_freq(int(a.wwv - 1500)))
        print(f"{time.monotonic() - t0:4.1f} s: retuned {cat.query('FA;')}; tone should move to 1500 Hz")
        time.sleep(total - half + 1)
    subprocess.run(["termux-microphone-record", "-q"], check=False)
    time.sleep(1)
finally:
    if orig_fa:
        cat.send(orig_fa)
    if orig_md:
        cat.send(orig_md)
    print(f"restored {cat.query('FA;')} {cat.query('MD0;')}")
    cat.close()

subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", m4a, "-ac", "1", "-ar", "8000",
                "-c:a", "pcm_s16le", wav], check=True)
if a.minutes:
    expect = f"1000:2-{total - 2}"
else:
    expect = f"1000:2-{half - 2},1500:{half + 2}-{total - 2}"
print(f"recording: {wav}")
sys.exit(analyze_audio.main([wav, "--expect", expect, "--quiet"]))
