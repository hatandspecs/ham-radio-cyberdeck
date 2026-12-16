# Android port: design notes

Status, 2026-12-16: proposal. The deciding facts come from
[`feasibility_test.md`](feasibility_test.md), which has not been run yet.

## 1. What is being proposed

An Android phone or tablet as a third way to run the deck, beside the Pi
3A+ and the laptop. The phone replaces the Pi, the panel and the battery in
one object the operator already carries; the Bluetooth keyboard and the
FTX-1 stay. The Pi deployment remains the reference: the port is an
alternative, not a migration.

Out of scope: a touch-first redesign. The deck is a keyboard terminal on a
66x20 grid, and an Android version keeps that shape.

## 2. What the deck is made of, and what each part becomes

The deck has three layers (README, "How"): pure logic, a curses layer, and
clients for things outside the program. They port very differently.

| Layer | Modules | On Android |
|---|---|---|
| Pure logic | `qsolog`, `session`, `logform`, `activities`, `menus`, `wspr`, `wsprsched`, `wsprbands`, `bandplan`, `bandmodes`, `config`, `grid`, `wsprlog` | **Unchanged.** Plain Python with no terminal, sound card or serial port in it |
| Rendering | `render.py` | **Unchanged.** Renderers return `(text, attribute)` segments, so any view that can paint a grid of styled cells can draw them |
| Color schemes | `colors.py` | **Adapted.** The five schemes carry over; the code that programs the Linux console palette (`curses`, `fcntl`) does not |
| Curses layer | `cyberdeck.py` main loop and key dispatch, `fbdraw.py`, `touch.py` | **Replaced.** No console, no `/dev/fb0`, no evdev. A view paints the 66x20 grid in Terminus Bold; Android delivers Bluetooth keyboard events, including Ctrl and F-keys, to the focused view |
| Modem | fldigi over XML-RPC (`fldigi_client.py`) | **Replaced; the hardest part** (section 4.1) |
| Rig control | rigctld (`rigctld_client.py`) on `/dev/ttyUSB0` | **Replaced** by CAT over the USB host API (section 4.2) |
| WSPR receive | `arecord` + `wsprd` subprocesses (`wsprrx.py`) | `wsprd` compiled with the NDK; capture through AAudio (section 4.3) |
| WSPR transmit | `wsprtx.py`: tones rendered in pure Python, played with `aplay` | Rendering **unchanged**; playback through AAudio; PTT over CAT |
| Platform | `wifi.py` (`nmcli`), `btpair.py` (BlueZ), systemd units | **Dropped.** Android owns WiFi, pairing and process lifetime |
| Export | `export.py` HTTP server | Works as is; Android's share sheet is the more natural route |

Most of the code by volume, and most of the test suite, is in the first two
rows.

## 3. Three routes

**Route 1: Termux with a Debian userland (proot).** The existing program,
fldigi under Xvfb and `wsprd` run nearly unchanged. It stalls on two walls:
Android offers no ALSA, so audio needs a PulseAudio bridge, and no
`/dev/ttyUSB*`, so rigctld needs a bridge from a `termux-usb` descriptor to
a pseudo-terminal. Android 12 and later also kill Termux's child processes
(the "phantom process" limit) unless that is disabled over adb. Useful as a
spike measured in days; too fragile to operate with.

**Route 2: a native app that embeds the deck's Python.** Chaquopy (MIT
licensed) runs Python inside an Android app. The pure-logic and rendering
modules run as they are; a Kotlin layer draws the segments, owns the USB
devices, the audio and a foreground service, and replaces the curses main
loop. This keeps the tested logic and is the realistic route to something
operable. It is weeks to months of work: a new interface layer and three new
clients (modem, CAT, audio).

**Route 3: a full Kotlin rewrite.** The cleanest result and the most work,
and it discards the test suite that makes the deck trustworthy. Rejected.

**Route 2 is the one worth taking, if the feasibility test passes.** Route 1
is worth a short spike only if a quick on-air demonstration matters more
than the result.

## 4. The hard problems

### 4.1 The modem

The deck's founding rule is "do not write signal processing": fldigi does
it. fldigi has no Android build. The nearest code is AndFLmsg, an Android
port of fldigi's modems in Java under the GPL. The deck uses BPSK31, BPSK63,
RTTY, Olivia 8/250 and 8/500, MFSK16, THOR22 and CW (`bandmodes.py`).
Whether AndFLmsg covers all of them, RTTY and CW especially, is unverified
and decides how much of the rule survives. Reusing its modem code keeps the
rule; writing modems does not.

