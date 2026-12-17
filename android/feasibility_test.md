# Android feasibility test

Status, 2026-12-17: the no-radio steps are done on a Pixel 9 Pro XL; the
radio steps are not started.

## Where it stands

- **Done:** Step 0a (phone facts over adb, table below), Step 0 (Play
  Store Termux with the `termux-api` package; `termux-usb -h` lists `-E`;
  scripts copied to `~/feasibility`; both off-hardware test files pass on
  the phone), Q5 (FAIL, explained: design.md section 4.5).
- **Phone settings already made:** Disable child process restrictions on;
  wireless debugging paired with the laptop. The wireless debugging port
  changes when it restarts, so read it again before `adb connect`, and see
  Step 0a for the ping-the-laptop-first workaround.
- **Next:** Step 1 (Q1). Radio on, phone on the OTG cable, WWV audible.
  `termux-usb -l` in Termux, then over wireless adb
  `adb shell dumpsys usb | grep -iE "current_mode|power_role|data_role" -A1`,
  expecting `dfp`, `source`, `host`. Then `usb_probe.py` on each path.
- **The scripts on the phone** are the versions in this commit. Re-copy
  `feasibility/` if any change after it.

Run on an Android phone in Termux, with the FTX-1 on a USB-C OTG cable.
Questions Q1 to Q6 are receive-only. Q7 transmits, is optional, and needs a
dummy load.

## What it answers

| Q | Question | Script | Changes on the radio |
|---|---|---|---|
| Q1 | Do all three FTX-1 USB devices enumerate on the phone? | `usb_probe.py` | Nothing |
| Q2 | Can an unprivileged app speak CAT to the CP2105? | `cat_probe.py` | Nothing (read commands only) |
| Q3 | Does recorded audio come from the radio's codec, with CAT running at the same time? | `audio_probe.py` | Mode and frequency, restored at the end |
| Q4 | Does capture survive 10 minutes with the screen locked? | `audio_probe.py --minutes 10` | Mode and frequency, restored |
| Q5 | Is the phone's clock within 0.5 s, as WSPR needs? | `clock_probe.py` | Nothing |
| Q6 | Does the phone charge while hosting the radio? | (observation) | Nothing |
| Q7 | Does CAT key and unkey, and does played audio reach the radio? **Transmits.** | `tx_probe.py --dummy-load` | Keys 5 W into a dummy load for about 5 s; power, mode and frequency restored |

