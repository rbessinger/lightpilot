"""Drop prediction on the phrase grid, measured on synthetic phrase-aligned tracks."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import drop_benchmark as bench  # noqa: E402
import drop_tracks  # noqa: E402

from lightpilot.engine import Engine  # noqa: E402


def _errs(layout, bpm, predict):
    audio, truth = drop_tracks.make(drop_tracks.LAYOUTS[layout], bpm)
    errs, false = bench.score(bench.run(audio, predict), truth)
    return errs, false


def test_predicted_drop_lands_on_the_beat():
    errs, false = _errs("8+8 breakdown and build", 128, True)
    assert errs[0] is not None and abs(errs[0]) < 0.12
    assert not false


def test_predicted_beats_reactive_on_a_long_breakdown():
    pred, _ = _errs("16 breakdown + 8 build", 124, True)
    react, _ = _errs("16 breakdown + 8 build", 124, False)
    assert pred[0] is not None and react[0] is not None
    assert abs(pred[0]) < react[0] - 0.3


def test_fake_build_falls_back_and_real_drop_still_hits():
    errs, false = _errs("fake drop first", 128, True)
    assert errs[0] is not None and abs(errs[0]) < 0.25
    assert len(false) <= 1        # the fake build may flash a drop for up to two beats


def test_off_by_default_and_settings():
    from lightpilot import settings
    assert settings.DEFAULTS["predict_drops"] is False
    assert settings.validate({"pre_drop": "blackout"})["pre_drop"] == "blackout"
    assert settings.validate({"pre_drop": "nope"}).get("pre_drop", "none") == "none"


def test_pre_drop_window():
    e = Engine([], "club")
    e.pre_drop = "blackout"
    e.drop_plan = {"beat": 100, "fired": False}
    assert e.pre_drop_level(99.7) is not None
    assert e.pre_drop_level(99.2) is None
    e.pre_drop = "none"
    assert e.pre_drop_level(99.7) is None