### 4.2 CAT and PTT

Unprivileged apps cannot open `/dev/tty*`. Android's USB host API gives an
app a device after the user grants permission, and a userspace driver
(`usb-serial-for-android`, MIT, handles CP210x and CDC-ACM) speaks to it.
The FTX-1 needs one port for both CAT and PTT: the deck keys through
rigctld's `T 1`, which hamlib sends as CAT on the same CP2105 port, and the
CAT manual confirms `TX1;` is "CAT TX ON". The CAT-2 (Standard) port can
key the radio through RTS or DTR, so the app never opens it. hamlib's
model 1051 logic is replaced by direct CAT strings, which the deck already
uses for some things (`read_cat`, `send_cat`).

### 4.3 Audio

There is no ALSA device to name. Audio goes through AAudio (or Oboe), and
Android's audio policy decides whether capture comes from the USB codec or
the phone's microphone. A native app can request the USB device explicitly
(`AudioDeviceInfo`, `setPreferredDevice`); Termux cannot, which is why the
feasibility test checks where the default route lands. The deck's measured
levels (`docs/audio_gain_staging.md`: `USB MOD GAIN` 50, `USB OUT LEVEL`
100 in DATA) live in the radio and carry over; the software stages are
re-measured.

### 4.4 Running in the background

Android suspends or kills apps that are not visible. A WSPR session runs for
hours with the screen off and depends on two-minute slot timing. That needs
a foreground service with a persistent notification and a wake lock, which
is ordinary for this kind of app but is a lifecycle the Pi never had.

## 5. Safety: the radio must always unkey

On the Pi, every stop path unkeys: `_leave_cleanly` turns SIGTERM, SIGINT
and SIGHUP into an unwind so `main`'s `finally` runs, and `wsprtx.py` reads
PTT back rather than trusting the command. Android can end a process with
no signal and no unwind (low memory, force stop, a crash in native code), and
a radio keyed by CAT stays keyed when its controller vanishes.

Required before any Android build transmits:

1. PTT read back after every key and unkey, as `wsprtx.py` does.
2. Unkey in the foreground service's teardown and on USB detach.
3. Keyed time bounded in the app, as `TX_TIMEOUT` is on the deck.
4. A backstop in the radio itself, if the FTX-1 offers a transmit time-out
   timer, so a vanished app cannot hold the air indefinitely.

Item 4 is the only one that survives the app being killed, which makes it
the one that matters most.

## 6. Hardware constraints

- **One port.** The FTX-1 presents three USB devices over one cable:
  CP2105 `10c4:ea70` (CAT), C-Media `0d8c:0016` (audio), Yaesu HRI
  `26aa:0030`. The phone needs USB host (OTG) support and must supply bus
  power to them.
- **Power and charging.** A phone in host mode is usually not charging. A
  long session needs an OTG adapter or hub that passes charge through, and
  the Pi's lesson applies: when fewer than three devices enumerate, suspect
  power before software.
- **Keyboard.** Bluetooth, as on the deck. Android pairs it; `btpair.py`
  is not needed.

## 7. Licensing

The deck is GPLv3 (AGENTS.md records why). Everything this design would
combine with it is compatible: AndFLmsg (GPL), WSJT-X's `wsprd` (GPLv3),
Chaquopy (MIT), usb-serial-for-android (MIT). A GPLv3 app can be distributed
on F-Droid or Google Play as long as its source is published.

## 8. Keeping the port apart from the deck

- Android work lives under `android/`. Nothing under `android/` is copied to
  the deck or run by `tools/run_tests.sh`.
- Route 2 consumes `src/`'s pure-logic and rendering modules as they are.
  A change to `src/` made for the port's sake must stand on its own as a
  deck change and pass the deck's tests; otherwise it lives in an adapter
  under `android/`.
- The Pi remains the reference implementation. Where the two disagree on
  behavior, the Pi's behavior is the specification.

## 9. Open questions

1. Can one unprivileged app hold the CP2105 and the codec at once? (Q1 to
   Q3 of the feasibility test.)
2. Does capture survive ten minutes with the screen off? (Q4.)
3. Does the phone charge while hosting the radio? (Q6.)
4. Which of the deck's modes does AndFLmsg's modem code cover?
5. Does the FTX-1 have a transmit time-out timer, and what is its shortest
   setting? (Section 5, item 4.)
6. Phone or tablet: does a 66x20 grid at a legible size fit a phone held
   in landscape, or is this a tablet project?
