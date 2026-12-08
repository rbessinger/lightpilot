"""Phrase-aligned synthetic dance tracks with known drop times, for measuring drop timing.

Each layout is a list of (section, bars). Sections: groove, breakdown (no kick), build (riser and
snare roll, no kick), kickbuild (riser over a running kick), drop, gap (a half bar of near-silence
right before a drop, common in EDM), fakebuild (a build that doesn't drop, back to breakdown).
"""
import numpy as np

import make_test_track as mk

SR = mk.SR

LAYOUTS = {
    "8+8 breakdown and build": [("groove", 16), ("breakdown", 8), ("build", 8), ("drop", 16), ("groove", 4)],
    "16 breakdown + 8 build": [("groove", 16), ("breakdown", 16), ("build", 8), ("drop", 16), ("groove", 4)],
    "build over the kick": [("groove", 16), ("kickbuild", 8), ("drop", 16), ("groove", 4)],
    "short 4+4": [("groove", 16), ("breakdown", 4), ("build", 4), ("drop", 16), ("groove", 4)],
    "pre-drop gap": [("groove", 16), ("breakdown", 8), ("build", 7), ("gap", 1), ("drop", 16), ("groove", 4)],
    "fake drop first": [("groove", 16), ("breakdown", 8), ("fakebuild", 8), ("breakdown", 8), ("build", 8),
                        ("drop", 16), ("groove", 4)],
}


def _section(kind, bars, bpm):
    sec = bars * 4 * 60 / bpm
    if kind == "groove":
        return mk.groove(sec, bpm=bpm)
    if kind == "drop":
        return mk.groove(sec, bpm=bpm, kick_amp=1.0) * 1.15
    if kind == "breakdown":
        return mk.pad(sec, amp=0.18)
    if kind in ("build", "fakebuild"):
        return mk.build(sec, bpm=bpm)
    if kind == "kickbuild":
        return mk.groove(sec, bpm=bpm, bass=False) * 0.8 + mk.build(sec, bpm=bpm)
    if kind == "gap":
        return mk.pad(sec, amp=0.02)
    raise ValueError(kind)


def make(layout, bpm=128, lead_in=2.0):
    """Returns (audio, drop_times_in_seconds)."""
    parts, drops, t = [np.zeros(int(lead_in * SR))], [], lead_in
    for kind, bars in layout:
        a = _section(kind, bars, bpm)
        if kind == "drop":
            drops.append(t)
        parts.append(a)
        t += len(a) / SR
    parts.append(np.zeros(int(2 * SR)))
    audio = np.concatenate(parts)
    return (audio / np.abs(audio).max() * 0.8).astype(np.float32), drops
