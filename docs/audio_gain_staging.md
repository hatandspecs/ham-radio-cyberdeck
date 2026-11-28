# Audio gain staging

**Read this before changing any audio level, in either direction.** The deck
and the radio have several gain stages in series, the deck owns only some of
them, and getting the split wrong produces faults that look like something
else entirely: a transmitter that ignores its level control, receive audio
that no amount of gain fixes, an ALC that engages at every setting.

Established 2026-11-27 and revised 2026-11-28, on the cyberdeck with an
FTX-1. Every number here was measured or set by the operator, not derived.

## The two chains at a glance

One codec, two areas, four levels the deck owns. WSPR has a software stage
the digimodes do not, which is the one real asymmetry between them.

```mermaid
flowchart LR
    subgraph W["WSPR transmit"]
        direction LR
        W1["WSPR renderer<br/>scales the WAV<br/>WSPR_TX_LEVEL"]
        W2["ALSA playback mixer<br/>control: Speaker<br/>WSPR_TX_DRIVE"]
        W1 --> W2
    end
    subgraph D["Digimode transmit"]
        direction LR
        D1["fldigi modem output<br/>NOT reachable<br/>no deck control"]
        D2["ALSA playback mixer<br/>control: Speaker<br/>DIGI_TX_DRIVE"]
        D1 --> D2
    end
    W2 --> R["FTX-1<br/>USB MOD GAIN 50<br/>then ALC"]
    D2 --> R
    R --> ANT["PA and antenna"]
```

`Speaker` is one control. Both areas address it, and each writes its own
value on arrival. See **One codec, two areas** below.

## The transmit chain, WSPR

Four stages between the rendered audio and the antenna. The deck controls
the first two.

```mermaid
flowchart TB
    A["WSPR renderer<br/>WSPR_TX_LEVEL = 9 percent<br/>amplitude, so −20.9 dB"]
    B["ALSA playback mixer, Speaker<br/>WSPR_TX_DRIVE = 50 percent<br/>raw 0-37 at ~1 dB per step, −18.5 dB"]
    C["Radio: USB MOD GAIN = 50<br/>menu, mode DATA"]
    E["Radio: ALC<br/>the limit, not a control<br/>must stay out"]
    F["PA and antenna<br/>about 5 W"]
    A -->|"deck, software"| B
    B -->|"deck, ALSA"| C
    C -->|"radio"| E
    E --> F
    G["total ahead of the radio<br/>−39.4 dB"]
    A -.-> G
    B -.-> G
```

| | stage | what sets it | range | value |
|---|---|---|---|---|
| 1 | digital amplitude, applied when the WAV is rendered | `WSPR_TX_LEVEL` | 1–100% of full scale | **9%** |
| 2 | ALSA playback mixer on the codec, control `Speaker` | `WSPR_TX_DRIVE` | raw 0–37, ~1 dB/step, −37 dB to 0 dB | **50%** |
| 3 | the radio's own input gain | `USB MOD GAIN`, menu, mode DATA | 0–100 | **50** |
| 4 | the radio's ALC | nothing — it is the limit, not a control | — | must stay out |

Stage 1 is a percentage of **amplitude**, so 9% is −20.9 dB and 1% is
−40 dB. Stage 2 is roughly linear in **decibels**: 46% measured −20.00 dB,
32% measured −25.00 dB and 100% measured 0.00 dB, so about 1 dB per raw
step across 37 steps.

**Stage 2 carries the coarse attenuation and stage 1 is the fine
adjustment.** That split is deliberate: stage 2 has 1 dB resolution over a
37 dB range, while stage 1 has a floor of 1% and no room below it.

### Why that split matters, with the fault that proved it

For one afternoon the deck pinned stage 2 at 100% on the reasoning that WSPR
scales its own samples, so the mixer belonged out of the way. That removed
about 20 dB from stage 2 and left stage 1 to find all of it. The result, from
the operator at the radio:

