#!/usr/bin/env python3
"""gen_music.py - tạo nhạc nền vui tươi, nhẹ nhàng (ukulele + chuông + bass + shaker).

Nhạc do máy tự tổng hợp nên không vướng bản quyền. Chỉ cần numpy + ffmpeg.

  python3 gen_music.py -o music.wav --seconds 15 --bpm 120 --seed 3
  python3 gen_music.py -o music.mp3 --mood chill     # chậm, êm hơn
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def chord_notes(root: str, minor: bool, octave: int = 4) -> list[int]:
    r = 12 * (octave + 1) + NOTE[root]
    third = 3 if minor else 4
    return [r, r + third, r + 7, r + 12]


def pluck(freq: float, dur: float, bright: float = 0.5, rng=None) -> np.ndarray:
    """Karplus-Strong: tiếng gảy dây kiểu ukulele."""
    rng = rng or np.random.default_rng()
    n = int(SR * dur)
    period = max(2, int(SR / freq))
    buf = rng.uniform(-1, 1, period)
    # làm mềm tiếng gảy
    for _ in range(2):
        buf = 0.5 * (buf + np.roll(buf, 1))
    out = np.empty(n)
    decay = 0.996 - (1 - bright) * 0.004
    idx = 0
    for i in range(n):
        out[i] = buf[idx]
        nxt = (idx + 1) % period
        buf[idx] = decay * 0.5 * (buf[idx] + buf[nxt])
        idx = nxt
    env = np.minimum(1, np.arange(n) / (SR * 0.003))
    return out * env


def bell(freq: float, dur: float) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    tone = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * freq * 2.76 * t) * np.exp(-t * 9)
            + 0.15 * np.sin(2 * np.pi * freq * 5.4 * t) * np.exp(-t * 14))
    return tone * np.exp(-t * 3.2) * np.minimum(1, t / 0.002)


def bass(freq: float, dur: float) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    tone = np.sin(2 * np.pi * freq * t) + 0.2 * np.sin(2 * np.pi * freq * 2 * t)
    return tone * np.exp(-t * 2.2) * np.minimum(1, t / 0.01)


def shaker(dur: float, rng) -> np.ndarray:
    n = int(SR * dur)
    noise = rng.uniform(-1, 1, n)
    noise = np.diff(noise, prepend=0)  # lọc cao: tiếng xào xạc
    t = np.arange(n) / SR
    return noise * np.exp(-t * 45)


def kick(dur: float = 0.25) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    f = 50 + 70 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14)


def add(track: np.ndarray, sig: np.ndarray, at: float, gain: float, pan: float = 0.0) -> None:
    i = int(at * SR)
    if i >= track.shape[0]:
        return
    sig = sig[: track.shape[0] - i]
    l, r = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    track[i:i + len(sig), 0] += sig * gain * l
    track[i:i + len(sig), 1] += sig * gain * r


def reverb(x: np.ndarray, rng, amount: float = 0.18, length: float = 1.4) -> np.ndarray:
    n = int(SR * length)
    t = np.arange(n) / SR
    out = x.copy()
    for ch in range(2):
        ir = rng.normal(0, 1, n) * np.exp(-t * 4.5)
        ir[: int(SR * 0.02)] = 0
        ir /= np.sqrt((ir ** 2).sum())
        wet = np.fft.irfft(np.fft.rfft(x[:, ch], len(x) + n) * np.fft.rfft(ir, len(x) + n))[: len(x)]
        out[:, ch] = x[:, ch] + amount * wet
    return out


def make(seconds: float, bpm: float, seed: int, mood: str) -> np.ndarray:
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    bar = 4 * beat
    total = seconds + 2.0
    track = np.zeros((int(SR * total), 2))
    progs = [
        [("C", False), ("G", False), ("A", True), ("F", False)],
        [("F", False), ("G", False), ("E", True), ("A", True)],
        [("C", False), ("A", True), ("F", False), ("G", False)],
        [("D", False), ("A", False), ("B", True), ("G", False)],
    ]
    prog = progs[seed % len(progs)]
    # nhịp gảy: (vị trí trong ô nhịp theo phách, chiều gảy xuống=True)
    strum = [(0, True), (1, True), (1.5, False), (2.5, False), (3, True), (3.5, False)]
    if mood == "chill":
        strum = [(0, True), (2, True), (2.5, False)]
    scale = [0, 2, 4, 7, 9]  # ngũ cung trưởng: luôn nghe vui, không chỏi
    nbars = int(np.ceil(total / bar))
    for b in range(nbars):
        root, minor = prog[b % len(prog)]
        notes = chord_notes(root, minor, 4)
        t0 = b * bar
        # ukulele
        for pos, down in strum:
            order = notes if down else notes[::-1]
            for k, m in enumerate(order):
                add(track, pluck(hz(m), beat * 2.2, 0.6, rng), t0 + pos * beat + k * 0.012,
                    0.16 if down else 0.11, pan=-0.25)
        # bass
        r = 12 * 3 + NOTE[root]
        for pos in ([0, 2] if mood != "chill" else [0]):
            add(track, bass(hz(r), beat * 1.8), t0 + pos * beat, 0.2)
        if mood != "chill":
            for pos in (0, 2):
                add(track, kick(), t0 + pos * beat, 0.2)
            for e in range(8):
                add(track, shaker(0.12, rng), t0 + e * beat / 2, 0.05 if e % 2 else 0.035, pan=0.4)
        # giai điệu chuông (từ ô nhịp 2), nhảy bậc nhỏ trong thang ngũ cung
        if b >= 1:
            base = 12 * 6 + NOTE[prog[0][0]]
            step = rng.integers(0, len(scale))
            for pos in ([0, 1, 1.5, 3] if b % 2 else [0, 2, 2.5]):
                step = int(np.clip(step + rng.integers(-1, 2), 0, len(scale) - 1))
                add(track, bell(hz(base + scale[step]), beat * 2), t0 + pos * beat, 0.09, pan=0.3)
    track = reverb(track, rng)
    track = track[: int(SR * seconds)]
    # fade vào/ra
    n = len(track)
    fi, fo = int(SR * 0.15), int(SR * min(1.5, seconds / 4))
    track[:fi] *= np.linspace(0, 1, fi)[:, None]
    track[n - fo:] *= np.linspace(1, 0, fo)[:, None]
    track /= np.max(np.abs(track)) + 1e-9
    return track * 0.89


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default="music.wav")
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--bpm", type=float, default=120)
    ap.add_argument("--seed", type=int, default=1, help="đổi số để có giai điệu/hợp âm khác")
    ap.add_argument("--mood", choices=["vui", "chill"], default="vui")
    a = ap.parse_args()
    audio = make(a.seconds, a.bpm, a.seed, a.mood)
    out = Path(a.out)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        with wave.open(tmp.name, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((audio * 32767).astype("<i2").tobytes())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp.name, str(out)], check=True)
    print(f"[gen_music] {out} ({a.seconds:.1f}s, {a.bpm:.0f} BPM, mood={a.mood}, seed={a.seed})")


if __name__ == "__main__":
    main()
