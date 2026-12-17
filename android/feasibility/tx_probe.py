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
first open risk, and the radio's own TX TIME OUT TIMER is the backstop.

The logic is in `run()`, which takes the CAT link, the player and the
sleep as arguments, so `test_feasibility.py` drives it against a fake
radio. Everything that touches the phone is under `__main__`.
"""
from __future__ import annotations

import argparse
import array
import math
import os
import subprocess
import time
import wave

from ftx1_usb import cmd_set_freq, cmd_set_mode

DEFAULT_FREQ = 14_095_600   # 20 m WSPR dial; the 1500 Hz tone lands at 14.0971 MHz
MIN_PO_RISE = 20            # RM5 counts the tone must add over keyed silence
UNKEY_TRIES = 5


class Refused(Exception):
    """A precondition failed before anything was sent to the radio."""


def write_tone(path: str, seconds: int = 4, rate: int = 48000, hz: int = 1500):
    """A 1500 Hz tone at 48 kHz, as wsprtx.tone_samples renders."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    frames = array.array("h", (int(0.4 * 32000 * math.sin(2 * math.pi * hz * i / rate))
                               for i in range(seconds * rate)))
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(frames.tobytes())


def meter(cat, sleep, n=4, gap=0.25) -> list[int]:
    vals = []
    for _ in range(n):
        r = cat.query("RM5;")
        if r.startswith("RM5") and len(r) >= 7:
            vals.append(int(r[3:6]))
        sleep(gap)
    return vals


def preflight(cat) -> dict:
    """Read what will be restored and refuse anything but a field head in receive."""
    orig = {c: cat.query(c) for c in ("FA;", "MD0;", "PC;")}
    if not orig["PC;"].startswith("PC1"):
        raise Refused(f"{orig['PC;']!r} is not the field head alone (PC1...)")
    if cat.query("TX;") != "TX0;":
        raise Refused("the radio does not report receive (TX0;) before keying")
    return orig


def unkey(cat, sleep, tries=UNKEY_TRIES) -> bool:
    """Send TX0 until the radio reports TX0, or give up. Never assumed."""
    for _ in range(tries):
        cat.send("TX0;")
        sleep(0.2)
        if cat.query("TX;") == "TX0;":
            return True
    return False


def run(cat, freq, play, stop, sleep=time.sleep, clock=time.monotonic, log=print) -> dict:
    """Key, measure, unkey, restore. Returns what happened; raises Refused or the error.

    `play` and `stop` start and stop the tone. `unkeyed` is False only when
    the radio would not confirm receive, and then nothing more is sent but
    TX0: changing power, mode and frequency on a radio that may still be
    keyed is not a restore.
    """
    orig = preflight(cat)
    log(f"radio was {orig}; will restore")
    result = {"keyed": False, "unkeyed": None, "silent": [], "tone": [], "restored": False}
    try:
        cat.send("PC1005;")
        cat.send(cmd_set_mode("DATA-U"))
        cat.send(cmd_set_freq(freq))
        log(f"set {cat.query('FA;')} {cat.query('MD0;')} {cat.query('PC;')}")

        cat.send("TX1;")
        deadline = clock() + 1.0
        while clock() < deadline and cat.query("TX;") != "TX1;":
            sleep(0.05)
        state = cat.query("TX;")
        if state != "TX1;":
            raise RuntimeError(f"radio did not key (TX; -> {state!r})")
        result["keyed"] = True
        result["silent"] = meter(cat, sleep)
        play()
        sleep(0.8)
        result["tone"] = meter(cat, sleep, n=6)
    finally:
        stop()
        result["unkeyed"] = unkey(cat, sleep)
        if result["unkeyed"]:
            for c in ("PC;", "MD0;", "FA;"):
                if orig[c]:
                    cat.send(orig[c])
            result["restored"] = all(cat.query(c) == orig[c] for c in orig if orig[c])
            log(f"unkeyed: True; restored {cat.query('FA;')} {cat.query('MD0;')} {cat.query('PC;')}")
        else:
            log("!" * 60 + "\nTHE RADIO MAY STILL BE TRANSMITTING. UNKEY IT BY HAND NOW.\n"
                + "!" * 60 + "\nnothing restored: power, mode and frequency left as set")
    return result


def verdict(result: dict) -> bool:
    if not result["keyed"]:
        return False
    rise = max(result["tone"] or [0]) - max(result["silent"] or [0])
    return rise >= MIN_PO_RISE and bool(result["unkeyed"])


if __name__ == "__main__":
    from ftx1_usb import Cat, UsbDevice

    ap = argparse.ArgumentParser()
    ap.add_argument("--dummy-load", action="store_true", help="required: a dummy load is connected")
    ap.add_argument("--freq", type=int, default=DEFAULT_FREQ,
                    help="dial, Hz (default 20 m WSPR dial; the 1500 Hz tone lands at 14.0971)")
    a = ap.parse_args()
    if not a.dummy_load:
        raise SystemExit("refusing: this transmits. Connect a dummy load and pass --dummy-load.")
    if input("Type DUMMY LOAD to confirm the antenna jack has a dummy load on it: ") != "DUMMY LOAD":
        raise SystemExit("not confirmed; nothing sent")

    tone = os.path.expanduser("~/ftx1-feasibility/tone1500.wav")
    write_tone(tone)
    cat = Cat(UsbDevice())
    try:
        res = run(cat, a.freq,
                  play=lambda: subprocess.run(["termux-media-player", "play", tone], check=False),
                  stop=lambda: subprocess.run(["termux-media-player", "stop"], check=False))
    except Refused as e:
        raise SystemExit(f"refusing: {e}")
    finally:
        cat.close()
    print(f"PO meter keyed, silent: {res['silent']}")
    print(f"PO meter keyed, tone:   {res['tone']}")
    print("Q7 PASS: CAT keyed and unkeyed, and the tone reached the radio" if verdict(res)
          else "Q7 FAIL: no clear PO rise with the tone (audio went elsewhere?) or unkey not confirmed")
