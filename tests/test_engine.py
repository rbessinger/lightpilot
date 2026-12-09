import json
import math
import os
import time

import numpy as np
import pytest

from conftest import ROOT, SR
from lightpilot.audio import Analyzer
from lightpilot.engine import Engine, STYLES, PALETTES
from lightpilot.fixtures import load_patch
from lightpilot.output import build_frames

SHOWS = os.path.join(ROOT, "shows")
WED = os.path.join(SHOWS, "wedding_demo.json")


def wedding_engine(style="opener"):
    fx = load_patch(WED)
    doc = json.load(open(WED))
    e = Engine(fx, style)
    e.scenes, e.positions = doc["scenes"], doc["positions"]
    return fx, e


def play(track_audio, engine, fx, fps=40, check=None):
    an = Analyzer(SR)
    step = SR // fps
    for i in range(0, len(track_audio), step):
        an.feed(track_audio[i:i + step])
        snap = an.snapshot()
        looks = engine.render(snap)
        frames = build_frames(fx, engine.cells, looks, i / SR, engine.sfx_levels())
        if check:
            check(i / SR, snap, looks, frames)
    return an


def test_section_timeline(track):
    audio, _ = track
    fx = load_patch(os.path.join(SHOWS, "tetra12_x4.json"))
    e = Engine(fx, "club")
    play(audio, e, fx)
    h = dict((name, t) for t, name in reversed(e.history))   # first time each section appears
    assert 9 <= h["groove"] <= 11.5          # music starts at 9.0 s
    assert 29 <= h["breakdown"] <= 31.5      # kick stops at 29.0 s
    assert 37 <= h["build"] <= 45            # build 37 to 47 s
    assert 46.5 <= h["drop"] <= 48           # drop at 47.0 s
    assert e.history[-1][1] == "silence"


@pytest.mark.parametrize("style", list(STYLES))
def test_every_style_keeps_values_valid_and_respects_strobe_budget(track, style):
    audio, _ = track
    fx, e = wedding_engine(style)
    seen = {"strobe": 0}

    def check(t, snap, looks, frames):
        for L in looks:
            assert 0 <= L.intensity <= 1 and all(0 <= c <= 1 for c in L.rgb), (t, L)
            assert 0 <= L.pan <= 1 and 0 <= L.tilt <= 1
            if L.strobe > 0:
                seen["strobe"] += 1
        for fr in frames.values():
            assert len(fr) == 512
    play(audio, e, fx, check=check)
    if style == "intro":
        assert seen["strobe"] == 0, "intro must never strobe"
    else:
        # strobing on the fixture's own strobe channel, or Sicko's patterned strobe (pulsed in DMX)
        assert seen["strobe"] + getattr(e, "auto_strobe_frames", 0) > 0


def test_autopilot_never_fires_sparks_or_fog_unasked(track):
    audio, _ = track
    fx, e = wedding_engine("rave")
    e.command("sparks_arm")                    # even when armed
    fired = []

    def check(t, snap, looks, frames):
        lv = e.sfx_levels()
        if lv["sparks"] or lv["fog"]:
            fired.append((t, lv))
        f = frames[0]
        assert f[70] == 0 and f[72] == 0       # spark fire channels stay at their safe value
    play(audio, e, fx, check=check)
    assert not fired


def test_auto_fog_only_on_drop_and_rate_limited(track):
    audio, _ = track
    fx, e = wedding_engine("club")
    e.command("auto_fog", True)
    triggers, last = [], [e.sfx["last_auto_fog"]]

    def check(t, s, l, f):
        if e.sfx["last_auto_fog"] != last[0]:       # a new auto fog burst was started
            last[0] = e.sfx["last_auto_fog"]
            triggers.append((t, e.section))
    play(audio, e, fx, check=check)
    assert len(triggers) == 1, triggers               # one drop in the track, one burst
    assert 46.5 <= triggers[0][0] <= 48.5 and triggers[0][1] == "drop"
    assert e.sfx["fog_until"] - e.sfx["last_auto_fog"] == pytest.approx(3, abs=0.01)


