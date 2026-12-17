"""Off-hardware checks for tx_probe.py's safety logic, against a fake FTX-1.

    python test_tx_probe.py

The script that transmits is the one whose failure paths matter, and none
of them can be rehearsed on a real radio without risking the fault being
rehearsed. The fake answers CAT as the CAT manual describes and can be told
to refuse to key, to stay keyed, to report an SPA-1, or to have its audio
go nowhere. Standalone like test_feasibility.py; ends ALL PASS.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tx_probe as t  # noqa: E402

fails = 0


def check(name, cond):
    global fails
    print(("  ok    " if cond else "  FAIL  ") + name)
    fails += not cond


class FakeRadio:
    """CAT-1 of an FTX-1: FA, MD0, PC, TX, RM5. Records every set command."""

    def __init__(self, pc="PC1010;", tx="TX0;", keys=True, unkeys_after=0,
                 audio_arrives=True, fail_on=None):
        self.fa, self.md, self.pc, self.tx = "FA014074000;", "MD02;", pc, tx
        self.keys, self.unkeys_after, self.audio_arrives = keys, unkeys_after, audio_arrives
        self.fail_on = fail_on            # a query that raises, as a USB error would
        self.tone = False
        self.sent = []
        self.tx0_count = 0

    def query(self, c):
        if c == self.fail_on and self.tx == "TX1;":
            raise OSError("bulk read: LIBUSB_ERROR_IO")
        if c == "RM5;":
            level = 120 if (self.tx == "TX1;" and self.tone and self.audio_arrives) else 3
            return f"RM5{level:03d}000;"
        return {"FA;": self.fa, "MD0;": self.md, "PC;": self.pc, "TX;": self.tx}.get(c, "")

    def send(self, c):
        self.sent.append(c)
        if c == "TX1;" and self.keys:
            self.tx = "TX1;"
        elif c == "TX0;":
            self.tx0_count += 1
            if self.unkeys_after is not None and self.tx0_count > self.unkeys_after:
                self.tx = "TX0;"
        elif c.startswith("FA"):
            self.fa = c
        elif c.startswith("MD0"):
            self.md = c
        elif c.startswith("PC"):
            self.pc = c



class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, s):
        self.now += s


def go(radio):
    clk = Clock()
    events = []
    res = t.run(radio, t.DEFAULT_FREQ, play=lambda: (setattr(radio, "tone", True), events.append("play")),
                stop=lambda: (setattr(radio, "tone", False), events.append("stop")),
                sleep=clk.sleep, clock=clk, log=lambda *_: None)
    return res, events, clk


# The normal run.
r = FakeRadio()
res, events, clk = go(r)
check("normal run passes", t.verdict(res))
check("normal run keys once, at 5 W, in DATA-U, on the dial",
      r.sent[:4] == ["PC1005;", "MD0C;", "FA014095600;", "TX1;"])
check("normal run ends unkeyed", r.tx == "TX0;" and res["unkeyed"])
check("normal run restores power, mode and frequency",
      res["restored"] and (r.pc, r.md, r.fa) == ("PC1010;", "MD02;", "FA014074000;"))
check("tone is stopped before the unkey", events == ["play", "stop"]
      and r.sent.index("TX0;") > r.sent.index("TX1;"))
check("keyed time stays under 10 s", clk.now < 10)

# Refusals send nothing at all.
for name, radio in [("an SPA-1 (PC2...) is refused", FakeRadio(pc="PC2050;")),
                    ("no power answer is refused", FakeRadio(pc="")),
                    ("a radio already transmitting is refused", FakeRadio(tx="TX1;")),
                    ("a radio that does not answer TX is refused", FakeRadio(tx=""))]:
    try:
        go(radio)
        check(name, False)
    except t.Refused:
        check(name + ", and nothing is sent", radio.sent == [])

# The radio will not key: an error, but still unkeyed and restored.
r = FakeRadio(keys=False)
try:
    go(r)
    check("a radio that will not key raises", False)
except RuntimeError:
    check("a radio that will not key raises", True)
check("...and TX0 is still sent", "TX0;" in r.sent)
check("...and the settings are restored", (r.pc, r.md, r.fa) == ("PC1010;", "MD02;", "FA014074000;"))

# A USB error while keyed: the unkey still runs.
r = FakeRadio(fail_on="RM5;")
try:
    go(r)
    check("a USB error while keyed propagates", False)
except OSError:
    check("a USB error while keyed propagates", True)
check("...and the radio is unkeyed on the way out", r.tx == "TX0;")

# Unkey needs retries: the read-back keeps trying.
r = FakeRadio(unkeys_after=3)
res, _, _ = go(r)
check("an unkey that takes four tries succeeds", res["unkeyed"] and r.tx0_count == 4)

# The radio never confirms the unkey.
r = FakeRadio(unkeys_after=None)
res, _, _ = go(r)
check("a stuck radio is reported, not assumed unkeyed", res["unkeyed"] is False)
check("...it gets exactly the retry budget of TX0", r.tx0_count == t.UNKEY_TRIES)
check("...nothing but TX0 is sent once the tone stops",
      all(c == "TX0;" for c in r.sent[r.sent.index("TX0;"):]))
check("...and Q7 fails", not t.verdict(res))

# Audio went to the phone speaker: keyed and unkeyed fine, no PO rise.
r = FakeRadio(audio_arrives=False)
res, _, _ = go(r)
check("audio that never reaches the radio fails Q7", not t.verdict(res) and res["unkeyed"])

# The tone file.
import tempfile, wave  # noqa: E401,E402
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "x", "tone.wav")
    t.write_tone(p, seconds=1)
    with wave.open(p) as w:
        check("tone file is 1 s mono 16-bit 48 kHz",
              (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes())
              == (1, 2, 48000, 48000))

print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