> at tx level 1% the alc doesn't seem to move, but at 2% it does move

The ALC threshold had moved to **1% — the minimum stage 1 has.** One usable
setting, no headroom under it, and turning the level down did nothing because
there was nowhere down to go. Before that change the operator had been
running 18% with the mixer at 46%, and reported the ALC engaging; the
arithmetic says why:

    stage 1 at 18%   -14.9 dB      stage 1 at  1%   -40.0 dB
    stage 2 at 46%   -20.0 dB      stage 2 at 100%    0.0 dB
                     --------                       --------
                     -34.9 dB total                 -40.0 dB total

The clean point is about **−40 dB total**, so the old 18%/46% setting was
roughly 5 dB into the ALC. The ALC complaints were real and were not a bug
in the deck.

### The settled operating point, measured

With stage 2 at 50% and `USB MOD GAIN` at 50, the operator measured:

| stage 1 | result |
|---|---|
| **9%** | the setting in use — no ALC, and preferred over 10% |
| 10% | also clean; no ALC, no compressor, about 5 W on the radio's meter |
| 11% | ALC engages |

**9% is the setting and the threshold is two steps above it.** That is what
good gain staging looks like here: the useful point sits mid-scale with
headroom in both directions, and a 1% step is about 0.9 dB — fine enough to
find the knee, coarse enough to find it quickly. Compare the pinned-mixer
case above, where the same knee sat between 1% and 2% with nothing below it.

The arithmetic:

    stage 1 at  9%   -20.9 dB
    stage 2 at 50%   -18.5 dB   (46% measured -20.00 dB, ~1 dB per step)
                     --------
                     -39.4 dB total

so the clean point on this station is about **−38 to −40 dB** of total
attenuation ahead of the radio, however it is divided between the stages.

## The transmit chain, digimodes

```mermaid
flowchart TB
    A["fldigi modem output<br/>NOT settable over XML-RPC<br/>the deck has no stage 1 here"]
    B["ALSA playback mixer, Speaker<br/>DIGI_TX_DRIVE = 32 percent<br/>measured −25.00 dB"]
    C["Radio: USB MOD GAIN = 50<br/>menu, mode DATA"]
    E["Radio: ALC<br/>must stay out"]
    F["PA and antenna<br/>the power its control is set to"]
    A --> B
    B -->|"deck, ALSA"| C
    C --> E
    E --> F
```

| | stage | what sets it | range | value |
|---|---|---|---|---|
| 1 | fldigi's own output level | **nothing the deck can reach** | — | — |
| 2 | ALSA playback mixer on the codec, control `Speaker` | `DIGI_TX_DRIVE` | raw 0–37, ~1 dB/step | **32%**, −25.00 dB |
| 3 | the radio's own input gain | `USB MOD GAIN`, menu, mode DATA | 0–100 | **50** |
| 4 | the radio's ALC | nothing | — | must stay out |

**The digimodes have no stage 1 the deck can reach.** fldigi's output level
is not settable over XML-RPC, so `DIGI_TX_DRIVE` on the shared `Speaker`
control is the deck's only transmit lever there. That is the one asymmetry
between the two areas and it belongs to the hardware, not to a design
choice.

### Why the two areas settle on different numbers

Measured by the operator 2026-11-28: **32% is clean, the ALC stays out, and
the radio makes the power its control is set to.** Found the same way as
WSPR's 9% — raise to the ALC knee, back off one step, confirm on the power
meter.

That is −25.0 dB in one stage, against WSPR's −39.4 dB across two. The
difference is not an inconsistency: fldigi's modem output is already well
below the full-scale WAV the WSPR renderer produces, so less attenuation is
needed after it. **This is the concrete reason the two areas must hold
separate values** — a single shared number would be about 14 dB wrong for
one of them.

## The receive chain

Shared by both areas except for which setting is asserted.

