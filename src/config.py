"""Station settings, read from cyberdeck.conf.

The same `KEY = value` form as the iGate project's configuration, so the two
read alike: blank lines and `#` comments ignored, values trimmed, unknown keys
refused rather than silently absorbed. An unknown key is almost always a typo,
and a typo that is ignored becomes a setting that mysteriously does nothing.
"""

import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

# Two layouts have to work. On the deck the modules are installed flat into
# /opt/cyberdeck alongside cyberdeck.conf, so the file sits next to this one.
# In the repository the modules are in src/ and the configuration is at the
# project root, one level up. Checking both keeps a single code path for the
# running deck and for anything driven from a checkout.
_CANDIDATES = (
    os.path.join(HERE, "cyberdeck.conf"),
    os.path.join(os.path.dirname(HERE), "cyberdeck.conf"),
)
DEFAULT_PATH = next((c for c in _CANDIDATES if os.path.exists(c)), _CANDIDATES[0])

# The environment wins, so a test can hand the deck a configuration of its own
# without editing the one in the checkout — the same reason
# CYBERDECK_STATE_PATH exists. Nothing on the deck sets it.
DEFAULT_PATH = os.environ.get("CYBERDECK_CONF") or DEFAULT_PATH

# Secrets live beside the configuration and never in it, for the reason the
# iGate project keeps igate.secrets separate: cyberdeck.conf describes a
# station and gets copied, pasted into a message, and read over somebody's
# shoulder at a club meeting. A key does not belong in a file that travels.
#
# Not deck.secrets, which is a different thing — that is consumed by
# build_deck_image.sh on a laptop and baked into the card, so changing a value
# in it means building a new card. This one is read at every start by the
# running deck, which is what a key that can be regenerated needs.
_SECRET_CANDIDATES = (
    os.path.join(HERE, "cyberdeck.secrets"),
    os.path.join(os.path.dirname(HERE), "cyberdeck.secrets"),
)
SECRETS_PATH = next((c for c in _SECRET_CANDIDATES if os.path.exists(c)),
                    _SECRET_CANDIDATES[0])
SECRETS_PATH = os.environ.get("CYBERDECK_SECRETS") or SECRETS_PATH

# Which settings may appear in the secrets file. Anything else there is an
# error for the same reason an unknown key in cyberdeck.conf is: a typo that
# is silently ignored becomes a credential that mysteriously does nothing.
SECRET_KEYS = ("QRZ_API_KEY", "QRZ_USER", "QRZ_PASSWORD",
               "HAMQTH_USER", "HAMQTH_PASSWORD")

# Non-fatal problems found by the last load(), in the order found. The deck
# prints these to stderr at startup so the journal carries them.
#
# A secrets file that cannot be READ lands here rather than raising. It once
# raised, and the result was a deck that crash-looped at 3-second intervals
# with a bare console on tty1: `sudo cp` into /opt/cyberdeck made the file
# root-owned, `chmod 600` locked the service user out of it, and load() died
# before curses started. Credentials are optional on every deck; the panel is
# the device. An unreadable credentials file costs callbook lookups, and that
# is all it may cost.
NOTES = []

def watts(value):
    """A wattage, keeping a fraction only when there is one.

    **Sub-watt power has to be expressible.** `int` was the type here, so
    `TX_POWER = 0.5` was either refused or truncated to 0 -- and the FTX-1 in
    its field configuration transmits down to half a watt and below, which
    WSPR encodes exactly: 0.5 W is 27 dBm, 0.1 W is 20, 50 mW is 17. A
    station running QRPp could not say so.

    5 comes back as 5 rather than 5.0, because "5.0 W" in a log and on a
    panel is noise. The same rule `rigctld_client._watts` follows for a
    reading off the radio, so a configured power and a read one are written
    the same way.
    """
    number = float(value)
    return int(number) if number == int(number) else number


# A name for the error message, since the converter is reported by name.
watts.__name__ = "wattage"