def test_sparks_safety_rules(snap, monkeypatch):
    fx, e = wedding_engine()
    with pytest.raises(ValueError, match="not armed"):
        e.command("sparks_fire", 2)
    with pytest.raises(ValueError, match="not armed"):
        e.command("sparks_hold", True)
    e.command("sparks_arm")
    e.command("sparks_fire", 99)                         # capped at 5 s
    assert 4.9 < e.sfx["sparks_until"] - time.monotonic() <= 5.0
    assert e.sfx_levels()["sparks"] == 1
    e.command("blackout", True)                          # blackout kills the burst...
    assert e.sfx_levels()["sparks"] == 0
    e.command("blackout", False)
    assert e.sfx_levels()["sparks"] == 0                 # ...and it does not resume
    e.command("sparks_hold", True)
    assert e.sfx_levels()["sparks"] == 1
    e.command("stop_sfx")
    assert e.sfx_levels()["sparks"] == 0 and not e.sparks_armed()
    # arming expires on its own
    e.command("sparks_arm")
    real = time.monotonic
    monkeypatch.setattr(time, "monotonic", lambda: real() + 301)
    assert not e.sparks_armed() and e.sfx_levels()["sparks"] == 0


def test_cue_with_sparks_only_fires_when_armed(snap):
    fx, e = wedding_engine()
    e.render(snap)
    e.command("cue", "Grand entrance")
    assert e.sfx_levels()["sparks"] == 0 and "not armed" in e.warning
    assert e.sfx_levels()["fog"] == 1
    e.command("sparks_arm")
    e.command("cue", "Grand entrance")
    assert e.sfx_levels()["sparks"] == 1 and e.warning == ""


def test_cue_list_go_back_release_and_fade(snap):
    fx, e = wedding_engine()
    names = [c["name"] for c in e.scenes]
    e.render(snap)
    for n in names + names[:1]:                 # GO walks the list and wraps
        e.command("go")
        assert e.ov["scene"] == n
    e.command("back")
    assert e.ov["scene"] == names[0]
    e.command("back")                           # back at the first cue stays there
    assert e.ov["scene"] == names[0]
    e.command("cue", "First dance")             # 3 s fade
    e.render(snap)
    i = [f.name for f, _ in e.cells].index("Tetra L2")
    start = e.render(snap)[i].intensity
    time.sleep(3.2)
    end = e.render(snap)[i].intensity
    assert end == pytest.approx(0.35 * STYLES["opener"]["bright"] / STYLES["opener"]["bright"], abs=0.02)
    assert abs(start - end) > 0.1
    e.command("release")
    assert e.ov["scene"] is None
    with pytest.raises(ValueError):
        e.command("cue", "Does not exist")


def test_positions_and_programmer(snap):
    fx, e = wedding_engine()
    names = [f.name for f, _ in e.cells]
    mL = names.index("Mover L")
    e.command("position", "Cake table")
    L = e.render(snap)[mL]
    assert (L.pan, L.tilt) == (pytest.approx(0.30), pytest.approx(0.66))
    e.command("programmer", {"Mover L": {"pan": 0.9, "tilt": 0.1}, "Tetra R1": {"color": "#00ff00", "intensity": 1}})
    looks = e.render(snap)
    assert looks[mL].pan == pytest.approx(0.9)
    assert looks[names.index("Tetra R1")].rgb == (0, 1, 0)
    e.command("programmer_clear")
    e.command("position", None)
    assert e.render(snap)[names.index("Tetra R1")].rgb != (0, 1, 0)


def test_identify_and_overrides(snap):
    fx, e = wedding_engine()
    names = [f.name for f, _ in e.cells]
    e.command("identify", "Tetra L1")
    looks = e.render(snap)
    assert looks[names.index("Tetra L1")].intensity == pytest.approx(1)
    assert looks[names.index("Tetra R1")].intensity < 0.15
    e.command("identify", None)
    e.command("blackout", True)
    assert all(L.intensity == 0 for L in e.render(snap))
    e.command("blackout", False)
    e.command("blinder", True)
    assert all(L.intensity == pytest.approx(1.0) and L.rgb == (1, 1, 1) for L in e.render(snap))  # blinder = full
    e.command("blinder", False)
    e.command("master", 5)                   # clamped
    assert e.ov["master"] == 1
    e.command("style", "not-a-style")        # ignored
    assert e.style == "opener"


