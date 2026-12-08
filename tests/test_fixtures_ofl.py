"""Bundled Open Fixture Library profiles, fixture types, mounting, limits, SFX settings and global settings."""
import glob
import json
import os
import time

import pytest

from conftest import ROOT, SNAP
from lightpilot import settings as settings_mod
from lightpilot.engine import Engine, CellLook
from lightpilot.fixtures import load_profile, scan_library, fixtures_from_dict
from lightpilot.output import build_frames, nearest_preset, mover_dmx
from test_engine import wedding_engine
from test_server import server, get, post  # noqa: F401

OFL = os.path.join(ROOT, "profiles", "ofl")


def ofl(path, mode=None):
    return load_profile(os.path.join(OFL, path), mode)


def test_library_has_the_brands():
    lib = scan_library(os.path.join(ROOT, "profiles"))
    assert not [x for x in lib if "error" in x]
    brands = {x["manufacturer"] for x in lib}
    for b in ("American DJ", "Chauvet DJ", "Chauvet Professional", "Martin", "Blizzard", "Clay Paky",
              "Elation", "ETC", "Shehds", "Venue"):
        assert b in brands, b
    assert len(lib) >= 190


def test_every_bundled_mode_loads():
    n = 0
    for p in glob.glob(os.path.join(OFL, "*", "*.json")):
        if p.endswith("manufacturers.json"):
            continue
        for m in json.load(open(p))["modes"]:
            pr = load_profile(p, m["name"])
            assert pr.footprint > 0 and pr.kind
            n += 1
    assert n >= 700


def test_spot_with_colour_wheel_and_16bit_movement():
    pr = ofl("shehds/led-spot-60w.json", "11-channel")
    roles = [c.role for c in pr.channels]
    assert pr.kind == "spot" and pr.is_mover and "color_wheel" in roles
    assert roles[:4] == ["pan", "pan_fine", "tilt", "tilt_fine"]
    assert pr.pan_range == 540 and pr.tilt_range == 270
    wheel = next(c for c in pr.channels if c.role == "color_wheel")
    assert len(wheel.presets) >= 3 and roles.count("color_wheel") == 1, "gobo wheel is not a colour wheel"


def test_wash_with_zoom():
    pr = ofl("martin/mac-aura.json", "Extended")
    assert pr.kind == "wash" and pr.beam_range == (11, 58) and pr.has("zoom")


def test_pixel_bar_and_template_channels():
    bar = ofl("venue/tetra-bar.json", "24-channel")
    assert bar.kind == "bar" and bar.cells == 4
    blinder = ofl("elation/cuepix-blinder-ww2.json")
    assert blinder.kind == "blinder" and blinder.is_light


def test_nearest_colour_wheel_slot():
    presets = [(5, (1, 1, 1)), (20, (1, 0, 0)), (40, (0, 0, 1)), (60, (0, 1, 0))]
    assert nearest_preset((0.9, 0.05, 0.0), presets) == 20
    assert nearest_preset((0.0, 0.0, 0.4), presets) == 40        # dim blue is still blue
    assert nearest_preset((0.8, 0.8, 0.8), presets) == 5


def mover_fixture(tmp_path, **extra):
    shutil_src = os.path.join(ROOT, "profiles")
    doc = {"fixtures": [{"name": "Mover", "profile": os.path.join(shutil_src, "ofl", "shehds", "led-spot-60w.json"),
                         "mode": "11-channel", "address": 1, **extra}]}
    return fixtures_from_dict(doc, str(tmp_path))[0]


def test_limits_then_invert(tmp_path):
    f = mover_fixture(tmp_path, pan_min=0.25, pan_max=0.75, tilt_min=0.4, tilt_max=0.9, invert_pan=True)
    assert mover_dmx(f, 0.0, 1.0) == (0.75, 0.9)        # clamped to 0.25, inverted to 0.75
    assert mover_dmx(f, 0.5, 0.5) == (0.5, 0.5)


def test_bad_limits_rejected(tmp_path):
    with pytest.raises(ValueError):
        mover_fixture(tmp_path, pan_min=0.8, pan_max=0.2)


def test_16bit_pan_output(tmp_path):
    f = mover_fixture(tmp_path)
    L = CellLook(rgb=(1, 0, 0), intensity=1.0, pan=0.5 + 0.3 / 255, tilt=0.5)
    fr = build_frames([f], [(f, 0)], [L], 0.0)[0]
    assert fr[0] == 127 and fr[1] > 0, "coarse + fine"
    wheel_addr = next(i for i, c in enumerate(f.profile.channels) if c.role == "color_wheel")
    red = next(v for v, col in f.profile.channels[wheel_addr].presets if col[0] > 0.9 and col[1] < 0.3 and col[2] < 0.3)
    assert fr[wheel_addr] == red, "red look picks the red slot"


