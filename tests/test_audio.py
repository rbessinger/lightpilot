import math

import numpy as np
import pytest

from conftest import SR, groove_audio
from lightpilot.audio import Analyzer


def run(audio, sr=SR, block=512):
    an = Analyzer(sr)
    for i in range(0, len(audio), block):
        an.feed(audio[i:i + block])
    return an


@pytest.mark.parametrize("bpm", [80, 95, 104, 118, 124, 128, 140, 150, 174])
def test_tempo_accuracy(bpm):
    an = run(groove_audio(bpm))
    assert an.bpm == pytest.approx(bpm, rel=0.02), f"{bpm} -> {an.bpm:.1f}"


@pytest.mark.parametrize("sr", [44100, 48000])
def test_tempo_at_common_sample_rates(sr):
    an = run(groove_audio(124, sr=sr), sr=sr)
    assert an.bpm == pytest.approx(124, rel=0.02)
    assert an.t == pytest.approx(25, abs=0.1)      # analysis clock matches real time


@pytest.mark.parametrize("block", [1, 97, 512, 1000, 4096])
def test_block_size_does_not_matter(block):
    audio = groove_audio(124, seconds=12)
    an = run(audio, block=block)
    assert an.bpm == pytest.approx(124, rel=0.02)
    assert an.t == pytest.approx(len(audio) / SR, abs=0.02)


def test_beat_phase_lines_up_with_kicks():
    bpm = 124
    an = Analyzer(SR)
    audio = groove_audio(bpm, seconds=20)
    an.feed(audio)
    # kicks are placed exactly on beats starting at t=0: phase should be near a whole beat at kick times
    kicks = [k for k in an.kicks if k > 10]
    period = 60 / bpm
    errs = [min((k % period), period - (k % period)) for k in kicks]
    assert kicks and np.median(errs) < 0.05


def test_silence_is_safe():
    an = run(np.zeros(SR * 10, np.float32))
    s = an.snapshot()
    assert s["silent_for"] > 5 and not s["kick_present"]
    assert all(math.isfinite(v) for v in s.values() if isinstance(v, float))


def test_noise_clipping_dc_and_nan_do_not_break_analysis():
    rng = np.random.default_rng(0)
    bad = np.concatenate([
        rng.standard_normal(SR * 3).astype(np.float32) * 0.5,      # white noise
        np.full(SR, 0.9, np.float32),                              # DC offset
        rng.standard_normal(SR).astype(np.float32) * 8,            # heavy clipping
        np.array([np.nan, np.inf, -np.inf] * 1000, np.float32),    # garbage samples
    ])
    an = run(bad)
    an.feed(groove_audio(124, seconds=15))
    s = an.snapshot()
    assert all(math.isfinite(v) for v in s.values() if isinstance(v, float)), s
    assert s["bpm"] == pytest.approx(124, rel=0.02)


def test_quiet_input_still_tracks_tempo():
    an = run(groove_audio(124, amp=0.05))
    assert an.bpm == pytest.approx(124, rel=0.02)
    assert an.kick_present()


def test_tempo_change_is_followed():
    audio = np.concatenate([groove_audio(120, seconds=20), groove_audio(128, seconds=20)])
    an = run(audio)
    assert an.bpm == pytest.approx(128, rel=0.02)


def test_input_gain():
    an = Analyzer(SR)
    an.gain = 0.0
    an.feed(groove_audio(124, seconds=5))
    assert not an.kick_present()


def test_speed_headroom():
    import time
    audio = groove_audio(124, seconds=30)
    t0 = time.perf_counter()
    run(audio)
    realtime_factor = 30 / (time.perf_counter() - t0)
    assert realtime_factor > 20, f"only {realtime_factor:.0f}x realtime"


def test_auto_gain_rescues_a_quiet_feed_and_locks_to_the_kick():
    quiet = groove_audio(126, seconds=30, amp=0.02)           # a far-off mic: about -40 dBFS
    a = Analyzer()
    a.gate_db = -70
    run_into(a, quiet)
    assert a.agc > 3, "auto-gain should bring a quiet feed up"
    assert abs(a.tempo() - 126) < 2
    assert a.kick_lock() > 0.5
    assert a.snapshot()["mood"] in ("party", "peak") and a.energy > 0.38


def test_auto_gain_off_leaves_the_level_alone():
    a = Analyzer()
    a.auto_gain = False
    run_into(a, groove_audio(126, seconds=10, amp=0.02))
    assert a.agc == 1.0 and a.snapshot()["agc"] == 1.0


def test_silence_is_not_boosted():
    a = Analyzer()
    run_into(a, np.random.default_rng(1).normal(0, 1e-4, SR * 10).astype(np.float32))
    assert a.agc == 1.0 and a.kick_lock() == 0.0


def run_into(a, audio, block=512):
    for i in range(0, len(audio), block):
        a.feed(audio[i:i + block])
