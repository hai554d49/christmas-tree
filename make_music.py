"""Tạo music.wav: Jingle Bells (phạm vi công cộng), mỗi nốt là một tiếng "siuuu" tổng hợp.

Giọng được tổng hợp hoàn toàn bằng code, không dùng bản ghi âm nào.
Chạy: python make_music.py music.wav && ffmpeg -i music.wav -b:a 160k music.mp3
"""
import sys
import wave

import numpy as np

SR, BEAT = 44100, 60 / 185
rng = np.random.default_rng(7)
SEMI = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)

VERSE = """G3 E4 D4 C4 G3:3 G3:.5 G3:.5 G3 E4 D4 C4 A3:4 A3 F4 E4 D4 B3:4 G4 G4 F4 D4 E4:4
G3 E4 D4 C4 G3:4 G3 E4 D4 C4 A3:3 A3 A3 F4 E4 D4 G4 G4 G4 G4 A4 G4 F4 D4 C4:2 G4:2"""
CHORUS_A = "E4 E4 E4:2 E4 E4 E4:2 E4 G4 C4:1.5 D4:.5 E4:4 F4 F4 F4:1.5 F4:.5 F4 E4 E4 E4:.5 E4:.5"
CHORUS = CHORUS_A + " E4 D4 D4 E4 D4:2 G4:2 " + CHORUS_A + " G4 G4 F4 D4 C4:4"
CHORDS = "C C C F F G G C C C C F F G G C".split() + "C C C C F C D G C C C C F C G C".split()


def freq(name):
    return 440 * 2 ** ((SEMI[name[0]] + 12 * (int(name[1]) + 1) - 69) / 12)


def band(x, lo, hi):
    X, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / SR)
    X *= np.exp(-np.clip(lo - f, 0, None) / 400) * np.exp(-np.clip(f - hi, 0, None) / 900)
    return np.fft.irfft(X, len(x))


def siu(f0, dur, voices=3, fall=0.0):
    """Một tiếng "siu": trả về (sóng âm, số mẫu phụ âm 's' nằm trước phách)."""
    ns = int(SR * min(0.10, 0.05 + 0.12 * dur))
    n = int(SR * dur)
    t = np.arange(n) / SR
    # 'i' trượt sang 'u'
    g = np.clip((t / dur - 0.12) / 0.38, 0, 1)
    g = g * g * (3 - 2 * g)
    formants = [(300 + 40 * g, 90, 1.0), (2250 - 1450 * g, 130, 0.75 - 0.15 * g), (3000 - 650 * g, 220, 0.40 - 0.28 * g)]
    out = np.zeros(n)
    for v in range(voices):
        cents = 0 if v == 0 else rng.uniform(-14, 14)
        vib = 0.012 * np.clip((t - 0.18) / 0.25, 0, 1) * np.sin(2 * np.pi * 5.6 * t + v)
        scoop = -0.10 * np.exp(-t / 0.025)                         # hất giọng lên đầu nốt
        f = f0 * 2 ** (cents / 1200) * (1 + vib + scoop) * 2 ** (-fall * np.clip(t / dur - 0.35, 0, 1) / 0.65)
        ph = 2 * np.pi * np.cumsum(f) / SR + rng.uniform(0, 6)
        for k in range(1, int(5000 / f0) + 1):
            h = k * f
            env = 0.03 + sum(a / (1 + ((h - c) / (b * 1.3)) ** 2) for c, b, a in formants)
            out += env * k ** -0.55 * np.sin(k * ph) * (1.0 if v == 0 else 0.45)
    out += 0.05 * band(rng.normal(0, 1, n), 1200, 3500) * np.abs(out).mean() * 4
    out = np.tanh(1.3 * out / np.abs(out).max())                   # hơi gằn như đang hét
    out *= np.minimum(1, t / 0.012) * np.minimum(1, (dur - t) / min(0.06, dur / 3))
    s = band(rng.normal(0, 1, ns + int(0.02 * SR)), 5000, 9000)
    s *= np.sin(np.pi * np.linspace(0, 1, len(s)) ** 0.8) ** 0.7
    wav = np.zeros(ns + n)
    wav[:len(s)] += 0.30 * s / np.abs(s).max()
    wav[ns:] += out
    return wav, ns


def put(mix, start, x, gain, lead=0):
    i = int(start * SR) - lead
    j = max(i, 0)
    x = x[j - i:][:len(mix) - j]
    mix[j:j + len(x)] += gain * x


def main():
    notes = [(w.split(":")[0], float((w.split(":") + ["1"])[1])) for w in (VERSE + " " + CHORUS).split()]
    beats = sum(b for _, b in notes)
    assert beats == 128 == 4 * len(CHORDS), beats
    t0, end = 0.4, 0.4 + beats * BEAT
    voice, back = np.zeros(int((end + 3.6) * SR)), np.zeros(int((end + 3.6) * SR))
    pos = t0
    for name, b in notes:
        x, lead = siu(freq(name), b * BEAT * 0.93)
        put(voice, pos, x, 0.55, lead)
        pos += b * BEAT
    # tiếng SIUUUU cuối cùng của cả đám đông
    for f, d, g in ((262, 0, .5), (330, .02, .3), (392, .03, .3), (196, .01, .3), (523, .04, .15)):
        x, lead = siu(f, 2.4, 4, fall=0.5)
        put(voice, end + 0.35 + d, x, g, lead)
    # đệm nhỏ: chuông xe trượt tuyết và bass
    for i in range(int(beats)):
        n = int(0.13 * SR)
        t = np.arange(n) / SR
        bell = sum(np.sin(2 * np.pi * f * t) for f in (5200, 6370, 7810, 9130)) * np.exp(-t / 0.03)
        put(back, t0 + i * BEAT, bell, 0.022 if i % 2 else 0.012)
        if i % 2 == 0:
            f = freq(CHORDS[i // 4] + "2") * (1.5 if i % 4 else 1)
            n = int(1.8 * BEAT * SR)
            t = np.arange(n) / SR
            put(back, t0 + i * BEAT, np.sin(2 * np.pi * f * t + .6 * np.sin(4 * np.pi * f * t)) * np.exp(-t / .22)
                * np.minimum(1, t / .005) * np.minimum(1, (n / SR - t) / .02), 0.24)
    # vang nhẹ như trong sân vận động
    ir_t = np.arange(int(1.1 * SR)) / SR
    chans = []
    for _ in range(2):
        ir = band(rng.normal(0, 1, len(ir_t)), 200, 4000) * np.exp(-ir_t / 0.25)
        ir /= np.sqrt((ir ** 2).sum())
        m = 1 << int(np.ceil(np.log2(len(voice) + len(ir))))
        wet = np.fft.irfft(np.fft.rfft(voice, m) * np.fft.rfft(ir, m), m)[:len(voice)]
        chans.append(voice + 0.16 * wet + back)
    y = np.stack(chans, 1)
    y *= 0.89 / np.abs(y).max()
    y[-int(.3 * SR):] *= np.linspace(1, 0, int(.3 * SR))[:, None]
    with wave.open(sys.argv[1] if len(sys.argv) > 1 else "music.wav", "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((y * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    main()
