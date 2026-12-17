# Android: an alternative host for the deck

**Status, 2026-12-17: an idea and a feasibility test, half run. Nothing is
built, and nothing here runs on the deck.** The no-radio half ran on a
Pixel 9 Pro XL (Android 17): Step 0a over adb, Step 0 in Play Store Termux,
and Q5, which failed on clock drift with a known fix (design.md 4.5). The
radio half, Q1 to Q4, Q6 and Q7, is next; `feasibility_test.md` "Where it
stands" has the exact place to resume.

The question is whether an Android phone or tablet, cabled to the FTX-1,
could do what the Raspberry Pi 3A+ does today. This folder holds the design
thinking and a test that answers the one question everything else depends
on: can an unprivileged Android app reach all three of the radio's USB
devices (CAT, audio in, audio out) at the same time?

| File | What it is |
|---|---|
| [`design.md`](design.md) | What the port involves: what carries over, what is replaced, the three routes and which one is worth taking, the safety problem, open questions |
| [`feasibility_test.md`](feasibility_test.md) | The test procedure, run on a phone in Termux: seven questions, commands, expected output, a results table to fill in |
| [`feasibility/`](feasibility/) | The scripts the test runs. `test_feasibility.py` checks the encodings and audio analysis off hardware; `test_tx_probe.py` drives the transmit script's refusal, unkey and restore paths against a fake radio |
| [`port/check_pure_modules.py`](port/check_pure_modules.py) | Imports the deck's pure-logic and rendering modules from `src/` with the console modules blocked, to check design.md section 2. Reads `src/`, changes nothing |

## Kept apart from the working deployments

The Pi and laptop deployments work, and nothing in this folder can change
that:

- **The deck image copies only `src/`** (and `tools/configure_fldigi.py`)
  in `tools/build_deck_image.sh`; `android/` never reaches the Pi.
- **`tools/run_tests.sh` runs `tests/test_*.py` only.** The feasibility
  checks live in `android/feasibility/test_feasibility.py` and run on their
  own.
- **No file outside `android/` was changed** to add this, apart from one
  row in the `AGENTS.md` "Start here" table pointing here.
- **The scripts import nothing from `src/`.** If a port goes ahead, the
  rule in `design.md` section 8 applies: Android code consumes the deck's
  pure-logic modules as they are, and any change to `src/` made for
  Android has to stand on its own merits for the deck and pass the deck's
  tests.
