"""Console-style behaviour for BLINDER / STROBE / BLACKOUT (flash, toggle, bump, guard, rates, fade)."""
import json
import time

import pytest

from conftest import SNAP
from test_engine import wedding_engine
from test_server import server, get, post  # noqa: F401  (fixture reuse)


def render(e, **kw):
    return e.render({**SNAP, **kw})


def lit(looks):
    return max(L.intensity for L in looks)


def test_defaults_match_old_behaviour():
    _, e = wedding_engine()
    assert e.perf["blinder"]["mode"] == "flash"
    assert e.perf["strobe"]["mode"] == "flash"
    assert e.perf["blackout"]["mode"] == "toggle"


def test_flash_is_on_only_while_held():
    _, e = wedding_engine()
    e.command("perf_press", "blinder")
    assert e.ov["blinder"]
    assert all(L.rgb == (1, 1, 1) for L in render(e))
    e.command("scene", e.scenes[0]["name"])
    e.command("perf_release", "blinder")
    assert not e.ov["blinder"]
    assert e.ov["scene"] == e.scenes[0]["name"], "letting go of a button must not release the running cue"


def test_toggle_latches_and_ignores_release():
    _, e = wedding_engine()
    e.command("perf", {"strobe": {"mode": "toggle"}})
    e.command("perf_press", "strobe")
    e.command("perf_release", "strobe")
    assert e.ov["strobe"], "toggle must stay latched after the finger lifts"
    e.command("perf_press", "strobe")
    e.command("perf_release", "strobe")
    assert not e.ov["strobe"]


def test_blackout_toggle_default():
    _, e = wedding_engine()
    e.command("perf_press", "blackout"); e.command("perf_release", "blackout")
    assert lit(render(e)) == 0.0
    e.command("perf_press", "blackout"); e.command("perf_release", "blackout")
    assert lit(render(e)) > 0.0


def test_bump_ends_on_its_own_after_n_beats():
    _, e = wedding_engine()
    e.command("perf", {"blinder": {"mode": "bump", "beats": 1}})
    render(e, bpm=240)                      # 1 beat at 240 BPM = 0.25 s
    e.command("perf_press", "blinder"); e.command("perf_release", "blinder")
    assert e.ov["blinder"], "bump stays on after release"
    time.sleep(0.32)
    render(e, bpm=240)
    assert not e.ov["blinder"], "bump drops out by itself"


def test_explicit_on_cancels_running_bump():
    _, e = wedding_engine()
    e.command("perf", {"blinder": {"mode": "bump", "beats": 1}})
    render(e, bpm=240)
    e.command("perf_press", "blinder")
    e.command("blinder", True)              # Stream Deck 'blinder/on' latches it for real
    time.sleep(0.32)
    render(e, bpm=240)
    assert e.ov["blinder"]


def test_blinder_level():
    _, e = wedding_engine()
    e.command("perf", {"blinder": {"level": 0.4}})
    e.command("blinder", True)
    assert abs(lit(render(e)) - 0.4) < 1e-6


def test_beat_synced_strobe_gates_on_subdivision():
    _, e = wedding_engine()
    e.command("perf", {"strobe": {"rate": "1/8"}})     # 2 flashes per beat
    e.command("strobe", True)
    on = render(e, beat=40.1)
    off = render(e, beat=40.3)
    assert lit(on) == 1.0 and lit(off) == 0.0
    assert all(L.strobe == 0.0 for L in on), "synced strobe uses the dimmer, not the fixture's strobe channel"


def test_free_strobe_uses_speed_and_colour():
    _, e = wedding_engine()
    e.command("perf", {"strobe": {"speed": 0.3, "color": "manual"}})
    e.command("color", "#00ff00")
    e.command("strobe", True)
    looks = render(e)
    assert all(abs(L.strobe - 0.3) < 1e-6 for L in looks)
    assert all(L.rgb == e.ov["manual_color"] for L in looks)


def test_blackout_fade():
    _, e = wedding_engine()
    e.command("perf", {"blackout": {"fade": 0.4}})
    render(e)
    full = lit(render(e))
    e.command("blackout", True)
    time.sleep(0.15)
    mid = lit(render(e))
    assert 0 < mid < full, "fading, not snapping"
    time.sleep(0.4)
    assert lit(render(e)) == 0.0


def test_blackout_still_cancels_sparks_when_pressed():
    _, e = wedding_engine()
    e.command("sparks_arm"); e.command("sparks_fire", 3)
    e.command("perf_press", "blackout")
    assert e.sfx["sparks_until"] == 0.0


def test_bad_settings_are_clamped_or_ignored():
    _, e = wedding_engine()
    e.command("perf", {"blinder": {"mode": "nonsense", "level": 9, "beats": -3}, "bogus": {"mode": "flash"}})
    assert e.perf["blinder"]["mode"] == "flash"
    assert e.perf["blinder"]["level"] == 1.0 and e.perf["blinder"]["beats"] == 0.25
    with pytest.raises(ValueError):
        e.command("perf_press", "fog")