def test_autopilot_moves_inside_limits():
    fx, e = wedding_engine()
    m = next(f for f in fx if f.profile.is_mover)
    m.pan_min, m.pan_max, m.tilt_min, m.tilt_max = 0.4, 0.6, 0.5, 0.7
    e.section = "groove"
    e._new_effect({"beat": 0})
    e.command("movement", "ballyhoo.spread.1")
    pans = []
    for b in range(64):
        looks = e.render({**SNAP, "beat": 40 + b * 0.37})
        L = next(looks[i] for i, (f, _c) in enumerate(e.cells) if f is m)
        assert 0.4 <= L.pan <= 0.6 and 0.5 <= L.tilt <= 0.7
        pans.append(L.pan)
    assert max(pans) - min(pans) > 0.05, "still moves"


def test_strobe_limits_and_brightness_ceiling():
    _, e = wedding_engine()
    e.limits.update(strobe="off", master_max=0.5)
    e.command("strobe", True)
    looks = e.render(dict(SNAP))
    assert e.fx_view["strobe"] is None and all(L.strobe == 0 for L in looks)
    assert max(L.intensity for L in looks) <= 0.5 + 1e-9
    e.limits["strobe"] = "gentle"
    e.command("perf", {"strobe": {"rate": "free", "speed": 1.0}})
    looks = e.render(dict(SNAP))
    assert max(L.strobe for L in looks) <= 0.35
    assert e.style_now()["drop_strobe"] == 0


def test_sfx_fog_level_fan_and_timer():
    _, e = wedding_engine()
    e.sfx_set({"fog_level": 0.4, "fan": 0.7, "timer_on": True, "timer_every": 0.5, "timer_secs": 2})
    e.sfx["next_timed_fog"] = time.monotonic() - 1
    lv = e.sfx_levels()
    assert lv["fog"] == 0.4 and lv["fan"] == 0.7
    assert e.sfx["next_timed_fog"] > time.monotonic() + 25
    e.sfx_set({"fan": "auto"})
    e.command("haze", 0.3)
    assert e.sfx_levels()["fan"] == 0.3
    cfg = e.sfx_set({"fog_level": 9, "auto_fog_secs": -1})
    assert cfg["fog_level"] == 1.0 and cfg["auto_fog_secs"] == 0.5


def test_settings_validate_and_roundtrip(tmp_path):
    p = str(tmp_path / "s.json")
    s = settings_mod.validate({"gain": 99, "strobe_limit": "nope", "audio_input": "", "master_max": 0.5, "junk": 1})
    assert s["gain"] == 4.0 and s["strobe_limit"] == "full" and s["audio_input"] is None and "junk" not in s
    settings_mod.save(s, p)
    assert settings_mod.load(p)["master_max"] == 0.5


def test_settings_api(server, tmp_path):  # noqa: F811
    show, base, _osc, _path = server
    show.settings_path = str(tmp_path / "settings.json")
    assert get(base + "/settings")[0] == 200
    j = json.loads(get(base + "/api/settings")[2])
    assert j["settings"]["strobe_limit"] == "full" and "inputs" in j
    code, j = post(base + "/api/settings", {"strobe_limit": "off", "master_max": 0.6, "gain": 2})
    assert code == 200 and show.engine.limits == {"strobe": "off", "master_max": 0.6} and show.analyzer.gain == 2
    assert json.load(open(show.settings_path))["strobe_limit"] == "off"
    assert get(base + "/api/settings?meter=1")[0] == 200
    code, j = post(base + "/api/sfx", {"fog_level": 0.5, "timer_on": True})
    assert code == 200 and j["cfg"]["fog_level"] == 0.5
    assert json.load(open(_path))["sfx_settings"]["timer_on"] is True
    assert get(base + "/api/fan/40")[0] == 200 and show.engine.sfx_cfg["fan"] == 0.4


def test_rig_doc_carries_type_and_mounting(server):  # noqa: F811
    show, base, _osc, _path = server
    rig = json.loads(get(base + "/api/rig")[2])
    mover = next(f for f in rig["fixtures"] if f["mover"])
    assert mover["kind"] in ("spot", "wash") and "hung" in mover and "pan_min" in mover
    mover.update(hung=True, invert_pan=True, pan_min=0.2, pan_max=0.8)
    code, _ = post(base + "/api/rig", rig)
    assert code == 200
    f = next(x for x in show.fixtures if x.name == mover["name"])
    assert f.hung and f.invert_pan and f.pan_min == 0.2


