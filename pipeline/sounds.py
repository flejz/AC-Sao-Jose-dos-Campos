"""Engine sounds of the traffic, computed from scratch: seamless two-second loops. Usage: python pipeline/sounds.py OUT_DIR"""
import sys, wave
from pathlib import Path

import numpy as np

RATE, LONG = 44100, 2


def loop(fire, harmonics, rough, hiss, cut, seed):
    """An engine as the pulse train of its firing, slightly uneven, plus filtered noise. Everything fits the loop a whole number of times."""
    r = np.random.default_rng(seed); n = RATE * LONG; t = np.arange(n) / RATE; base = 1 / LONG; out = np.zeros(n)
    wobble = sum(r.normal() * np.sin(2 * np.pi * k * base * t + r.uniform(0, 6.3)) / k for k in range(1, 9)) * rough
    for h in range(1, harmonics * 4 + 1):  # quarter orders too: cylinders are never equal
        out += h ** -1.1 * (4.0 if h % 4 == 0 else r.uniform(.3, .9)) * np.sin(2 * np.pi * (h * fire / 4) * t + h * wobble + r.uniform(0, 6.3))
    f = np.fft.rfftfreq(n, 1 / RATE); noise = np.fft.irfft(np.exp(2j * np.pi * r.random(len(f))) / (1 + (f / cut) ** 2), n); out = out / np.abs(out).max() + noise / np.abs(noise).max() * hiss
    return out / np.abs(out).max() * .8


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    for name, a in {"car": loop(56, 14, .25, .55, 900, 1), "bus": loop(48, 22, .5, .8, 1500, 2)}.items():
        jump = abs(a[0] - a[-1]); assert jump < np.abs(np.diff(a)).max() * 1.01, "the loop clicks"
        with wave.open(str(out / f"{name}.wav"), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes((a * 32767).astype("<i2").tobytes())
