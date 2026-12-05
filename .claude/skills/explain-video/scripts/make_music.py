#!/usr/bin/env python3
"""Tạo nhạc nền gốc (không bản quyền) cho video diễn giải, bằng tổng hợp âm thanh.

    python3 make_music.py -o music.wav --mood history --seconds 128

mood:
  history  trầm, trang nghiêm (Rê thứ): nền dây, trống định âm thưa, piano rời rạc. Hợp phim tư liệu, lịch sử.
  tense    căng, tối (Đô thứ): nền dây thấp, nhịp trống đều, nốt lặp.
  hopeful  sáng, nhẹ (Đô trưởng): nền dây ấm, piano, không trống. Hợp tin vui, khoa học, đời sống.

Nhạc lặp tròn (đầu và cuối nối nhau), lệnh build dùng --music để tự lặp và tự nhỏ đi khi có giọng.
"""
import argparse
import wave

import numpy as np

SR = 48000

NOTE = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6,
        "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}


def hz(name: str) -> float:
    """'D3' -> tần số."""
    n, o = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((NOTE[n] + 12 * (o + 1) - 69) / 12)


# Mỗi hợp âm: danh sách nốt (bass trước). Mỗi hợp âm kéo dài `beat * per_chord` giây.
MOODS = {
    "history": dict(
        bpm=60, per_chord=8, drums="sparse", piano=True, bright=0.55,
        chords=[["D2", "D3", "F3", "A3"], ["Bb1", "Bb2", "D3", "F3"], ["F2", "F3", "A3", "C4"], ["C2", "C3", "E3", "G3"],
                ["D2", "D3", "F3", "A3"], ["G1", "G2", "Bb2", "D3"], ["Bb1", "Bb2", "D3", "F3"], ["A1", "A2", "C#3", "E3"]],
        scale=["D4", "E4", "F4", "A4", "C5", "D5"]),
    "tense": dict(
        bpm=72, per_chord=8, drums="pulse", piano=True, bright=0.4,
        chords=[["C2", "C3", "Eb3", "G3"], ["Ab1", "Ab2", "C3", "Eb3"], ["F1", "F2", "Ab2", "C3"], ["G1", "G2", "B2", "D3"]],
        scale=["C4", "D4", "Eb4", "G4", "Ab4"]),
    "hopeful": dict(
        bpm=76, per_chord=8, drums="none", piano=True, bright=0.7,
        chords=[["C2", "C3", "E3", "G3"], ["A1", "A2", "C3", "E3"], ["F2", "F3", "A3", "C4"], ["G2", "G3", "B3", "D4"]],
        scale=["C5", "D5", "E5", "G5", "A5"]),
}


def saw(f: float, t: np.ndarray, harm: int, phase: float, pm=0.0) -> np.ndarray:
    """Sóng răng cưa giới hạn dải (cộng hoạ âm), tránh răng cưa số. pm: điều chế pha (rung)."""
    out = np.zeros_like(t)
    base = 2 * np.pi * f * t + phase + pm
    for k in range(1, harm + 1):
        if f * k > 9000:
            break
        out += np.sin(base * k) / k
    return out


def lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    X = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / np.sqrt(1 + (fr / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def envelope(n: int, a: float, r: float) -> np.ndarray:
    t = np.arange(n) / SR
    d = n / SR
    return np.sin(np.clip(np.minimum(t / a, (d - t) / r), 0, 1) * np.pi / 2) ** 2


def pad(chords, seg: float, bright: float, rng) -> np.ndarray:
    """Nền dây: mỗi nốt 3 giọng lệch nhẹ, đè chéo giữa các hợp âm."""
    total = int(len(chords) * seg * SR)
    out = np.zeros((2, total))
    ov = 4.0
    for ci, ch in enumerate(chords):
        start = ci * seg - ov / 2
        n = int((seg + ov) * SR)
        t = np.arange(n) / SR
        env = envelope(n, ov + 0.5, ov + 0.5)
        for ni, name in enumerate(ch):
            f = hz(name)
            amp = 0.55 if ni == 0 else 0.32
            for side, det in ((0, -0.07), (1, 0.07)):
                v = np.zeros(n)
                for d in (-1, 0, 1):
                    ff = f * 2 ** ((d * 6 + det * 10) / 1200)
                    vr = 4.8 + rng.random()
                    pm = 0.0025 * ff / vr * np.sin(2 * np.pi * vr * t)
                    v += saw(ff, t, 12, rng.random() * 6.28, pm)
                v = lowpass(v, 700 + 1600 * bright) * env * amp / 3
                i0 = int(start * SR)
                a, b = max(0, i0), min(total, i0 + n)
                out[side, a:b] += v[a - i0:b - i0]
                if i0 < 0:  # phần tràn ra trước 0 thì cuộn về cuối cho vòng lặp liền
                    out[side, total + i0:] += v[:-i0]
                if i0 + n > total:
                    out[side, :i0 + n - total] += v[total - i0:]
    return out


def drone(chords, seg: float) -> np.ndarray:
    total = int(len(chords) * seg * SR)
    t = np.arange(total) / SR
    f = hz(chords[0][0])
    v = 0.35 * np.sin(2 * np.pi * f * t) + 0.12 * np.sin(2 * np.pi * f * 2 * t)
    v *= 0.85 + 0.15 * np.sin(2 * np.pi * t / (seg * 2))
    return np.vstack([v, v])


def timpani(n: int, f0: float, rng) -> np.ndarray:
    t = np.arange(n) / SR
    f = f0 * (1 + 0.5 * np.exp(-t * 30))
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 2.2) + 0.3 * np.sin(ph * 1.5) * np.exp(-t * 4)
    noise = lowpass(rng.standard_normal(n), 400) * np.exp(-t * 18) * 0.6
    return (body + noise) * 0.9


def drums(chords, seg: float, beat: float, style: str, rng) -> np.ndarray:
    total = int(len(chords) * seg * SR)
    out = np.zeros((2, total))
    if style == "none":
        return out
    hits = []
    if style == "sparse":  # một nhịp lớn đầu mỗi 2 hợp âm, một nhịp nhỏ lệch
        for ci in range(0, len(chords), 2):
            hits += [(ci * seg, 1.0), (ci * seg + seg * 1.5, 0.45)]
    else:  # pulse: nhịp đều, nhấn phách 1
        k = 0
        tt = 0.0
        while tt < len(chords) * seg - 0.01:
            hits.append((tt, 0.8 if k % 4 == 0 else 0.35))
            tt += beat
            k += 1
    for at, vel in hits:
        ci = min(int(at // seg), len(chords) - 1)
        f0 = hz(chords[ci][0]) * (2 if hz(chords[ci][0]) < 50 else 1)
        n = int(3.0 * SR)
        v = timpani(n, f0, rng) * vel
        i0 = int(at * SR)
        b = min(total, i0 + n)
        out[0, i0:b] += v[:b - i0] * 0.95
        out[1, i0:b] += v[:b - i0]
        if i0 + n > total:
            out[:, :i0 + n - total] += v[total - i0:]
    return out


def piano(chords, seg: float, beat: float, scale, rng) -> np.ndarray:
    """Vài nốt piano thưa: rơi vào nửa sau vòng lặp để có biến tấu."""
    total = int(len(chords) * seg * SR)
    out = np.zeros((2, total))
    half = len(chords) // 2
    for ci in range(len(chords)):
        if ci < half and ci % 2:  # nửa đầu thưa hơn
            continue
        k = 3 if ci >= half else 2
        picks = rng.choice(len(scale), size=k, replace=False)
        for j, p in enumerate(sorted(picks, reverse=bool(ci % 2))):
            at = ci * seg + (j * 2 + 1) * beat + rng.random() * 0.08
            f = hz(scale[p])
            n = int(4.5 * SR)
            t = np.arange(n) / SR
            v = sum(np.sin(2 * np.pi * f * h * t) * a * np.exp(-t * (1.2 + h * 0.9))
                    for h, a in ((1, 1.0), (2, 0.35), (3, 0.15), (4, 0.06)))
            v *= np.minimum(1, t / 0.004) * 0.22
            pan = 0.35 + 0.3 * rng.random()
            i0 = int(at * SR)
            b = min(total, i0 + n)
            out[0, i0:b] += v[:b - i0] * (1 - pan)
            out[1, i0:b] += v[:b - i0] * pan
            if i0 + n > total:
                out[0, :i0 + n - total] += v[total - i0:] * (1 - pan)
                out[1, :i0 + n - total] += v[total - i0:] * pan
    return out


def reverb(x: np.ndarray, secs: float, mix: float, rng) -> np.ndarray:
    """Hồi âm vòng (circular) để vòng lặp liền mạch."""
    n = x.shape[1]
    ir_n = int(secs * SR)
    out = np.empty_like(x)
    for c in range(2):
        t = np.arange(ir_n) / SR
        ir = rng.standard_normal(ir_n) * np.exp(-t * 6.9 / secs)
        ir = lowpass(ir, 3500)
        ir /= np.sqrt((ir ** 2).sum())
        h = np.zeros(n)
        h[:ir_n] = ir
        wet = np.fft.irfft(np.fft.rfft(x[c]) * np.fft.rfft(h), n)
        out[c] = x[c] * (1 - mix) + wet * mix * 1.6
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-o", "--out", default="music.wav")
    ap.add_argument("--mood", choices=list(MOODS), default="history")
    ap.add_argument("--seconds", type=float, default=0, help="độ dài tối thiểu (lặp vòng hợp âm cho đủ)")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    m = MOODS[a.mood]
    rng = np.random.default_rng(a.seed)
    beat = 60 / m["bpm"]
    seg = beat * m["per_chord"]
    chords = list(m["chords"])
    while len(chords) * seg < a.seconds:
        chords += m["chords"]
    mix = pad(chords, seg, m["bright"], rng) * 0.8 + drone(chords, seg) * 0.5
    mix += drums(chords, seg, beat, m["drums"], rng) * 0.7
    if m["piano"]:
        mix += piano(chords, seg, beat, m["scale"], rng)
    mix = reverb(mix, 3.2, 0.35, rng)
    mix /= np.max(np.abs(mix)) + 1e-9
    mix *= 0.89  # đỉnh khoảng -1 dBFS
    pcm = (mix.T * 32767).astype("<i2")
    with wave.open(a.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"[music] {a.out}: {a.mood}, {len(chords) * seg:.0f}s, {len(chords)} hợp âm")


if __name__ == "__main__":
    main()