```mermaid
flowchart TB
    R["Radio: USB OUT LEVEL = 100<br/>menu, mode DATA<br/>raised from the shipped 50"]
    S["Codec capture: 2 channels<br/>ch0 −16.8 dBFS, ch1 −65.7 dBFS<br/>audio on the LEFT only"]
    T["Capture device<br/>WSPR_RX_DEVICE = ftx1rx<br/>asoundrc, route_policy copy<br/>takes ch0, does NOT average"]
    U["ALSA capture mixer, Mic cvolume<br/>WSPR_RX_GAIN or DIGI_RX_GAIN<br/>raw 0-35"]
    V["Auto Gain Control<br/>ships ON<br/>silenced for WSPR only"]
    W["dBFS meter<br/>target −40 to −30<br/>render.METER_GOOD_LO/HI"]
    R --> S --> T --> U --> V --> W
    X["plughw would AVERAGE the two channels<br/>costs about 6 dB<br/>AFTER the mixer, so gain cannot recover it"]
    S -.->|"the trap"| X
```

| | stage | what sets it | value |
|---|---|---|---|
| 1 | the radio's output level | `USB OUT LEVEL`, menu, mode DATA | **100**, raised from the default of 50 |
| 2 | the capture device, which must take ONE channel | `WSPR_RX_DEVICE` | `ftx1rx` |
| 3 | ALSA capture mixer on the codec, control `Mic` (its cvolume) | `WSPR_RX_GAIN` / `DIGI_RX_GAIN` | per area, below |
| 4 | the codec's `Auto Gain Control` | the deck, for WSPR only | silenced during WSPR, left alone for digimodes |

**`USB OUT LEVEL` is 100, not the shipped 50.** Raised deliberately, and the
deck's capture gain is set relative to it. If it is ever put back to 50 the
receive level drops by about 6 dB and the deck's gain has to be found again.

**Stage 2 is not a level and is easy to miss.** The FTX-1's codec presents a
two-channel capture with audio on the left only: measured ch0 at −16.8 dBFS
against ch1 at −65.7. ALSA's `plughw` converts stereo to mono by
**averaging**, which halves the live channel against the dead one and costs
about 6 dB — and the loss happens after the capture mixer, so no amount of
gain recovers it. `WSPR_RX_DEVICE = ftx1rx` is an `~/.asoundrc` device using
`route_policy copy`, which takes channel 0 instead.

### Measured receive points

| area | gain | reads | notes |
|---|---|---|---|
| digimodes | **74%** | −31 dBFS | operator, 2026-11-28. `Mic` capture raw 26 of 35 |
| WSPR | **97%** | −31 dBFS | operator, 2026-11-27 |

Both sit inside the −40 to −30 band `render.METER_GOOD_LO/HI` marks.

**Percent and raw steps do not round-trip exactly.** `Mic` capture has 35
steps, so 26 of 35 displays as 74% while the stored setting may read 75.
Both land on step 26 and are the same physical level. A one-count difference
between the state file and the mixer is this, not a bug.

## One codec, two areas

There is **one** capture mixer and **one** playback mixer on **one** codec.
WSPR and the digimodes cannot both hold them, so each area asserts its own
values when the operator arrives in it — `Deck._apply_area_levels`, called
from `_ring` and `_open_wspr`:

```mermaid
flowchart LR
    subgraph cfg["Saved per area"]
        WV["WSPR_TX_LEVEL 9<br/>WSPR_TX_DRIVE 50<br/>WSPR_RX_GAIN"]
        DV["DIGI_TX_DRIVE 32<br/>DIGI_RX_GAIN 74"]
    end
    ENTER{"operator enters<br/>an area"}
    APPLY["_apply_area_levels<br/>writes that area's values"]
    HW["one codec<br/>Speaker + Mic"]
    WV --> ENTER
    DV --> ENTER
    ENTER --> APPLY --> HW
```

    WSPR        WSPR_TX_LEVEL  WSPR_TX_DRIVE  WSPR_RX_GAIN
    digimodes                  DIGI_TX_DRIVE  DIGI_RX_GAIN

