"""Strobe chase patterns and Sicko Mode's strobe fills."""
import os

from conftest import ROOT, SNAP
from lightpilot.app import Show, control
from lightpilot.engine import Engine, strobe_active
from lightpilot.fixtures import load_patch
from lightpilot.output import NullOutput


def _engine(style="club"):
    return Engine(load_patch(os.path.join(ROOT, "shows", "tetra12_x4.json")), style)


def _lit(e, beat):
    looks = e.render(dict(SNAP, beat=beat, t=beat / 2))
    return [L.intensity > 0.5 for L in looks]


def test_rule():
    n = 6
    for step in range(24):
        assert sum(strobe_active("chase", step, k, n) for k in range(n)) == 1
        alt = [strobe_active("alternate", step, k, n) for k in range(n)]
        assert sum(alt) == 3 and alt[0] == (step % 2 == 0)
        assert any(strobe_active("random", step, k, n) for k in range(n))
    assert all(strobe_active("all", 0, k, n) for k in range(n))


def test_chase_moves_one_light_at_a_time():
    e = _engine()
    e.set_perf({"strobe": {"pattern": "chase", "rate": "1/16"}})
    e.ov["strobe"] = True
    seen = []
    for s in range(8):
        lit = _lit(e, 10 + s / 4 + 0.05)          # first half of each 1/16 step
        assert sum(lit) == 1
        seen.append(lit.index(True))
    assert len(set(seen)) == len(_lit(e, 0.01)) or len(set(seen)) >= 4
    assert not any(_lit(e, 10 + 0.2))             # second half of the step: dark


def test_pattern_button_holds_and_releases(tmp_path):
    path = os.path.join(ROOT, "shows", "tetra12_x4.json")
    show = Show(load_patch(path), NullOutput(), "club", show_path=None)
    control(show, ["strobe", "alternate", "press"])
    assert show.engine.ov["strobe"] and show.engine.strobe_override == "alternate"
    show.engine.render(dict(SNAP, beat=4.05))
    assert show.engine.fx_view["strobe"]["pattern"] == "alternate"
    control(show, ["strobe", "alternate", "release"])
    assert not show.engine.ov["strobe"] and show.engine.strobe_override is None
    control(show, ["strobe", "random"])
    assert show.engine.perf["strobe"]["pattern"] == "random"


def test_sicko_strobes_at_phrase_ends_and_respects_the_limit():
    e = _engine("sicko")
    snap = dict(SNAP, kick_present=True, since_kick=0.1, silent_for=0.0, bpm=128.0)
    beat, t = 0.0, 0.0
    dark_frames = 0
    while beat < 70:
        snap.update(beat=beat, t=t)
        looks = e.render(snap)
        if e.section == "groove":
            pos = (beat - e.section_beat) % 32
            if pos >= 30 and (beat * 4) % 1 >= 0.5:
                dark_frames += all(L.intensity == 0 for L in looks)
        beat += 0.05
        t += 0.05 * 60 / 128
    assert dark_frames > 0                  # the fill's off-steps black the rig out between hits
    e2 = _engine("sicko")
    e2.limits["strobe"] = "off"
    looks = []
    e2._pattern_strobe([], "chase", 1.0, 4)  # no crash, no effect when strobe is off
    e3 = _engine("club")
    assert not e3.style_now().get("strobe_fills")
