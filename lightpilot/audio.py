"""Real-time music analysis: level, kick onsets, tempo, beat phase and section cues.

Designed to run on a laptop or a small Linux board: numpy only, ~86 analysis frames
per second at 44.1 kHz with a 512-sample hop. Ableton Link (Serato, rekordbox, or CDJs
bridged through Beat Link Trigger) can override tempo and beat phase when present.
"""
from __future__ import annotations

import collections
import math
import threading
import time

import numpy as np

SR = 44100
HOP = 512
WIN = 1024
FPS = SR / HOP


class Analyzer:
    def __init__(self, sr: int = SR):
        self.sr = sr
        self.fps = sr / HOP
        self.lock = threading.Lock()
        self.win = np.hanning(WIN).astype(np.float32)
        self.buf = np.zeros(WIN, np.float32)
        freqs = np.fft.rfftfreq(WIN, 1 / sr)
        self.b_low = (freqs >= 35) & (freqs < 150)
        self.b_mid = (freqs >= 150) & (freqs < 2000)
        self.b_high = (freqs >= 2000) & (freqs < 11000)
        self.prev_low = None
        self.prev_all = None
        self.t = 0.0                       # analysis clock (seconds of audio processed)
        n_env = int(self.fps * 8)
        self.onset_env = collections.deque([0.0] * n_env, maxlen=n_env)
        self.flux_hist = collections.deque([0.0] * int(self.fps * 1.5), maxlen=int(self.fps * 1.5))
        self.kicks = collections.deque(maxlen=64)
        self.last_kick = -10.0
        self.kick_ref = 0.0
        self.held_bpm, self.held_at = None, -999.0
        # loudness tracking
        self.ref = 1e-3                    # slow peak follower for auto-gain
        self.level = 0.0                   # 0..1 normalised loudness
        self.e_short = 0.0
        self.e_long = 0.0
        self.high_short = 0.0
        self.high_long = 0.0
        self.low_short = 0.0
        self.low_long = 0.0
        self.silent_since = -10.0
        self.rms_db = -120.0
        # tempo / beat tracking
        self.bpm = 120.0
        self.bpm_conf = 0.0
        self.period = 0.5
        self.next_beat = 0.5
        self.beat_count = 0
        self.last_tempo_calc = 0.0
        self.beat_events = collections.deque(maxlen=32)
        self.link = None                   # optional LinkClock
        self.gain = 1.0                    # user input gain
        self.bpm_hint = None               # the playing track's BPM from Serato, when known
        self.gate_db = -52.0               # below this the room counts as silent (raise it in a noisy room)
        self.pending = np.zeros(0, np.float32)
        # input auto-gain: brings a quiet feed (a far-off mic, a low line level) up to a steady working
        # level so kick detection behaves the same everywhere. Never boosts silence or room noise.
        self.auto_gain = True
        self.agc = 1.0
        self.agc_ref = 0.0                 # slow RMS of the music before auto-gain
        self.lock_hits = collections.deque(maxlen=16)   # kicks that landed on the beat grid (1) or not (0)
        # energy and mood (for automatic vibe when Serato isn't telling us the song)
        self.energy = 0.0
        self.mood = "party"
        self.mood_cand, self.mood_since = "party", 0.0

    # ---------------------------------------------------------------- feed
    def feed(self, samples: np.ndarray):
        """Feed mono float32 samples of any length."""
        samples = np.nan_to_num(samples.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
        g = self.gain * (self.agc if self.auto_gain else 1.0)
        self._g_applied = self.agc if self.auto_gain else 1.0
        samples = np.concatenate([self.pending, np.clip(samples * g, -4.0, 4.0)])
        n = (len(samples) // HOP) * HOP
        for i in range(0, n, HOP):
            self._frame(samples[i:i + HOP])
        self.pending = samples[n:]

    def _frame(self, hop: np.ndarray):
        self.buf = np.concatenate([self.buf[HOP:], hop])
        self.t += HOP / self.sr
        spec = np.abs(np.fft.rfft(self.buf * self.win))
        power = spec ** 2
        rms = float(np.sqrt(np.mean(hop ** 2)) + 1e-9)
        applied = getattr(self, "_g_applied", 1.0)
        raw = rms / applied                                   # level before auto-gain (after the Gain knob)
        self.rms_db = 20 * math.log10(raw + 1e-9)             # the silence gate judges the real level
        if self.auto_gain and self.rms_db > self.gate_db + 6:
            self.agc_ref += (raw - self.agc_ref) * (1 / (self.fps * 4))
            if self.agc_ref > 1e-5:
                want = max(0.5, min(16.0, 0.12 / self.agc_ref))   # aim for about -18 dBFS of music
                self.agc += (want - self.agc) * (1 / (self.fps * 3))
        low = float(power[self.b_low].sum())
        mid = float(power[self.b_mid].sum())
        high = float(power[self.b_high].sum())

        # auto-gain: follow loud passages quickly, release slowly (~20 s)
        if rms > self.ref:
            self.ref += (rms - self.ref) * 0.05
        else:
            self.ref += (rms - self.ref) * (1 / (self.fps * 20))
        self.ref = max(self.ref, 1e-4)
        lvl = min(1.0, rms / (self.ref * 1.1))
        a_s, a_l = 1 / (self.fps * 0.4), 1 / (self.fps * 8)
        self.level = lvl
        self.e_short += (lvl - self.e_short) * a_s
        self.e_long += (lvl - self.e_long) * a_l
        hn, ln = high / (power.sum() + 1e-12), low / (power.sum() + 1e-12)
        self.high_short += (hn - self.high_short) * a_s
        self.high_long += (hn - self.high_long) * a_l
        self.low_short += (ln - self.low_short) * a_s
        self.low_long += (ln - self.low_long) * a_l

        # silence: very quiet in absolute terms
        if self.rms_db > self.gate_db:
            self.silent_since = self.t

        # onset strength: log-spectral flux, kick band weighted
        logspec = np.log1p(spec * 100)
        if self.prev_low is None:
            self.prev_low, self.prev_all = logspec[self.b_low], logspec
        flux_low = float(np.maximum(0, logspec[self.b_low] - self.prev_low).sum())
        flux_all = float(np.maximum(0, logspec - self.prev_all).mean())
        self.prev_low, self.prev_all = logspec[self.b_low], logspec
        onset = flux_low + 4 * flux_all
        self.onset_env.append(onset)

        # kick detection: adaptive flux threshold + the hit must be sub-heavy
        hist = np.fromiter(self.flux_hist, float)
        med = float(np.median(hist))
        thr = med + 3.0 * float(np.median(np.abs(hist - med))) + 0.5
        self.flux_hist.append(flux_low)
        self.low_peak = max(low, getattr(self, "low_peak", 1e-9) * (1 - 1 / (self.fps * 4)))
        # remember how big the real kicks were, fading over about a minute, so a snare roll in a
        # kickless build (some low end, but far less than the kick had) isn't taken for the kick
        self.kick_ref *= 1 - 1 / (self.fps * 60)
        sub_heavy = (low > 0.2 * self.low_peak and low > 0.3 * mid
                     and low > 0.12 * self.kick_ref and (low > 0.6 * mid or low > 0.35 * self.kick_ref))
        if flux_low > thr and sub_heavy and (self.t - self.last_kick) > 0.25 and self.rms_db > self.gate_db + 2:
            self.last_kick = self.t
            self.kicks.append(self.t)
            self.kick_ref = max(low, self.kick_ref * 0.9 + low * 0.1)
            self._phase_correct(self.t)

        if self.t - self.last_tempo_calc > 1.0:
            self.last_tempo_calc = self.t
            self._estimate_tempo()

        self._advance_beats()
        if int(self.t * self.fps) % 8 == 0:
            self._update_mood()

    def _update_mood(self):
        """Energy 0..1 from kick density, brightness and tempo, and a mood (calm / party / peak)
        that has to hold for 16 s before it counts, so one breakdown doesn't flip the vibe."""
        if self.t - self.silent_since > 2:
            return
        recent = [k for k in self.kicks if self.t - k < 8]
        beats = max(1.0, 8 * self.tempo() / 60)
        density = min(1.0, len(recent) / beats)
        bright = min(1.0, self.high_short / 0.12)
        tempo = min(1.0, max(0.0, (self.tempo() - 70) / 70))
        loud = min(1.0, self.e_short / max(0.2, self.e_long))
        e = 0.4 * density + 0.2 * bright + 0.25 * tempo + 0.15 * loud
        self.energy += (e - self.energy) * 0.05
        if self.energy < 0.38 or density < 0.25:
            cand = "calm"
        elif self.energy > 0.68 and self.tempo() >= 118:
            cand = "peak"
        else:
            cand = "party"
        if cand != self.mood_cand:
            self.mood_cand, self.mood_since = cand, self.t
        elif cand != self.mood and self.t - self.mood_since > 16:
            self.mood = cand

    def kick_lock(self) -> float:
        """How well the kicks sit on the beat grid lately (0..1). 0 with no kick drum."""
        if not self.kick_present() or len(self.lock_hits) < 4:
            return 0.0
        return sum(self.lock_hits) / len(self.lock_hits)

    # ---------------------------------------------------------------- tempo
    def _estimate_tempo(self):
        env = np.fromiter(self.onset_env, float)
        if env.std() < 1e-6:
            self.bpm_conf *= 0.8
            return
        env = env - env.mean()
        ac = np.correlate(env, env, mode="full")[len(env) - 1:]
        ac /= ac[0] + 1e-9
        lags = np.arange(len(ac))
        bpms = 60 * self.fps / np.maximum(lags, 1)
        valid = (bpms >= 70) & (bpms <= 185)
        # prefer dance tempos (log-gaussian around 122 BPM)
        weight = np.exp(-0.5 * (np.log2(bpms / 122) / 0.6) ** 2)
        score = np.where(valid, ac * weight, -1)
        lag = int(np.argmax(score))
        if score[lag] <= 0:
            return
        # parabolic refinement
        if 1 <= lag < len(ac) - 1:
            y0, y1, y2 = ac[lag - 1], ac[lag], ac[lag + 1]
            denom = y0 - 2 * y1 + y2
            shift = 0.5 * (y0 - y2) / denom if denom != 0 else 0
        else:
            shift = 0
        bpm = 60 * self.fps / (lag + shift)
        conf = float(ac[lag])
        # octave check: hats, snares or a busy bass line can make a slow groove look twice
        # as fast. If the detected kick drums land every two of those "beats", halve it.
        if bpm > 135:
            recent = [k for k in self.kicks if self.t - k < 8]
            if len(recent) >= 5:
                gaps = np.diff(recent)
                beat = 60 / bpm
                on_two = np.mean(np.abs(gaps / (2 * beat) - 1) < 0.12)
                on_one = np.mean(np.abs(gaps / beat - 1) < 0.12)
                if on_two > 0.7 and on_one < 0.2:
                    bpm /= 2
        # Serato knows the track's BPM: fix half/double-time errors against it, and trust it when
        # the audio is ambiguous (breakdowns, intros)
        hint = self.bpm_hint
        if hint and 50 <= hint <= 220:
            cands = [bpm * f for f in (0.5, 2 / 3, 1.0, 1.5, 2.0)]
            near = min(cands, key=lambda b: abs(b - hint))
            if abs(near - hint) / hint < 0.05:
                bpm = near
            elif conf < 0.4:
                bpm, conf = hint, max(conf, 0.3)
        # hold the tempo through breakdowns: with no kick drum the estimate wanders (pads, risers,
        # snare rolls), and the beat count has to survive the breakdown to land the drop
        if self.kick_present() and self.bpm_conf > 0.2:
            self.held_bpm, self.held_at = self.bpm, self.t
        elif self.held_bpm and not self.kick_present() and self.t - self.held_at < 90:
            if abs(bpm - self.held_bpm) / self.held_bpm > 0.02:
                return
        if abs(bpm - self.bpm) / self.bpm < 0.04:
            self.bpm += (bpm - self.bpm) * 0.3
        elif conf > 0.25:
            self.bpm = bpm
        self.bpm_conf = conf
        self.period = 60 / self.bpm

    def _phase_correct(self, tk: float):
        # pull the beat grid toward detected kicks (simple PLL)
        prev_beat = self.next_beat - self.period
        candidates = (prev_beat, self.next_beat)
        nearest = min(candidates, key=lambda b: abs(b - tk))
        err = tk - nearest
        self.lock_hits.append(1 if abs(err) < 0.1 * self.period else 0)
        if abs(err) < 0.2 * self.period:
            self.next_beat += err * 0.35

    def _advance_beats(self):
        if self.link is not None and self.link.active():
            return  # Link drives beats (see beat_position)
        while self.t >= self.next_beat:
            self.beat_count += 1
            self.beat_events.append(self.next_beat)
            self.next_beat += self.period

    # ---------------------------------------------------------------- outputs
    def kick_present(self) -> bool:
        recent = [k for k in self.kicks if self.t - k < 2.0]
        return len(recent) >= 3 and (self.t - self.last_kick) < max(0.9, 1.8 * self.period)

    def beat_position(self) -> float:
        """Continuous beat counter (integer part = beats elapsed, fraction = phase)."""
        if self.link is not None and self.link.active():
            return self.link.beat()
        frac = 1 - (self.next_beat - self.t) / self.period
        return self.beat_count + min(max(frac, 0.0), 0.999)

    def tempo(self) -> float:
        if self.link is not None and self.link.active():
            return self.link.tempo()
        return self.bpm

    def snapshot(self) -> dict:
        return {
            "t": self.t, "level": self.level, "e_short": self.e_short, "e_long": self.e_long,
            "high_short": self.high_short, "high_long": self.high_long,
            "low_short": self.low_short, "low_long": self.low_long,
            "silent_for": self.t - self.silent_since, "kick_present": self.kick_present(),
            "since_kick": self.t - self.last_kick, "bpm": self.tempo(),
            "last_kick_beat": self.beat_position() - (self.t - self.last_kick) / max(1e-3, self.period),
            "bpm_conf": self.bpm_conf, "beat": self.beat_position(), "rms_db": self.rms_db,
            "link": bool(self.link is not None and self.link.active()),
            "agc": self.agc if self.auto_gain else 1.0, "kick_lock": self.kick_lock(),
            "energy": self.energy, "mood": self.mood,
        }


# -------------------------------------------------------------------- Ableton Link
class LinkClock:
    """Optional Ableton Link. Tries the LinkPython bindings ('link' module).

    Serato DJ Pro and rekordbox publish Link; CDJs can be bridged to Link with
    Deep Symmetry's free Beat Link Trigger. If no Link library is installed this
    stays inactive and the audio beat tracker is used.
    """

    def __init__(self):
        self._link = None
        try:
            import link  # pip install LinkPython-extern
            self._link = link.Link(120.0)
            self._link.enabled = True
            self._mod = "linkpython"
        except Exception:
            self._link = None

    def available(self) -> bool:
        return self._link is not None

    def active(self) -> bool:
        if self._link is None:
            return False
        try:
            if self._link.numPeers() == 0:
                return False
            self.beat()           # make sure the session API works before trusting it
            return True
        except Exception as e:
            print("Ableton Link disabled:", e)
            self._link = None
            return False

    def _state(self):
        return self._link.captureSessionState()

    def beat(self) -> float:
        s = self._state()
        return float(s.beatAtTime(self._link.clock().micros(), 4))

    def tempo(self) -> float:
        try:
            return float(self._state().tempo())
        except Exception:
            return 120.0


def start_input(analyzer: Analyzer, device=None):
    """Open the sound card input (mic, line in or loopback). Returns the stream."""
    import sounddevice as sd

    def cb(indata, frames, t, status):
        mono = indata.mean(axis=1) if indata.ndim > 1 else indata
        with analyzer.lock:
            analyzer.feed(mono)

    info = sd.query_devices(device, "input")
    stream = sd.InputStream(device=device, channels=1 if info["max_input_channels"] < 2 else 2,
                            samplerate=analyzer.sr, blocksize=HOP, callback=cb)
    stream.start()
    return stream
