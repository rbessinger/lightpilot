"""Look library (palettes, effects, movements) and fixture groups."""
import json
import random

import pytest

from conftest import SNAP
from lightpilot import library as lib
from lightpilot.engine import Engine, PALETTES
from lightpilot.fixtures import load_patch
from test_engine import wedding_engine, SHOWS
from test_server import server, get  # noqa: F401
import os


def test_library_is_big():
    assert len(lib.PALETTES) >= 200
    assert len(lib.EFFECTS) >= 150
    assert len(lib.MOVEMENTS) >= 120


def test_every_palette_is_valid_colour():
    for p in lib.PALETTES.values():
        assert 3 <= len(p["colors"]) <= 6, p["id"]
        for c in p["colors"]:
            assert len(c) == 3 and all(0 <= x <= 1 for x in c), p["id"]
        assert p["tags"], p["id"]


def test_old_palette_and_effect_names_still_work():
    for pid in ("sunset", "ocean", "neon", "fire", "royal", "tropical", "redbull", "warm"):
        assert pid in PALETTES
    _, e = wedding_engine()
    for eid in ("pulse", "chase", "alternate", "wave", "color_step", "split"):
        e.command("effect", eid)
        assert e.effect_lock == eid


@pytest.mark.parametrize("eid", list(lib.EFFECTS))
def test_every_effect_renders_sane_values(eid):
    eff = lib.EFFECTS[eid]
    for n in (1, 2, 4, 7):
        for beat in (0, 0.13, 1.5, 3.99, 17.25, 63.7):
            for i in range(n):
                inten, k, white = lib.effect_cell(eff, i, i / (n - 1) if n > 1 else 0.5, n, beat, beat / 2)
                assert 0 <= inten <= 1.0001 and 0 <= white <= 1 and k == k   # k is not NaN


def test_every_movement_stays_in_range():
    for mv in lib.MOVEMENTS.values():
        for beat in (0, 1.1, 7.7, 31.3):
            for i in range(4):
                p, t = lib.movement_cell(mv, i, i / 3, 4, beat, 1.0)
                assert 0 <= p <= 1 and 0 <= t <= 1


def test_autopilot_choices_fit_the_vibe():
    r = random.Random(3)
    for _ in range(60):
        pid = lib.pick_palette(r, "wedding", "groove")
        assert lib.PALETTES[pid]["tags"] & lib.STYLE_TAGS["wedding"][0]
        eid = lib.pick_effect(r, "chill", "groove", 4)
        assert lib.EFFECTS[eid]["energy"] <= 2
        calm = lib.pick_effect(r, "rave", "breakdown", 4)
        assert lib.EFFECTS[calm]["pattern"] in lib.CALM_PATTERNS, "no hard chases in a breakdown"
        assert lib.EFFECTS[lib.pick_effect(r, "wedding", "drop", 4)]["pattern"] not in ("pop", "lightning")
    drops = [lib.PALETTES[lib.pick_palette(r, "club", "drop")]["contrast"] for _ in range(40)]
    assert sum(drops) / len(drops) >= 0.5, "drops use high-contrast palettes"


def test_palette_pool_limits_autopilot():
    _, e = wedding_engine()
    e.command("palette_pool", "pastel")
    for _ in range(20):
        e._new_palette({"beat": 0})
        assert "pastel" in lib.PALETTES[e.palette]["tags"]
    e.command("palette_pool", None)
    assert e.palette_pool is None


def test_four_identical_lights_split_into_outer_and_inner():
    fx = load_patch(os.path.join(SHOWS, "tetra12_x4.json"))
    e = Engine(fx, "club")
    assert e.auto_groups
    names = {g["name"]: sorted(e.cells[i][0].name for i in g["cells"]) for g in e.groups}
    assert names == {"outer": ["Tetra L2", "Tetra R2"], "inner": ["Tetra L1", "Tetra R1"]}


def test_named_groups_are_respected():
    _, e = wedding_engine()
    assert not e.auto_groups
    assert sorted(g["name"] for g in e.groups) == ["mover", "wash"]


def test_groups_run_different_effects_and_colours():
    fx = load_patch(os.path.join(SHOWS, "tetra12_x4.json"))
    e = Engine(fx, "club")
    e.section = "groove"
    e._new_effect({"beat": 0})
    pats = {lib.EFFECTS[x]["pattern"] for x in e.group_fx}
    assert len(pats) == 2, "each group gets its own pattern"
    e.command("effect", "pulse.beat")
    looks = e.render({**SNAP, "beat": 40.0})
    outer = [looks[i].rgb for i in e.groups[0]["cells"]]
    inner = [looks[i].rgb for i in e.groups[1]["cells"]]
    assert outer != inner, "same effect, but colours are offset per group"


def test_movement_lock_and_auto():
    _, e = wedding_engine()
    e.command("movement", "circle.mirror.2")
    e.section = "groove"
    e._new_effect({"beat": 0})
    assert e.movement == "circle.mirror.2"
    e.command("movement", None)
    e._new_effect({"beat": 0})
    assert e.movement_lock is None


def test_looks_api_and_controls(server):  # noqa: F811
    show, base, _osc, _path = server
    code, _ct, body = get(base + "/api/looks")
    j = json.loads(body)
    assert code == 200 and len(j["palettes"]) >= 200 and len(j["effects"]) >= 150 and len(j["movements"]) >= 120
    assert get(base + "/api/palette/mainstage")[0] == 200 and show.engine.palette_lock == "mainstage"
    assert get(base + "/api/palette/auto")[0] == 200 and show.engine.palette_lock is None
    assert get(base + "/api/pool/wedding")[0] == 200 and show.engine.palette_pool == "wedding"
    assert get(base + "/api/pool/all")[0] == 200 and show.engine.palette_pool is None
    assert get(base + "/api/effect/comet.fast.out")[0] == 200 and show.engine.effect_lock == "comet.fast.out"
    assert get(base + "/api/movement/ballyhoo.spread.1")[0] == 200 and show.engine.movement_lock == "ballyhoo.spread.1"
    st = json.loads(get(base + "/state")[2])
    assert st["palette_name"] and st["groups"] and st["has_movers"]
    assert len(get(base + "/state")[2]) < 20000, "state stays small: the library is fetched once"


def test_one_group_with_movers_auto_splits_by_type(tmp_path):
    import shutil
    doc = json.load(open(os.path.join(SHOWS, "wedding_demo.json")))
    for f in doc["fixtures"]:
        f["group"] = "wash"
    shutil.copytree(os.path.join(SHOWS, "..", "profiles"), tmp_path / "profiles")
    (tmp_path / "shows").mkdir()
    path = tmp_path / "shows" / "x.json"
    path.write_text(json.dumps(doc))
    e = Engine(load_patch(str(path)), "club")
    names = {g["name"]: sorted(e.cells[i][0].name for i in g["cells"]) for g in e.groups}
    assert e.auto_groups and names == {"outer": ["Tetra L2", "Tetra R2"], "inner": ["Tetra L1", "Tetra R1"],
                                       "movers": ["Mover L", "Mover R"]}