def test_channel_tester_overrides_and_releases(server):  # noqa: F811
    show, base, _osc, _path = server
    code, j = post(base + "/api/test/raw", {"universe": 0, "address": 1, "value": 200})
    assert code == 200 and j["raw"] == 1
    time.sleep(0.15)
    assert show.frames[0][0] == 200
    assert post(base + "/api/test/raw", {"universe": 0, "address": 999, "value": 1})[0] == 400
    post(base + "/api/test/raw", {"clear": True})
    assert show.raw == {}


def test_gobo_prism_zoom_follow_the_music(tmp_path):
    doc = {"fixtures": [{"name": "Spot", "profile": os.path.join(OFL, "chauvet-dj", "intimidator-spot-260.json"),
                         "address": 1}]}
    f = fixtures_from_dict(doc, str(tmp_path))[0]
    roles = [c.role for c in f.profile.channels]
    gi, pi, zi = roles.index("gobo"), roles.index("prism"), roles.index("zoom")
    gobo_ch = f.profile.channels[gi]
    L = CellLook(rgb=(1, 1, 1), intensity=1, zoom=1.0, gobo=2, prism=True)
    fr = build_frames([f], [(f, 0)], [L], 0.0)[0]
    assert fr[gi] == [v for v, k in gobo_ch.presets if k == "gobo"][2]
    assert fr[pi] == f.profile.channels[pi].on_value
    assert fr[zi] == 255, "zoom_dir +1: tightest = 255"
    L2 = CellLook(rgb=(1, 1, 1), intensity=1, zoom=0.0, gobo=-1, prism=False)
    fr = build_frames([f], [(f, 0)], [L2], 0.0)[0]
    assert fr[gi] == gobo_ch.default and fr[pi] == f.profile.channels[pi].off and fr[zi] == 0


def test_engine_beam_looks_by_section():
    fx, e = wedding_engine("club")
    e.section = "breakdown"; e._new_beam_look("breakdown")
    assert e.beam_look["zoom"] == 0.1 and not e.beam_look["prism"] and e.beam_look["focus"] == "soft"
    e.section = "drop"; e._new_beam_look("drop")
    assert e.beam_look["zoom"] == 1.0
    e.style = "opener"
    for _ in range(30):
        e._new_beam_look("drop")
        assert e.beam_look["zoom"] <= 0.6 and not e.beam_look["prism"], "weddings stay soft"


def test_run_of_show(server):  # noqa: F811
    show, base, _osc, path = server
    name = show.engine.scenes[0]["name"]
    code, j = post(base + "/api/scene/meta", {"name": name, "note": "After the toast", "song": "Perfect"})
    assert code == 200 and j["cue"]["note"] == "After the toast"
    st = json.loads(get(base + "/state")[2])
    assert st["run"][0] == {"name": name, "note": "After the toast", "song": "Perfect"}
    assert json.load(open(path))["scenes"][0]["song"] == "Perfect"
    assert get(base + "/show")[0] == 200 and get(base + "/mc")[0] == 200
    post(base + "/api/scene/meta", {"name": name, "song": ""})
    assert "song" not in show.engine.scenes[0]
    assert post(base + "/api/scene/meta", {"name": "nope", "note": "x"})[0] == 400


def test_rotating_gobos_focus_and_shake_drive_dmx():
    from lightpilot.fixtures import load_profile, Fixture
    from lightpilot.engine import CellLook
    from lightpilot.output import rotation_value
    prof = load_profile(os.path.join(ROOT, "profiles", "ofl", "american-dj", "inno-spot-pro.json"))
    rot = next(c for c in prof.channels if c.role == "gobo_rot")
    assert rotation_value(rot, 0) == 0
    assert rotation_value(rot, 1.0) == 128 and rotation_value(rot, 0.1) > 128   # fast end, slow end
    assert rotation_value(rot, -1.0) == 255
    assert prof.has("focus")


def test_engine_moves_size_focus_and_spins_gobos(snap):
    from test_engine import wedding_engine
    fx, e = wedding_engine("club")
    e.rng.seed(3)
    seen = set()
    for n in range(40):
        e._new_beam_look("groove", n * 4.0)
        seen.add((e.beam_look["gobo"] >= 0, e.beam_look["spin"] != 0, e.beam_look["breathe"]))
    assert (True, True, True) in seen
    e.style = "opener"
    for n in range(40):
        e._new_beam_look("drop", 0.0)
        assert not e.beam_look["shake"] and not e.beam_look["prism"] and e.beam_look["zoom"] <= 0.6
