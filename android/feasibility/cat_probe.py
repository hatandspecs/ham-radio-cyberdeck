"""Q2: CAT over the CP2105 from an unprivileged app. Read commands only.

    termux-usb -r -E -e "python cat_probe.py" /dev/bus/usb/001/002   # the CP2105's path

Sends only read commands (ID, VE, FA, MD, TX, PC, RM, EX): nothing on the radio
changes. Passes when ID answers ID0840, the FTX-1's fixed identity.
"""
from ftx1_usb import Cat, UsbDevice

READS = [
    ("ID;", "identity, expect ID0840;"),
    ("VE0;", "main CPU firmware"),
    ("FA;", "VFO-A frequency, Hz"),
    ("MD0;", "mode (2 USB, C DATA-U)"),
    ("TX;", "transmit state, expect TX0;"),
    ("PC;", "power: P1 1 field head, 2 SPA-1; then watts"),
    ("RM1;", "S meter, 0-255"),
    ("EX030112;", "TX TIME OUT TIMER, minutes, 00 off (design.md section 5)"),
]

cat = Cat(UsbDevice())
try:
    answers = {}
    for cmd, what in READS:
        a = cat.query(cmd)
        answers[cmd] = a
        print(f"{cmd:6} -> {a or '(no answer)':16} {what}")
    ok = answers["ID;"] == "ID0840;"
    print("Q2 PASS: CAT answers from userspace" if ok else
          "Q2 FAIL: no FTX-1 identity; check CAT-1 RATE 38400 on the radio, and the cable")
    if answers["TX;"] not in ("TX0;", ""):
        print("note: the radio reports it is transmitting; check it by hand")
finally:
    cat.close()