# key -> (default, converter, description)
SCHEMA = {
    "CALLSIGN":        ("", str, "this station's callsign"),
    "NAME":            ("", str, "operator name, for macros"),
    "QTH":             ("", str, "location, for macros"),
    "LOCATOR":         ("", str, "Maidenhead grid square"),
    "RIG":             ("", str, "radio, for memories: {rig}, and logged as "
                                 "MY_RIG on every contact"),
    "ANTENNA":         ("", str, "antenna, for memories: {ant}, and logged as "
                                 "MY_ANTENNA on every contact"),
    # The ceiling of whatever configuration is in use. hamlib reports the
    # power control as a position between 0 and 1, not a wattage, so this is
    # what turns the position into watts — and it is the one number that
    # changes when the station changes. On this station: 6 on the internal
    # battery, 10 on external power, 100 with the amplifier.
    #
    # Generic on purpose. Reading watts straight out of the radio needs a
    # command only that radio has; one setting works on any rig hamlib can
    # drive. See docs/qso_log_design.md §6c.
    "TX_POWER_MAX":    (0, int, "maximum transmit power in watts for the "
                                "current configuration; scales the CAT power "
                                "reading. 0 means do not scale"),
    # Watts. The fallback for when the radio cannot be asked at all: `{power}`
    # and the log prefer a CAT reading and fall back to this.
    "TX_POWER":        (0, watts, "transmit power in watts when the radio "
                                "cannot be read, for memories: {power}, and "
                                "logged as TX_PWR"),
    "RIG_BANDS":       ("", str, "bands this radio covers, comma separated, "
                                 "e.g. '80 m, 40 m, 20 m'. Empty means all of "
                                 "them — the FTX-1 covers every band listed"),

    # Logging. Off, and absent when off: no key bound, no status field, no
    # file created, nothing in the main loop. See docs/qso_log_design.md §1.
    # This is the value at boot; the menu toggle overrides it in the state
    # file, the same arrangement REMEMBER_STATE uses for mode and carrier.
    "LOGGING":         ("no", str, "yes | no — the contact log, off by default"),
    "LOG_PATH":        ("", str, "contact log file; blank means "
                                 "~/.local/share/cyberdeck/qso.log"),

    # -- WSPR -------------------------------------------------------------
    #
    # A spot is not a QSO, so none of this touches the contact log: the spot
    # log is its own file. See docs/wspr_design.md §5.
    "WSPR_LOG_PATH":   ("", str, "WSPR spot log; blank means wspr.log "
                                 "beside the contact log"),
    "WSPR_BANDS":      ("", str, "bands to hop through, comma separated, "
                                 "e.g. '40 m,30 m'; one means no hopping, "
                                 "blank means 40 m"),
    # WSJT-X's default, matched rather than invented for the same reason
    # wsprd is the decoder. Beaconing in every slot hears nothing and
    # crowds a shared 200 Hz window.
    "WSPR_TX_PERCENT": (20, int, "fraction of slots that beacon rather "
                                 "than listen; 0 never transmits"),
    # The one function that runs with nobody watching. The failure it
    # prevents is a deck left beaconing on a park bench for an afternoon.
    "WSPR_TIMEOUT_MIN": (60, int, "stop WSPR after this many minutes; "
                                  "0 means no limit"),
    # Armed, not automatic: this plus WSPR running plus a network are three
    # conditions and all three are the operator's.
    "WSPR_UPLOAD":     ("yes", str, "report spots to wsprnet while WSPR "
                                    "runs and there is a network"),
    # By NAME. The card INDEX moves between reboots -- the codec was card 1
    # and became card 2 when HDMI probed first -- and an index that moves
    # points the capture at the wrong hardware entirely.
    # **A separate capture device, because `plughw` AVERAGES the channels.**
    # The FTX-1's codec presents a two-channel capture and feeds audio on
    # the left only: measured 2026-11-26 at ch0 -16.8 dBFS against ch1
    # -65.7. `plughw` converts stereo to mono by averaging, which halves
    # the live channel against the dead one and costs about 6 dB -- and the
    # loss happens after the capture mixer, so no amount of gain recovers
    # it. An ALSA device using `route_policy copy` takes channel 0 instead
    # and gives the 6 dB back. Blank means "use WSPR_DEVICE", so a deck
    # with no such device behaves as before.
    #
    # The device itself lives in the operator's `~/.asoundrc` on the deck,
    # not here: it is machine configuration, and `docs/wspr_deploy.md`
    # carries the stanza. On this deck it is named `ftx1rx`.
    "WSPR_RX_DEVICE":  ("", str, "ALSA device for WSPR capture only; blank "
                                 "uses WSPR_DEVICE. Use one that takes a "
                                 "single channel rather than averaging"),
    "WSPR_DEVICE":     ("plughw:CARD=Device,DEV=0", str,
                        "ALSA device for WSPR capture and playback; address "
                        "the card by name, since indexes move"),
    # Transmit amplitude, WSPR's own. Not the playback mixer, which fldigi
    # shares: a level set there turns the digimodes down with it.
    # **9 and 100 are MEASURED on this deck, 2026-11-28.** With
    # `WSPR_TX_DRIVE` at 50%, the operator found the ALC dead flat at 9%
    # and just moving at 10%, at about 5 W on the radio's meter -- so 9% is
    # the setting and the threshold is one step above it. 100% capture puts the receive
    # level near -33 dBFS, inside the band `render.METER_GOOD_LO/HI` marks.
    # They were 50 and 70, generic numbers that suited nothing here.
    # See `docs/audio_gain_staging.md`.
    "WSPR_TX_LEVEL":   (9, int, "WSPR transmit audio level, percent of "
                                 "full scale; lower it if the ALC engages"),
    # And the capture side, which IS the shared mixer -- WSPR owns the codec
    # exclusively while it runs, so it sets this on start and puts it back
    # on stop rather than changing the station's level.
    "WSPR_RX_GAIN":    (100, int, "WSPR capture gain, percent; restored "
                                  "when WSPR stops"),
    # The digimode pair. Separate keys from WSPR's two because they are set
    # against different instruments, even though the capture one is the same
    # ALSA control.
    #
    # **The drive is the PLAYBACK mixer**, where WSPR's transmit level is a
    # scale on the file it renders. fldigi plays through the codec like any
    # other program, so a mixer level is the only place to set it -- and
    # that level is shared with anything else that plays.
    #
    # The default is deliberately low: on the FTX-1 the radio clamped above
    # about half scale and PSK31 came out distorted at the shipped level, so
    # a first run that is quiet and clean beats one that splatters.
    #
    # **32% is the measured operating point** (operator, 2026-11-28, on the
    # digimode transmit calibration screen): -25 dB on the mixer, the ALC
    # does not engage, and the radio makes the power its control is set to.
    # Found the same way as WSPR_TX_LEVEL's 9% -- raise to the ALC knee,
    # back off one step, confirm on the power meter.
    "DIGI_TX_DRIVE":   (32, int, "digimode transmit drive, percent of the "
                                 "playback mixer; lower it if the ALC "
                                 "engages"),
    # WSPR's own playback-mixer level, the counterpart to DIGI_TX_DRIVE.
    # Applied on entering the WSPR area, so the two areas' transmit paths
    # stay independent over one shared control.
    #
    # **This is where the attenuation belongs, not in WSPR_TX_LEVEL.** The
    # mixer gives about 1 dB per step across 37 steps; the software scale
    # is a percentage of amplitude whose bottom end is 1%. With the mixer
    # pinned open the operator's ALC threshold landed at 1% software -- the
    # minimum -- leaving one usable setting and no headroom. 32% is about
    # -25 dB on this codec, which puts the threshold mid-scale on the
    # software knob. Re-derive it if the radio's USB MOD GAIN changes.
    # **50%, the operator's figure, 2026-11-27.** See
    # `docs/audio_gain_staging.md` for the whole chain and why this stage
    # carries the coarse attenuation.
    "WSPR_TX_DRIVE":   (50, int, "WSPR playback mixer level, percent; the "
                                 "coarse attenuation, with WSPR_TX_LEVEL "
                                 "the fine adjustment"),
    # **The same control `WSPR_RX_GAIN` sets**, and deliberately a second
    # key. WSPR takes the codec exclusively and restores the gain when it
    # stops, so its value is a per-session loan; this one is the station's
    # level the rest of the time, and the two differ mid-session. There is
    # nothing separate to calibrate: one codec, one capture gain.
    #
    # **74% is the measured operating point** (operator, 2026-11-28, on the
    # digimode receive calibration screen): -31 dBFS on the meter, inside
    # the -40 to -30 target band. Independent of `WSPR_RX_GAIN` despite
    # sharing `Mic`'s cvolume, for the reason given under DIGI_TX_CONTROL.
    #
    # 74 is also the number that exposed the missing per-area restore: the
    # WSPR audio menu once read 74% with WSPR off because that was what the
    # digimodes had left on the control. It now means only "the digimode
    # value", and arriving at either area asserts that area's own.
    #
    # **The state file holds 75, not 74, and that is not drift.** `Mic`'s
    # cvolume has 36 raw steps, so 74% and 75% both set raw 26; the
    # calibration screen stores what `amixer` reads back rather than what
    # it asked for, and amixer calls raw 26 75%. Same physical setting.
    # Expect a fresh deck to boot at 74 and read 75 after the first step.
    "DIGI_RX_GAIN":    (74, int, "digimode capture gain, percent; the "
                                 "station's level outside a WSPR session"),
    # **`Speaker`, measured on this codec 2026-11-27.** `PCM` is the common
    # name elsewhere and does not exist here -- the deck answered "no
    # playback control named 'PCM'". The codec has exactly three controls:
    #
    #     Speaker             pvolume pswitch              <- this one
    #     Mic                 pvolume cvolume pswitch cswitch
    #     Auto Gain Control   pswitch
    #
    # **`Mic` reports a playback volume too, and it is the wrong one.**
    # That is the microphone monitor path and it ships `[off]`; picking it
    # by searching for "a control with pvolume" would set a muted sidetone
    # and leave the drive untouched. Capture is `Mic`'s cvolume, which is
    # what `WSPR_RX_CONTROL` addresses.
    #
    # **One mixer, two areas, and they do not disturb each other.** Both
    # `DIGI_TX_DRIVE` and `WSPR_TX_DRIVE` address this same `Speaker`
    # control, because there is one codec. They stay independent because
    # `Deck._apply_area_levels` writes the arriving area's own value every
    # time the operator enters that area, so whatever the other area left
    # on the control is overwritten before anything plays.
    #
    # **An earlier comment here said to recheck the WSPR transmit level
    # after changing this one. That is wrong and was removed**, along with
    # the matching hint on the digimode transmit screen: it described the
    # behavior from before the per-area restore existed.
    "DIGI_TX_CONTROL": ("Speaker", str, "ALSA playback control for the "
                                        "digimode transmit drive; shared "
                                        "with WSPR's output"),
    # A NAME, and a string: `amixer -c` takes either an index or a card id,
    # and the id is the one that survives a reboot.
    "WSPR_RX_CARD":    ("Device", str, "ALSA card for the capture mixer, by "
                                       "name from /proc/asound/cards"),
    # Auto Gain Control ships ON on this codec and has to be off. It
    # compresses a constant-envelope signal whose amplitude carries no
    # information, and it corrupts the SNR figures `wsprd` reports and
    # uploads to wsprnet. Turned off while WSPR owns the codec and put back
    # afterwards, like the gain.
    "WSPR_RX_AGC":     ("Auto Gain Control", str,
                        "the codec's AGC switch, turned off while WSPR runs; "
                        "blank to leave it alone"),
    "WSPR_RX_CONTROL": ("Mic", str, "the capture control amixer names on "
                                    "that card"),
    "WSPR_SESSION":    ("", str, "the WSPR session being logged; blank is "
                                 "no session"),
    "WSPR_SESSION_START": ("", str, "when that session began, pinned at "
                                    "its start"),
    # How tall one contact is in the list. One line is the contact; two adds
    # where they are; three adds this station's side and the notes. A contact
    # always takes exactly this many rows, blank ones included, because the
    # arrows select whole contacts.
    "LOG_LINES":       ("1", str, "1 | 2 | 3 — lines per contact in the log "
                                  "list; more shows more fields, fewer shows "
                                  "more contacts"),
    # The session in progress, as an ISO timestamp. Written onto every
    # contact of the session so that a session is (ACTIVITY, ACTIVITY_START)
    # -- which is what lets one park be activated twice and an activation
    # cross UTC midnight. Normally set on the panel and remembered in the
    # state file; in the conf it pins a session for an unattended start.
    "ACTIVITY_START":  ("", str, "the session's start, ISO 8601; blank means "
                                 "the master log. Set on the panel"),
    # There is deliberately no POTA setting. POTA is an activity — ACTIVITY =
    # POTA — because a toggle and an activity that both mean "show the park
    # fields" are two controls for one thing, and they drift.
    "MY_PARK":         ("", str, "this station's POTA or SOTA reference while "
                                 "activating, e.g. US-5678; blank otherwise"),
    "OPERATING":       ("auto", str, "auto | digital | voice — where the "
                                     "logged mode comes from. auto fills it "
                                     "in from fldigi on digital and leaves "
                                     "voice alone; see qso_log_design.md §6"),
    # An ACTIVITY is one operating session the operator names: a park
    # activation, a weekend of a QSO party. An ACTIVITY_TYPE is the template
    # it uses -- GENERAL, POTA, CONTEST, or one built on the panel. These were
    # a single setting holding the type name; a conf that still spells it that
    # way is read as both, and says so in config.NOTES.
    "ACTIVITY":        ("", str, "name of the current logging session, e.g. "
                                 "'Bald Eagle SP'; blank is the master log. "
                                 "An activity is a label on records in the "
                                 "one log, not a file of its own"),
    "ACTIVITY_TYPE":   ("", str, "which log schema the current activity "
                                 "uses: GENERAL, POTA, CONTEST or one of your "
                                 "own. See activities.conf and "
                                 "qso_log_design.md §6b"),
    "EXCHANGE_TX":     ("", str, "this station's exchange for the current "
                                 "activity — a class, county or section; the "
                                 "same on every contact of an event"),
    # Which earlier contact counts as already worked. The right answer is a
    # property of the event, not of the logger: a QSO party scores once per
    # band, Field Day once per band and mode, a park activation not at all.
    "DUPE_CHECK":      ("band+mode", str, "off | call | band | mode | "
                                          "band+mode — when to say a station "
                                          "has been worked before"),
    # On by default (2026-10-14, the operator's decision). It sends every
    # call worked to a third party, which is why it remains a setting of its
    # own rather than following LOGGING -- but a name and a grid filled in
    # automatically is most of what a log is for, and a station with no
    # network simply shows "no wifi" instead of pretending to be off.
    "CALLBOOK":        ("yes", str, "yes | no — look up callsigns over the "
                                    "network. Sends every call worked to a "
                                    "third party. On, it reads 'no wifi' when "
                                    "there is no default route"),

    # Secrets. These are NOT read from cyberdeck.conf — see SECRETS_PATH below
    # and the note on `load`. They are listed here so the rest of the program
    # can read settings["QRZ_API_KEY"] without knowing where it came from.
    "QRZ_API_KEY":     ("", str, "QRZ logbook API key; read from "
                                 "cyberdeck.secrets, never from cyberdeck.conf"),
    # QRZ's XML callsign lookup, which is a DIFFERENT service from the logbook
    # upload above with a different credential and a different subscription.
    # An account name and password, not a key.
    "QRZ_USER":        ("", str, "QRZ account name for XML callsign lookup; "
                                 "read from cyberdeck.secrets"),
    "QRZ_PASSWORD":    ("", str, "QRZ account password; read from "
                                 "cyberdeck.secrets"),
    # HamQTH covers the world where callook.info covers only the US. It needs
    # an account, so the credentials are secrets, not configuration.
    "HAMQTH_USER":     ("", str, "HamQTH account callsign; read from "
                                 "cyberdeck.secrets"),
    "HAMQTH_PASSWORD": ("", str, "HamQTH password; read from "
                                 "cyberdeck.secrets"),

    # LoTW. Signing happens off the deck — see qso_log_design.md §11 — so
    # there is no certificate and no passphrase here, only the station
    # location name tqsl was configured with, which the export note quotes
    # back so the command can be copied and pasted.
    "LOTW_LOCATION":   ("", str, "tqsl Station Location name for this "
                                 "station, e.g. 'Home'; blank if unused"),

    "WIFI_ON_START":   ("yes", str, "switch the WiFi radio back on at every start"),
    "DEFAULT_MODE":    ("BPSK31", str, "modem selected at startup"),
    "DEFAULT_CARRIER": (1500, int, "audio carrier parked here, in Hz"),
    "COLOR":          ("matrix", str, "hal | deckard | matrix | tron | ripley"),
    "FONT":            ("12x24", str, "console font; sets the character grid"),

    "FLDIGI_URL":      ("http://127.0.0.1:7362/", str, "fldigi's XML-RPC address"),
    # Where rigctld is. Configurable rather than hard-coded so a second
    # instance can be addressed -- which is what `tools/deck_local.py` needs
    # when a real fldigi or rigctld already holds the usual port.
    "RIGCTLD_HOST":    ("127.0.0.1", str, "rigctld's address"),
    "RIGCTLD_PORT":    (4532, int, "rigctld's port"),
    "POLL_MS":         (200, int, "how often to ask fldigi for new text"),
    "SCROLLBACK":      (2000, int, "transcript lines kept in memory"),
    "TX_TIMEOUT":      (180, int, "seconds before an over is aborted; 0 disables"),
    "RX_HOLD_MS":      (1000, int, "always ignore decodes for this long after "
                                   "an over ends; the receiver recovering from "
                                   "transmit decodes as garbage. 0 disables"),
    "RX_HOLD_MAX_MS":  (4000, int, "keep ignoring them, up to this long, until "
                                   "the modem reports a real signal. 0 uses the "
                                   "fixed RX_HOLD_MS window instead"),
    "TIMESTAMPS":      ("yes", str, "yes | no"),
    "TOUCH":           ("yes", str, "yes | no — drag the transcript to scroll"),
    # The ring `^O` and `^P` walk, as a comma-separated ordered list of area
    # names. Blank means the built-in order. Deck & rig cannot be removed --
    # it carries the way out of a misconfigured deck -- and an unknown name
    # is ignored rather than refused, so a typo costs one stop and not a boot.
    "RING_ORDER":      ("", str, "ring order, comma separated: settings, "
                                 "logging, digimodes, wspr, alloc"),
    # Which license class the band plan and the auto tuner show.
    "LICENSE_CLASS":   ("us_general", str, "band plan to display and sweep: "
                                           "us_general | us_extra"),
    # How long each frequency is held for the tuner to settle, counted from
    # the moment the radio reports itself on the new frequency. Five seconds
    # suits a cold start; a re-sweep where the tuner begins near a stored
    # memory can be far shorter. **Too short fails silently** -- the radio
    # cannot report that an external tuner finished -- so the floor is
    # `tuner.MIN_DWELL_S`, 0.5 s, and `+`/`-` on the screen stop at 5 s.
    "TUNER_DWELL_S":   (5.0, float, "seconds held at each tuner memory"),
    # Getting the files off the deck. The staging directory is where the
    # transcript is written for an export; the logs and the settings are
    # served where they already live.
    "EXPORT_DIR":      ("~/.local/share/cyberdeck/export", str,
                        "where an export writes the transcript"),
    "EXPORT_PORT":     (8080, int, "port the export page is served on"),
    "EXPORT_IDLE_MIN": (5, int, "minutes with no download before the export "
                                "server closes itself"),
    # What `^G` on the conversation screen does with the station named in
    # the last received line. Cycled from the digimodes menu.
    "LOG_HOTKEY":      ("prefill", str, "what ^G does with the station in the "
                                        "last received line: log | prefill | "
                                        "prefill_stay"),
    # Which of the three map views the maps open on. Cycled with `v`.
    # **`wide` was dropped 2026-10-23**, "too nearly the same picture to be
    # worth a press" (`wsprmap.VIEWS`). The description offered it for a
    # month after the asset and the code stopped having it, which is a
    # setting the deck tells the operator to use and then ignores:
    # `next_view` falls back to the default on a name it does not know.
    "MAP_VIEW":        ("global", str, "map view: focus (the USA) | global"),
    "PAIR_ON_NO_KEYBOARD": ("yes", str, "yes | no — open the pairing screen at "
                                        "startup when no keyboard exists to "
                                        "open it with"),
    "TOUCH_DEVICE":    ("", str, "/dev/input/eventN; empty finds the "
                                 "touchscreen by capability"),
    "TOUCH_ROW_PIXELS": (24, int, "the console cell height, so a drag of one "
                                  "row moves the transcript by one line"),
    "INHIBIT_ON_START": ("yes", str, "yes | no — start with transmit inhibited"),
    # NOT written to the radio. The deck reports the rig's mode and never
    # changes it -- see cyberdeck._report_rig_mode. Kept in the schema so an
    # existing cyberdeck.conf still loads, and because the value records what
    # this station's data mode is for anyone reading the file.
    "RIG_MODE":        ("PKTUSB", str, "this station's data mode, for "
                                       "reference only. The deck reports the "
                                       "radio's mode and never sets it; "
                                       "transmit is inhibited while the radio "
                                       "is not in a data mode"),
    "RSID_ON_START":   ("yes", str, "yes | no — follow other stations' mode "
                                    "identifiers automatically"),
    "REMEMBER_STATE":  ("yes", str, "yes | no — restore mode, carrier, color "
                                    "and timestamps across restarts"),
    "STATE_PATH":      ("~/.local/state/cyberdeck.json", str,
                        "where that is kept; delete it to start clean"),

    # Message memories, inserted at the cursor by F5-F12. {call}, {name},
    # {qth}, {grid}, {rig} and {ant} are replaced from the station settings
    # above, and {power} from the radio itself when it answers, so
    # a memory does not have to be rewritten when the callsign changes.
    # Memories edited on the deck are written to STATE_PATH and override these.
    "MEMORY_5":  ("CQ CQ CQ DE {call} {call} {call} PSE K", str, "F5"),
    "MEMORY_6":  ("DE {call} {call} K", str, "F6"),
    "MEMORY_7":  ("NAME HR IS {name} {name}, QTH {qth} {qth}. HW? BTU", str, "F7"),
    "MEMORY_8":  ("RIG IS {rig} RUNNING {power} TO {ant}. ", str, "F8"),
    "MEMORY_9":  ("TNX FB QSO. 73 ES GD DX. DE {call} SK", str, "F9"),
    "MEMORY_10": ("", str, "F10"),
    "MEMORY_11": ("", str, "F11"),
    "MEMORY_12": ("", str, "F12"),
}