**The two areas are fully decoupled, and sharing the hardware control costs
nothing.** Whatever the other area left on `Speaker` or `Mic` is overwritten
on arrival, before anything plays or records. Setting one area's level does
not disturb the other and there is nothing to recheck afterwards.

**Do not reintroduce a "shared with WSPR, recheck it after" warning.** One
lived on the digimode transmit screen, with matching notes on the receive
screen and in `config.py`, and all four were removed on 2026-11-28: they
described the behavior from before `_apply_area_levels` existed, contradicted
the decoupling they were asked to describe, and the transmit one was the only
line that differed between the two otherwise identical calibration screens.

### The levels survive a restart

Not through `cyberdeck.conf` — **nothing writes that file.** Persistence is
the state file, `~/.local/state/cyberdeck.json`, written by `_save_state`
atomically with `fsync` before `os.replace`, because the deck is switched off
by pulling its power.

All five audio keys are in `_REMEMBERED`, both calibration screens call
`_save_state` the moment they change a level, and the load side coerces
through `config.SCHEMA` so an int comes back as an int.
`tests/test_state.py` asserts that every `WSPR_*` and `DIGI_*` key except
the hardware addresses is remembered, so a new level setting cannot be added
without deciding which it is.

Verified on the deck 2026-11-28, read off the codec after a restart:

    Speaker:  Playback 12 [32%] [-25.00dB]
    Mic:      Capture  26 [74%] [14.00dB]

Requires `REMEMBER_STATE = yes` and a writable `STATE_PATH`, which are the
schema defaults. Both are deliberately conf-only.

**The hardware addresses are NOT remembered** — `WSPR_DEVICE`,
`WSPR_RX_DEVICE`, `WSPR_RX_CARD`, `WSPR_RX_CONTROL`, `WSPR_RX_AGC` and
`DIGI_TX_CONTROL`. A state file written when the codec was card 1 kept
pointing a corrected build at card 1 after it became card 2, so the stale
value beat the fixed default and the audio stayed dead. Those belong in the
conf, where a card that moves is a one-line edit.

## Who holds the codec while you calibrate

One capture stream and one playback stream, one client each. Calibrating
means owning what you are measuring, and the two areas need opposite things:

| screen | fldigi | why |
|---|---|---|
| WSPR transmit | **stopped** | the tone is WSPR's own renderer and needs the playback device |
| WSPR receive | **stopped** | a dBFS meter needs a recording |
| digimode transmit | **running** | fldigi's own tune IS the carrier; the deck has no other way to make one |
| digimode receive | **stopped** | a dBFS meter needs a recording |

The screens stop and start fldigi themselves, through `_wspr_take_audio`
and `_wspr_give_audio` — reused rather than copied, because
`_wspr_give_audio` carries the rule that fldigi must not be restarted while
a dying `arecord` still holds the card, or it comes up answering XML-RPC and
deaf.

**All four refuse while a WSPR session is running**, which is the opposite
of what they used to require. A session is a competitor, not an enabler: its
capture window holds the card for 114 s of every 120, so the receive probe
was refused about 95% of the time and read "not listening" with no audio,
while a transmit tone was cut short at 30 s with PTT left asserted and the
window it collided with came out truncated at 46.9 s.

**The WSPR screens silence the codec's AGC; the digimode screens do not.**
That is not an inconsistency — it is the same rule applied twice. Measure in
the configuration the area actually runs in. WSPR silences the AGC for the
length of a session, so its calibration must too; the digimodes run with it
as the station leaves it. Missing this made a WSPR capture read −19.8 dBFS
where it had read −31, because the calibration screen had stopped requiring
a session and nothing was silencing the AGC any more.