**Decision rule.** Q1, Q2 and Q3 must all pass for any Android route. A Q4
failure points at route 2's foreground service rather than ending the idea.
A Q7 audio failure (the tone went to the phone's speaker) means the native
app must select the USB device explicitly, which route 2 can and Termux
cannot. A Q1 or Q2 failure is worth one retry through a powered OTG hub
before concluding anything, because the Pi's first enumeration failures
were power.

How Q3 works: the radio tunes USB 1000 Hz below a WWV carrier, so the
carrier is heard as a steady 1000 Hz tone; halfway through, CAT retunes and
the tone moves to 1500 Hz. The phone's microphone cannot follow a retune, so
a recording that does proves the audio came from the radio, and that CAT and
audio worked at the same time. `analyze_audio.py` checks each second for the
expected tone within 25 Hz and at least 10 dB above the rest of the
300 to 3000 Hz band.

## Equipment

- Android phone with USB host (OTG) support, Android 9 or later
- USB-C to USB-C OTG cable, and for Q6 an OTG adapter or hub with
  charge pass-through
- The FTX-1 field head, on and connected, with WWV audible on 5, 10 or
  15 MHz (check by ear on the radio first)
- For Q7 only: a dummy load rated for at least 10 W

## Step 0a: the phone over adb, before the radio (optional)

Phone plugged into the laptop with an ordinary USB-C cable. The phone is
the USB device here, not the host, so this cannot answer Q1 to Q3; it
settles what the phone supports before the OTG cable is involved. Every
command is a read-only query.

On the phone: Settings, About phone, tap Build number seven times; then
Developer options, USB debugging on. On the laptop (`sudo dnf install
android-tools` once):

```bash
adb devices
```

Expect one serial and `device`. On `unauthorized`, accept the "Allow USB
debugging?" prompt on the phone and run it again.

```bash
adb shell getprop ro.product.model
adb shell getprop ro.build.version.release
adb shell pm list features | grep -i usb
```

Expect the model, the Android version, and
`feature:android.hardware.usb.host`. Without that feature line Q1 cannot
pass on this phone.

```bash
adb shell dumpsys usb | grep -i -A6 port
```

The USB-C port's supported roles. Host mode (`host` or `dfp`) and power
source (`source`) are what the radio needs from the phone.

```bash
adb shell wm size
adb shell wm density
```

Screen size, for design.md open question 6.

```bash
adb shell settings get global settings_enable_monitor_phantom_procs
adb shell device_config get activity_manager max_phantom_processes
adb shell pm list packages | grep -i termux
```

The child-process limit that Q4 can run into (`null`, `true` or `32` mean
it is in force), and whether Termux and Termux:API are installed.

For the radio steps, adb over WiFi keeps `dumpsys usb` readable while the
phone's port is on the OTG cable: Developer options, Wireless debugging,
pair with `adb pair <ip>:<pairing-port> <code>`, then `adb connect
<ip>:<port>` using the address on the Wireless debugging screen (not the
pairing port; the port changes whenever wireless debugging restarts). Turn
off any VPN on the phone first, or the screen shows the VPN's address. If
the laptop's `ping` to the phone says "Destination Host Unreachable" while
`ping <laptop-ip>` from Termux succeeds, the laptop's ARP broadcast is not
reaching the phone (seen on a 6 GHz WiFi link, 2026-12-17): ping the laptop
from Termux first, then connect from the laptop at once. Wireless adb is a
convenience; no step below depends on it.

Later, the same cable replaces WiFi for the copy below:
`adb forward tcp:8022 tcp:8022`, then `scp -P 8022 -r ... localhost:`.

## Step 0: set up Termux (once)

Install Termux from either source:

- **Google Play** (the build used on the Pixel 9 Pro XL, 2026-12-17): Termux
  alone. The Play build has `termux-usb`, `termux-microphone-record` and
  `termux-media-player` built in, and there is no Termux:API app on Play.
  The `termux-api` package still has to be installed for the commands to
  exist; `termux-usb -h` then lists `-E`, which every probe here needs.
- **F-Droid**: Termux and Termux:API, both from F-Droid. The two must come
  from one source, or Termux:API cannot talk to Termux. Never pair a Play
  Termux with an F-Droid Termux:API.

Then in Termux:

```bash
pkg update && pkg install python python-numpy libusb termux-api ffmpeg openssh
termux-usb -h                                        # must list -E
termux-microphone-record -f ~/mic-check.m4a -l 3   # first use: Android asks for the microphone permission
```

Copy the scripts onto the phone. With `sshd` running in Termux (`passwd`
first, then `sshd`; Termux listens on port 8022) and the phone's address
from its WiFi settings, on the laptop:

```bash
scp -P 8022 -r ~/git_repos/ham-radio-cyberdeck/android/feasibility <phone-ip>:
```

In Termux, confirm the copy with the off-hardware checks; expect `ALL PASS`
from each:

```bash
cd ~/feasibility && python test_feasibility.py && python test_tx_probe.py
```

## Step 1 (Q1): list the radio's USB devices

Radio on, cable connected. In Termux:

```bash
termux-usb -l
```

Expect a JSON list of paths such as `"/dev/bus/usb/001/002"`: three for
the FTX-1, possibly four if it presents an internal hub. Then, for **each**
path (Android shows a permission dialog for each device; allow it):

```bash
termux-usb -r -E -e "python usb_probe.py" /dev/bus/usb/001/002
```

Expect, across the paths, one line each of:

```
10c4:ea70 ... FTX-1 device: CP2105 dual UART: CAT (interface 0, Enhanced port)
0d8c:0016 ... FTX-1 device: C-Media USB audio codec: receive and transmit audio
26aa:0030 ... FTX-1 device: Yaesu HRI USB I/F (ttyACM0 on Linux)
```

The CP2105 should list interfaces 0 and 1, each with two bulk endpoints.
**Note the CP2105's path**; every later step uses it in place of
`<cp2105-path>`. Pass: all three appear.

## Step 2 (Q2): CAT, read only

```bash
termux-usb -r -E -e "python cat_probe.py" <cp2105-path>
```

Expect `ID;  -> ID0840;`, the radio's frequency after `FA;`, `TX0;`, and
`Q2 PASS`. The last line reads the radio's TX TIME OUT TIMER
(`EX030112;`): an answer such as `EX03011202;` (2 minutes) or
`EX03011200;` (off) confirms the CAT form design.md section 5 relies on;
record it. An error at "claim interface 0" means the phone's kernel has a
serial driver bound to the CP2105; record the error text, since route 2's
library handles that case differently from libusb.

## Step 3 (Q5): clock

Needs a network connection (WiFi or cellular):

```bash
python clock_probe.py
```

Expect `Q5 PASS` and an offset of a few tens of milliseconds.

## Step 4 (Q3): receive audio from the codec, with CAT at the same time

Leave the phone still and quiet. About 35 s:

```bash
termux-usb -r -E -e "python audio_probe.py" <cp2105-path>
```

Add `--wwv 5e6` or `--wwv 15e6` if 10 MHz is not audible. Expect the radio
to change to USB below WWV, change again halfway, and return to its
original frequency and mode, then `PASS`. The recording is kept in
`~/ftx1-feasibility/` as `.m4a` and `.wav` for listening.

A FAIL whose seconds read as varied frequencies at low dB is the phone's
microphone: Android routed capture to the built-in mic, not the codec.
Record it; route 2 can select the device explicitly.

## Step 5 (Q4): ten minutes, screen locked

```bash
termux-usb -r -E -e "python audio_probe.py --minutes 10" <cp2105-path>
```

Lock the screen when the script says to, and leave the phone for 11
minutes. Expect `PASS`, meaning every second from 2 s to the end held the
1000 Hz tone. Gaps report as missing or wrong seconds. If Termux itself is
killed (Android 12 and later limit its child processes), note the Android
version; the limit can be lifted with Developer options, "Disable child
process restrictions", on Android 14 and later.

## Step 6 (Q6): power

With the radio connected through a charge-through OTG adapter or hub and a
charger attached, check the phone's battery indicator for charging, then
rerun Step 1 to confirm all three devices still enumerate. Record charging
yes or no, and the adapter used.

## Step 7 (Q7, optional, TRANSMITS): PTT and transmit audio

**Dummy load on the antenna jack. Field head alone, no SPA-1 (the script
refuses an SPA-1).** It sets the power to 5 W, the field head's minimum, and
keys DATA-U on 14.095600 MHz for about five seconds; the 1500 Hz tone lands
at 14.0971 MHz, inside the 20 m WSPR window.

```bash
termux-usb -r -E -e "python tx_probe.py --dummy-load" <cp2105-path>
```

Type `DUMMY LOAD` at the prompt. Expect the PO meter readings to sit near
zero keyed-and-silent, rise clearly with the tone, `unkeyed: True`, the
original power, mode and frequency restored, and `Q7 PASS`. Watch the radio:
it should key and unkey visibly. If the script ever prints the
UNKEY-BY-HAND banner, unkey the radio at once. In that case the script
has sent nothing after its unkey attempts, so power, mode and frequency
are left at 5 W, DATA-U and the WSPR dial; restore them by hand.

If the tone played from the phone's speaker instead, Q7 fails on audio
routing, which is the route 2 case above.

## Phone facts from Step 0a

Pixel 9 Pro XL, read over adb on 2026-12-17, phone attached to the laptop.

| Query | Answer | What it means |
|---|---|---|
| Android version | 17 | |
| Child-process limit | `null`, `null` | Defaults, so the limit is in force (32 processes, killed when exceeded). Lift it with Developer options, "Disable child process restrictions", before Q4 |
| `usb.host` feature | present | Q1 can run on this phone |
| Port modes | `supported_modes=dual`, `can_change_mode=true` | The port can be host or device |
| Role combinations | source+host, sink+device | Listed with the laptop attached. Host while sinking power (charge-through, Q6) is not listed; whether it appears with a PD hub attached is what Q6 checks |
| Source power | 5 V, 900 mA, fixed | All the phone offers the radio's USB devices. The FTX-1's USB-C port is also its PD charge input, which needs 15 V at 45 W (Operating Manual p. 7), so a 5 V source should not charge the battery; whether the radio draws on it anyway shows as phone battery drain during Q4 |
| Screen | 1008x2244, density 360 | "High resolution" setting; design.md open question 6 |
| Termux | not installed | Step 0 to do |

## Results

Fill in after a run.

| Q | Result | Notes (phone model, Android version, adapter, error text) |
|---|---|---|
| Q1 | | |
| Q2 | | |
| Q3 | | |
| Q4 | | |
| Q5 | FAIL | Pixel 9 Pro XL, Android 17, Play Termux, 2026-12-17: phone clock +1.806 s fast against pool.ntp.org, +1.809 against time.google.com and +1.806 against time.cloudflare.com, round trips 0.10 to 0.11 s. The laptop's run of the same probe against four servers read within 0.02 s, so the probe and the servers are not the cause. The phone runs about 79 ms/h (22 ppm) fast and Android resets it only every ~36 h and only past a 2 s error; toggling automatic time did not move it (+1.66 s after). Not a blocker: the app keeps its own offset, design.md section 4.5 |
| Q6 | | |
| Q7 | | |

## How the scripts reach the hardware

Android gives an unprivileged app no `/dev/ttyUSB*` and no ALSA. Termux:API's
`termux-usb` asks for permission and passes an open descriptor for one USB
device (`-E` puts it in `TERMUX_USB_FD`). `ftx1_usb.py` wraps it with
libusb's `libusb_wrap_sys_device`, after telling libusb not to scan for
devices, which Android forbids. The CP2105 is configured with the vendor
requests the Linux `cp210x` driver uses: enable the interface, 38400 baud,
8 data bits, no parity, 2 stop bits (the FTX-1's factory default; it also
suits a radio set to 1), and DTR and RTS dropped. Only interface 0, CAT-1,
is opened; interface 1, CAT-2, can key the radio through RTS or DTR, so
nothing touches it.

Audio does not go through USB at all from Termux's side:
`termux-microphone-record` and `termux-media-player` use Android's audio
framework, and the test observes where Android routes them.

`test_feasibility.py` checks the encodings (line control, baud bytes,
modem-line mask, CAT strings, reply parsing) and the audio analysis on
synthetic recordings. It cannot check the USB path, which is what the phone
run is for.