def test_settings_api_persist_and_companion_press(server):  # noqa: F811
    show, base, _osc, path = server
    code, j = post(base + "/api/perf", {"strobe": {"mode": "toggle", "rate": "1/16"}})
    assert code == 200 and j["perf"]["strobe"]["rate"] == "1/16"
    saved = json.load(open(path))
    assert saved["performance"]["strobe"]["mode"] == "toggle"
    state = json.loads(get(base + "/state")[2])
    assert state["perf"]["strobe"]["mode"] == "toggle"
    # Stream Deck / Companion presses honour the mode
    assert get(base + "/api/strobe/press")[0] == 200
    assert get(base + "/api/strobe/release")[0] == 200
    assert show.engine.ov["strobe"]
    assert get(base + "/api/strobe/press")[0] == 200
    assert not show.engine.ov["strobe"]
    # saving the rig from Rig Studio keeps the button settings
    code, _ = post(base + "/api/rig", show.rig_doc())
    assert code == 200 and show.engine.perf["strobe"]["rate"] == "1/16"
    assert json.load(open(path))["performance"]["strobe"]["rate"] == "1/16"


def test_blinder_and_strobe_colors_and_previs_view():
    _, e = wedding_engine()
    e.command("perf", {"blinder": {"color": "warm"}, "strobe": {"color": "#FF0080", "rate": "1/16"}})
    assert e.perf["strobe"]["color"] == "#ff0080"
    e.command("blinder", True)
    looks = render(e)
    assert all(L.rgb == (1.0, 0.62, 0.25) for L in looks)
    assert e.fx_view["blinder"] is True and e.fx_view["strobe"] is None
    e.command("blinder", False); e.command("strobe", True)
    render(e, beat=40.1)
    fv = e.fx_view["strobe"]
    assert fv["div"] == 4 and fv["hz"] is None and set(fv["colors"]) == {"#ff0080"}
    e.command("perf", {"strobe": {"rate": "free", "speed": 0.5, "color": "not-a-color"}})
    assert e.perf["strobe"]["color"] == "#ff0080", "bad colours are ignored"
    render(e)
    assert e.fx_view["strobe"]["hz"] == 9.0


def test_old_show_files_without_blinder_color_still_load():
    _, e = wedding_engine()
    e.command("perf", {"blinder": {"mode": "toggle"}})      # a 0.2.3 settings block
    assert e.perf["blinder"]["color"] == "white"


def test_groups_can_join_go_dark_or_keep_during_blinder_and_strobe():
    from test_engine import wedding_engine
    from lightpilot.engine import Engine
    fx, e = wedding_engine("club")
    fx[0].group, fx[1].group = "front", "front"
    fx[2].group, fx[3].group = "back", "back"
    e = Engine(fx, "club")
    e.command("perf", {"blinder": {"groups": {"back": "dark"}}, "strobe": {"groups": {"front": "keep", "bogus": "x"}}})
    assert e.perf["blinder"]["groups"] == {"back": "dark"} and e.perf["strobe"]["groups"] == {"front": "keep"}
    e.command("blinder", True)
    looks = render(e)
    idx = {f.name: i for i, (f, _c) in enumerate(e.cells)}
    assert looks[idx[fx[0].name]].intensity > 0.9 and looks[idx[fx[2].name]].intensity == 0
    assert e.fx_view["blinder_mask"][idx[fx[2].name]] == "dark"
    e.command("blinder", False)
    e.command("strobe", True)
    render(e)
    assert e.fx_view["strobe"]["mask"][idx[fx[0].name]] == "keep"


def test_each_fixture_can_ignore_go_dark_or_swap_on_blinder_strobe_blackout():
    from test_engine import wedding_engine
    from lightpilot.engine import Engine
    from lightpilot.fixtures import clean_fx_rules
    assert clean_fx_rules({"blinder": "strobe", "strobe": "bogus", "blackout": "join"}) == {"blinder": "strobe"}
    fx, _ = wedding_engine("club")
    fx[0].fx_rules = {"blinder": "ignore", "blackout": "ignore"}
    fx[1].fx_rules = {"blinder": "dark", "strobe": "solid"}
    fx[2].fx_rules = {"blinder": "strobe"}
    e = Engine(fx, "club")
    idx = {f.name: i for i, (f, _c) in enumerate(e.cells)}
    i0, i1, i2, i3 = (idx[fx[k].name] for k in range(4))
    before = render(e)[i0].intensity
    e.command("blinder", True)
    L = render(e)
    assert L[i1].intensity == 0 and L[i3].intensity > 0.9
    assert L[i2].strobe > 0 or L[i2].intensity in (0.0, 1.0)
    assert abs(L[i0].intensity - before) < 0.6          # kept its own look
    e.command("blinder", False)
    e.command("strobe", True)
    L = render(e)
    assert L[i1].intensity == 1.0 and L[i1].strobe == 0   # solid while the rest strobe
    e.command("strobe", False)
    e.command("blackout", True)
    L = render(e)
    assert L[i3].intensity == 0 and L[i0].intensity > 0, "house light stays on through blackout"