### A running WSPR session stops fldigi, and that is not a fault

`cyberdeck-fldigi.service` being `inactive` with
`ConnectionRefusedError` on port 7362 is the **expected** state while WSPR
runs: the session owns the codec and fldigi is stopped to release it.
Starting fldigi during a session takes the capture stream away from WSPR —
confirmed on the deck 2026-11-28, where `/proc/asound/card1/pcm0c/sub0/status`
showed an fldigi child as `owner_pid` and no `arecord` at all.

**Check for a running WSPR session before concluding fldigi is broken**, and
never start it to "recover" without checking.

## What the radio can and cannot tell you

**`PC;` is reliable.** The radio reports its power setting in real watts —
`PC2005;` is 5 W — and `Rigctld.power_control` reads it. Use this for "what
is it set to". It is the only power figure the deck trusts.

**The power meter is NOT a wattmeter, and the deck no longer reads it.** Its
face is logarithmic: 0 to 10 in the first few percent of needle travel, 50
near the middle, 100 at about three quarters, 150 at full scale. What comes
over CAT is the needle's **position**, and hamlib's `RFPOWER_METER_WATTS` is
simply that position multiplied by 100 — a linear reading of a logarithmic
meter. On 2026-11-27 it reported "10.2 W" for what was almost certainly 5 W,
and the operator's own needle could not tell 5 from 10 at that end of the
scale.

`Rigctld.power_meter` and `Rigctld.meter_watts` were therefore **removed**.
The deck does not claim watts it cannot compute, and the calibration screens
say to read the radio's own meters:

> Raise the level until the radio's ALC just engages, then back off one step.
> Confirm the radio's power meter reads the power its control is set to.

**`ALC` over CAT is unusable on this radio.** It returned 1.00 at every drive
level across one five-point sweep and 0.28, 0.28, 0.00 across another a few
minutes earlier. Read the ALC needle on the radio instead.

**`TX_POWER_MAX` must match the configuration**, because it scales every
normalized CAT power reading. The FTX-1 has three maxima: field on battery
**6 W**, field on an external supply **10 W**, SPA-1 Optima **100 W**. The
software cannot discover which is fitted, so the operator sets it on the deck
& rig screen. With it wrong, the dBm a WSPR beacon encodes and uploads to
wsprnet is wrong too.

## Setting a transmit level, in order

Identical in both areas; only which key it writes differs.

1. Radio in **DATA-U** (reports as `PKTUSB`). Not an FM data mode: in FM the
   carrier comes from PTT and no audio level affects power.
2. `USB MOD GAIN` 50, `USB OUT LEVEL` 100, both under mode DATA. Leave them.
3. `TX_POWER_MAX` on the deck & rig screen matching the configuration.
4. No WSPR session running — all four calibration screens refuse during one.
5. Open the transmit calibration screen with `c`, key the carrier with
   Enter, and unkey with Enter again.
6. Raise the level with `+` until the radio's **ALC and compressor needles
   just start to move**, then come back a step. One step is 1 unit. Watch the
   radio's meters, not the deck's number.
7. Confirm the radio's power meter reads what its power control is set to.

For WSPR that lands on `WSPR_TX_LEVEL`, the software stage, with
`WSPR_TX_DRIVE` left at 50% as the coarse setting. For the digimodes it
lands on `DIGI_TX_DRIVE`, the mixer, because there is no software stage.

## Setting a receive level, in order

1. `USB OUT LEVEL` 100, mode DATA.
2. No WSPR session running.
3. Open the receive calibration screen with `m`. On the digimode side the
   meter takes a moment while fldigi lets go of the card.
4. Adjust with `+` and `-`, one unit a step, until the meter reads inside
   **−40 to −30 dBFS**, the marked stretch on the bar.
5. Too loud decodes worse than too quiet.

Both areas show the same meter, the same target and the same keys, and write
to their own key.