COLORS = ("hal", "deckard", "matrix", "tron", "ripley")

# Duplicated from qsolog rather than imported: config.py is loaded before
# anything else and importing a feature module into it would make the
# configuration depend on the feature, which is backwards.
_PARK_RE = re.compile(r"^[A-Z]{1,3}-\d{3,5}$")


class ConfigError(Exception):
    pass


# Settings renamed since a config file may have been written. Accepting the
# old spelling costs one lookup; refusing it would stop the terminal from
# starting at all, since an unknown key is an error — and a deck that will not
# boot because a file says COLOUR is a poor trade for consistency.
ALIASES = {
    "COLOUR": "COLOR",
}


def load(path=None, secrets_path=None):
    """Return a dict of settings. A missing file is not an error: the
    defaults describe a usable station that simply has no callsign yet, and
    refusing to start over a missing file would be unhelpful on a first run."""
    path = path or DEFAULT_PATH
    del NOTES[:]
    values = {k: v[0] for k, v in SCHEMA.items()}
    if not os.path.exists(path):
        return values

    unknown = []
    with open(path, encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            if "=" not in line:
                raise ConfigError(f"{path}:{lineno}: expected KEY = value")
            key, _, value = line.partition("=")
            key, value = key.strip().upper(), value.strip()
            key = ALIASES.get(key, key)
            if key not in SCHEMA:
                unknown.append(f"{path}:{lineno}: unknown setting '{key}'")
                continue
            if key in SECRET_KEYS:
                # Refused, not quietly honored. The whole point of the split is
                # that cyberdeck.conf is safe to hand over — pasted into a
                # message, read over a shoulder at a club meeting. A credential
                # that works from here is a credential that travels, and it
                # would work silently, which is the worst of both.
                raise ConfigError(
                    f"{path}:{lineno}: {key} is a credential and does not "
                    f"belong in this file, which gets copied around. Put it in "
                    f"{SECRETS_PATH} instead (mode 600).")
            converter = SCHEMA[key][1]
            try:
                values[key] = converter(value)
            except ValueError:
                raise ConfigError(
                    f"{path}:{lineno}: {key} = '{value}' is not a "
                    f"{converter.__name__}") from None

    if unknown:
        raise ConfigError("\n".join(unknown))

    _load_secrets(values, secrets_path)
    _split_activity(values)
    validate(values)
    return values


def _split_activity(values):
    """Read an old ACTIVITY that named a type, not a session.

    Before an activity and an activity type were different things, ACTIVITY
    held the type: `ACTIVITY = POTA`. Such a line is read as both -- a session
    called POTA using the POTA type -- which is what the deck did then and
    loses nothing. Anything else in ACTIVITY is a session name and is left
    alone.
    """
    name = str(values.get("ACTIVITY", "") or "").strip()
    kind = str(values.get("ACTIVITY_TYPE", "") or "").strip()
    if not name or kind:
        return values
    if name.upper() in ("GENERAL", "POTA", "CONTEST"):
        values["ACTIVITY_TYPE"] = name.upper()
        NOTES.append(
            "cyberdeck.conf: ACTIVITY = {0} names an activity TYPE. It is "
            "being read as an activity called {0} using the {0} type. Set "
            "ACTIVITY_TYPE = {0} and give ACTIVITY the name of the session "
            "to silence this.".format(name.upper()))
    return values


def _load_secrets(values, path=None):
    """Overlay cyberdeck.secrets, if there is one.

    A missing file is the normal case and not an error — most decks have no
    credentials at all, and the features that want them are off by default.
    A key named here that is not in SECRET_KEYS is refused, so a value put in
    the wrong file is reported rather than ignored.

    An UNREADABLE file is a note, not an error. See NOTES.
    """
    # The environment is consulted here rather than only at import, so a test
    # can point this somewhere empty after the module is loaded. Without that
    # every test calling load() silently picks up the operator's real key.
    path = path or os.environ.get("CYBERDECK_SECRETS") or SECRETS_PATH
    if not os.path.exists(path):
        return values

    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        NOTES.append(
            f"{path}: cannot be read ({exc.strerror}), so callbook lookups "
            f"have no credentials. It is most likely owned by root rather "
            f"than by the user the deck runs as -- chown it to that user and "
            f"chmod it 600.")
        return values

    unknown = []
    for lineno, raw in enumerate(lines, 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            raise ConfigError(f"{path}:{lineno}: expected KEY = value")
        key, _, value = line.partition("=")
        key, value = key.strip().upper(), value.strip()
        if key not in SECRET_KEYS:
            unknown.append(
                f"{path}:{lineno}: '{key}' does not belong in a secrets "
                f"file (expected one of: {', '.join(SECRET_KEYS)})")
            continue
        values[key] = value
    if unknown:
        raise ConfigError("\n".join(unknown))
    return values


def validate(values):
    if values["COLOR"].lower() not in COLORS:
        raise ConfigError(
            f"COLOR = '{values['COLOR']}' is not one of: {', '.join(COLORS)}")
    values["COLOR"] = values["COLOR"].lower()

    if not 100 <= values["DEFAULT_CARRIER"] <= 4000:
        raise ConfigError(
            f"DEFAULT_CARRIER = {values['DEFAULT_CARRIER']} is outside any SSB "
            "passband; use something like 1500")

    if not 50 <= values["POLL_MS"] <= 5000:
        raise ConfigError(f"POLL_MS = {values['POLL_MS']} is not sensible")

    if values["TX_TIMEOUT"] < 0 or values["TX_TIMEOUT"] > 3600:
        raise ConfigError("TX_TIMEOUT must be 0 (disabled) to 3600 seconds")

    if values["SCROLLBACK"] < 100:
        raise ConfigError("SCROLLBACK below 100 lines is not worth keeping")

    if values["TIMESTAMPS"].lower() not in ("yes", "no"):
        raise ConfigError("TIMESTAMPS must be yes or no")
    values["TIMESTAMPS"] = values["TIMESTAMPS"].lower()

    for key in ("LOGGING", "CALLBOOK"):
        if values[key].lower() not in ("yes", "no"):
            raise ConfigError(f"{key} must be yes or no")
        values[key] = values[key].lower()

    for key in ("TX_POWER", "TX_POWER_MAX"):
        if not 0 <= values[key] <= 2000:
            raise ConfigError(
                f"{key} = {values[key]} is not a plausible wattage; "
                "0 means 'leave it to the radio'")

    import qsolog as _qsolog
    if values["DUPE_CHECK"].lower() not in _qsolog.DUPE_RULES:
        raise ConfigError(
            f"DUPE_CHECK = '{values['DUPE_CHECK']}' must be one of: "
            f"{', '.join(_qsolog.DUPE_RULES)}")
    values["DUPE_CHECK"] = values["DUPE_CHECK"].lower()

    if values["OPERATING"].lower() not in ("auto", "digital", "voice"):
        raise ConfigError(
            f"OPERATING = '{values['OPERATING']}' must be auto, digital or "
            "voice")
    values["OPERATING"] = values["OPERATING"].lower()

    # A park reference typed into the configuration with the wrong shape is
    # worth refusing at start rather than discovering in an upload that POTA
    # rejects weeks later.
    park = values["MY_PARK"].strip().upper()
    if park and not _PARK_RE.match(park):
        raise ConfigError(
            f"MY_PARK = '{values['MY_PARK']}' is not a POTA reference "
            "(expected something like US-5678)")
    values["MY_PARK"] = park
    return values
