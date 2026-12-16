"""Dominant audio tone per second of a WAV file, for the receive-audio tests.

    python analyze_audio.py recording.wav [--expect 1000:0-14,1500:16-29]

Prints, for each second, the strongest frequency between 300 and 3000 Hz and
how far it stands above the median of that band (dB). With --expect, checks
that each listed second range is dominated by the given tone within 25 Hz,
and reports PASS or FAIL. Runs in Termux (pkg install python-numpy) or on
the laptop.
"""
from __future__ import annotations

import argparse
import sys
import wave

import numpy as np

FMIN, FMAX, TOL_HZ, MIN_DB = 300.0, 3000.0, 25.0, 10.0


def read_wav(path: str) -> tuple[np.ndarray, int]:
    with wave.open(path) as w:
        rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != 2:
        raise SystemExit("expected 16-bit WAV (ffmpeg ... -c:a pcm_s16le)")
    x = np.frombuffer(raw, "<i2").astype(float)
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x / 32768.0, rate


def per_second(x: np.ndarray, rate: int) -> list[tuple[int, float, float]]:
    """[(second, dominant Hz, dB above the band median)] for each whole second."""
    out = []
    win = np.hanning(rate)
    f = np.fft.rfftfreq(rate, 1 / rate)
    band = (f >= FMIN) & (f <= FMAX)
    for s in range(len(x) // rate):
        seg = x[s * rate:(s + 1) * rate]
        p = np.abs(np.fft.rfft((seg - seg.mean()) * win)) ** 2
        pb = p[band]
        k = int(np.argmax(pb))
        db = 10 * np.log10(pb[k] / (np.median(pb) + 1e-30) + 1e-30)
        out.append((s, float(f[band][k]), float(db)))
    return out


def parse_expect(spec: str) -> list[tuple[float, int, int]]:
    out = []
    for part in spec.split(","):
        hz, span = part.split(":")
        a, b = span.split("-")
        out.append((float(hz), int(a), int(b)))
    return out


def check(rows, expect) -> list[str]:
    """Failures: seconds inside an expected range not dominated by its tone."""
    bad = []
    by_s = {s: (hz, db) for s, hz, db in rows}
    for hz, a, b in expect:
        for s in range(a, b + 1):
            if s not in by_s:
                bad.append(f"second {s}: missing (recording shorter than expected)")
                continue
            got, db = by_s[s]
            if abs(got - hz) > TOL_HZ or db < MIN_DB:
                bad.append(f"second {s}: {got:.0f} Hz at {db:.1f} dB, wanted {hz:.0f} Hz")
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--expect", help="e.g. 1000:2-13,1500:17-28")
    ap.add_argument("--quiet", action="store_true", help="summary only")
    a = ap.parse_args(argv)
    x, rate = read_wav(a.wav)
    rows = per_second(x, rate)
    if not a.quiet:
        for s, hz, db in rows:
            print(f"{s:4d} s  {hz:7.1f} Hz  {db:5.1f} dB")
    print(f"{len(rows)} s analyzed at {rate} Hz")
    if a.expect:
        bad = check(rows, parse_expect(a.expect))
        for line in bad[:20]:
            print("  " + line)
        print("PASS" if not bad else f"FAIL: {len(bad)} second(s) off")
        return 0 if not bad else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
