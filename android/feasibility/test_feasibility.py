"""Off-hardware checks for the feasibility scripts. Laptop or Termux:

    python test_feasibility.py

Standalone like the deck's own tests (prints checks, ends ALL PASS), and
deliberately outside tests/ so tools/run_tests.sh never runs it. Needs numpy
for the audio analysis checks.
"""
import os
import sys
import tempfile
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_audio  # noqa: E402
import ftx1_usb as f  # noqa: E402

fails = 0


def check(name, cond):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name)
    fails += not cond


# CP210x encodings, against AN571 and the Linux cp210x driver.
check("8N2 line control is 0x0802", f.line_ctl(8, 0, 2) == 0x0802)
check("8N1 line control is 0x0800", f.line_ctl(8, 0, 1) == 0x0800)
check("38400 baud is little-endian 4 bytes", f.baud_bytes(38400) == b"\x00\x96\x00\x00")
check("modem-line write drops DTR and RTS only", f.MHS_DROP_DTR_RTS == 0x0300)
check("CAT uses interface 0, never the PTT-capable interface 1", f.CAT_INTERFACE == 0)

# CAT strings, against the FTX-1 CAT manual.
check("FA pads to nine digits", f.cmd_set_freq(9_999_000) == "FA009999000;")
check("USB is MD02", f.cmd_set_mode("USB") == "MD02;")
check("DATA-U is MD0C", f.cmd_set_mode("DATA-U") == "MD0C;")
try:
    f.cmd_set_freq(10)
    check("out-of-range frequency refused", False)
except ValueError:
    check("out-of-range frequency refused", True)
check("reply split drops NULs (hamlib passes them through)",
      f.parse_reply(b"FA014074000;\x00") == ["FA014074000;"])
check("two replies in one read", f.parse_reply(b"ID0840;TX0;") == ["ID0840;", "TX0;"])
check("partial reply is not a reply", f.parse_reply(b"FA0140") == [])

# Audio analysis on a synthetic recording: 1000 Hz for 15 s, then 1500 Hz.
rate = 8000
t = np.arange(30 * rate) / rate
x = np.where(t < 15, np.sin(2 * np.pi * 1000 * t), np.sin(2 * np.pi * 1500 * t)) * 0.3
x += 0.05 * np.random.default_rng(0).standard_normal(len(t))
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "s.wav")
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    xs, r = analyze_audio.read_wav(path)
    rows = analyze_audio.per_second(xs, r)
    check("30 seconds analyzed", len(rows) == 30)
    exp = analyze_audio.parse_expect("1000:2-13,1500:17-28")
    check("retune recording passes", analyze_audio.check(rows, exp) == [])
    wrong = analyze_audio.parse_expect("1500:2-13")
    check("wrong tone fails", len(analyze_audio.check(rows, wrong)) == 12)
    noise = np.random.default_rng(1).standard_normal(10 * rate) * 0.1
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((noise * 32767).astype("<i2").tobytes())
    rows = analyze_audio.per_second(*analyze_audio.read_wav(path))
    check("room noise (no tone) fails", len(analyze_audio.check(rows, [(1000.0, 0, 9)])) == 10)

print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