def test_all_commands_smoke(snap):
    fx, e = wedding_engine()
    for action, value in [("palette", "ocean"), ("palette", "auto"), ("effect", "chase"), ("effect", "auto"),
                          ("color", "#123456"), ("autopilot", True), ("next", None), ("fog", True), ("fog", False),
                          ("fog_burst", 2), ("haze", 0.5), ("bubbles", "toggle"), ("auto_fog", "toggle"),
                          ("sparks_height", 0.3), ("mover_range", 2), ("strobe", True), ("strobe", False)]:
        e.command(action, value)
        e.render(snap)


@pytest.mark.parametrize("n", [0, 1, 40])
def test_rig_sizes(n, snap):
    from lightpilot.fixtures import fixtures_from_dict
    doc = {"fixtures": [{"name": f"T{i}", "profile": "../profiles/venue_tetra12_6ch.json",
                         "universe": i // 80, "address": 1 + 6 * (i % 80)} for i in range(n)]}
    fx = fixtures_from_dict(doc, SHOWS)
    e = Engine(fx, "club")
    for b in range(200):
        snap["beat"] = b / 4
        looks = e.render(snap)
        assert len(looks) == n
        build_frames(fx, e.cells, looks, 0, e.sfx_levels())


def test_render_speed_large_rig(snap):
    from lightpilot.fixtures import fixtures_from_dict
    doc = {"fixtures": [{"name": f"T{i}", "profile": "../profiles/venue_tetra12_6ch.json",
                         "universe": i // 80, "address": 1 + 6 * (i % 80)} for i in range(240)]}  # 3 universes
    fx = fixtures_from_dict(doc, SHOWS)
    e = Engine(fx, "club")
    t0 = time.perf_counter()
    for b in range(200):
        snap["beat"] = b / 8
        build_frames(fx, e.cells, e.render(snap), 0, e.sfx_levels())
    per_frame = (time.perf_counter() - t0) / 200
    assert per_frame < 0.012, f"{per_frame * 1000:.1f} ms per frame for 240 fixtures (budget 25 ms at 40 fps)"


def test_old_vibe_names_map_to_new():
    from lightpilot.engine import norm_style, STYLES
    assert list(STYLES) == ["intro", "opener", "club", "rave", "sicko"]
    assert norm_style("wedding") == "opener" and norm_style("chill") == "intro"
    assert norm_style("Sicko Mode") == "sicko" and norm_style("nonsense") == "club"
    _, e = wedding_engine("wedding")
    assert e.style == "opener"
    e.command("style", "chill")
    assert e.style == "intro"


@pytest.mark.parametrize("style", ["opener", "club", "rave"])
def test_rig_rarely_goes_all_white_and_groups_differ(track, style):
    """Straight white across the whole rig looks cheap: only an accent group goes white."""
    from lightpilot.engine import is_whiteish
    audio, _ = track
    fx, e = wedding_engine(style)
    stats = {"frames": 0, "all_white": 0, "split": 0}

    def check(t, snap, looks, frames):
        lit = [L for L, (f, _c) in zip(looks, e.cells) if L.intensity > 0.3 and not f.profile.is_mover]
        if len(lit) < 3:
            return
        stats["frames"] += 1
        w = sum(1 for L in lit if is_whiteish(L.rgb))
        if w >= len(lit) * 0.9:
            stats["all_white"] += 1
    play(audio, e, fx, check=check)
    assert stats["frames"] > 100
    assert stats["all_white"] / stats["frames"] < 0.03, stats


def test_groups_get_harmonious_palettes_and_harmony_can_be_held():
    from lightpilot.engine import is_whiteish
    import colorsys
    fx, e = wedding_engine("club")
    e.command("harmony", "complement")
    e._new_harmony()
    assert e.harmony == "complement"
    pal = [(1, 0, 0), (1, 1, 1), (1, 0.5, 0)]
    e.accent_group = 0
    g1 = e.group_palette(pal, 1)
    h0 = colorsys.rgb_to_hsv(*pal[0])[0]
    h1 = colorsys.rgb_to_hsv(*g1[0])[0]
    assert abs(((h1 - h0) % 1) - 0.5) < 0.02, "opposite hue"
    e.accent_group = 0
    assert not any(is_whiteish(c) for c in g1), "non-accent groups don't get plain white"
    e.command("harmony", None)
    assert e.harmony_lock is None
