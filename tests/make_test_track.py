"""Synthesize a test 'track': silence, speech-like, groove, breakdown, build, drop, silence."""
import sys, wave
import numpy as np
SR = 44100
rng = np.random.default_rng(1)

def kick(n):
    t = np.arange(n) / SR
    f = 50 + 120 * np.exp(-t * 35)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)

def hat(n):
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    x = np.diff(x, prepend=0)
    return x * np.exp(-t * 60) * 0.15

def snare(n):
    t = np.arange(n) / SR
    return (rng.standard_normal(n) * 0.5 + np.sin(2*np.pi*190*t)) * np.exp(-t * 18) * 0.35

def pad(sec, freqs=(220, 277, 330), amp=0.12):
    t = np.arange(int(sec * SR)) / SR
    return sum(np.sin(2 * np.pi * f * t + i) for i, f in enumerate(freqs)) * amp / len(freqs)

def groove(sec, bpm=124, kick_amp=0.9, hats=True, bass=True):
    n = int(sec * SR); out = np.zeros(n); beat = 60 / bpm
    for i in range(int(sec / beat)):
        s = int(i * beat * SR)
        k = kick(int(0.3 * SR)); out[s:s + len(k)] += k[:max(0, n - s)] * kick_amp
        if hats:
            h0 = s + int(beat / 2 * SR); h = hat(int(0.08 * SR)); out[h0:h0 + len(h)] += h[:max(0, n - h0)]
        if i % 2 == 1:
            sn = snare(int(0.2 * SR)); out[s:s + len(sn)] += sn[:max(0, n - s)] * 0.8
    if bass:
        t = np.arange(n) / SR
        out += np.sin(2 * np.pi * 55 * t) * 0.15 * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * t / beat * 2)))
    return out + pad(sec, amp=0.06)

def speech(sec):
    n = int(sec * SR); t = np.arange(n) / SR
    x = rng.standard_normal(n)
    # crude formant-ish band noise with syllable envelope
    X = np.fft.rfft(x); f = np.fft.rfftfreq(n, 1 / SR)
    X[(f < 300) | (f > 3000)] = 0
    x = np.fft.irfft(X, n)
    env = np.clip(np.sin(2 * np.pi * 4 * t + np.sin(t * 3)), 0, 1)
    return x / np.abs(x).max() * env * 0.25

def build(sec, bpm=124):
    n = int(sec * SR); out = np.zeros(n); beat = 60 / bpm; t = np.arange(n) / SR
    # snare roll accelerating, riser noise rising
    pos = 0.0; step = beat
    while pos < sec:
        s = int(pos * SR); sn = snare(int(0.1 * SR)); out[s:s+len(sn)] += sn[:max(0, n-s)] * (0.3 + 0.7 * pos / sec)
        pos += step
        if pos > sec * 0.5: step = beat / 2
        if pos > sec * 0.75: step = beat / 4
    noise = np.diff(rng.standard_normal(n), prepend=0)
    out += noise * (t / sec) ** 2 * 0.25
    return out + pad(sec, amp=0.08)


def build_parts():
    return [
        ("silence", np.zeros(int(3 * SR))),
        ("speech", speech(6)),
        ("groove", groove(20)),
        ("breakdown", pad(8, amp=0.18)),
        ("build", build(10)),
        ("drop", groove(16, kick_amp=1.0) * 1.1),
        ("silence", np.zeros(int(4 * SR))),
    ]


def build_track():
    parts = build_parts()
    audio = np.concatenate([p for _, p in parts])
    return audio / np.abs(audio).max() * 0.8, parts


def write_wav(path, audio, sr=SR):
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


if __name__ == "__main__":
    audio, parts = build_track()
    t = 0
    for name, p in parts:
        print(f"{t:6.1f}s  {name}"); t += len(p) / SR
    write_wav(sys.argv[1], audio)
