"""Shows and venues: save as, load live, venue rules beat settings, banned machines get nothing."""
import json
import os

from test_server import server, get, post  # noqa: F401


def test_venue_rules_and_shows(server, tmp_path):  # noqa: F811
    show, base, _osc, path = server
    show.settings_path = str(tmp_path / "settings.json")
    code, j = post(base + "/api/venue", {"name": "Grand Ballroom", "notes": "Smoke detectors", "fog": False,
                                         "haze": False, "strobe": "off", "master_max": 0.7})
    assert code == 200 and j["venue"]["fog"] is False
    e = show.engine
    assert e.limits == {"strobe": "off", "master_max": 0.7}
    e.command("fog_burst", 5)
    e.command("haze", 0.8)
    lv = e.sfx_levels()
    assert lv["fog"] == 0 and lv["haze"] == 0 and lv["fan"] == 0, "banned machines get no signal"
    assert json.load(open(path))["venue"]["name"] == "Grand Ballroom"
    st = json.loads(get(base + "/state")[2])
    assert st["venue"]["name"] == "Grand Ballroom" and "fog" in st["sfx"]["blocked"]
    # settings can be stricter than the venue, never looser
    post(base + "/api/settings", {"master_max": 0.4, "strobe_limit": "full"})
    assert e.limits == {"strobe": "off", "master_max": 0.4}

    # save as a new venue, then go back to the first show: the rules travel with each show
    code, j = post(base + "/api/shows/saveas", {"name": "Backyard Party"})
    assert code == 200 and j["file"] == "backyard_party.json"
    post(base + "/api/venue", {"name": "Backyard", "fog": True, "haze": True, "strobe": "", "master_max": None})
    assert show.engine.limits["strobe"] == "full"
    code, j = post(base + "/api/shows/load", {"file": os.path.basename(path)})
    assert code == 200
    assert show.venue()["name"] == "Grand Ballroom" and show.engine.blocked_sfx == {"fog", "haze"}
    assert json.load(open(show.settings_path))["last_show"] == os.path.basename(path)
    names = {x["file"]: x for x in json.loads(get(base + "/api/shows")[2])["shows"]}
    assert names["backyard_party.json"]["venue"] == "Backyard" and names[os.path.basename(path)]["current"]
    assert post(base + "/api/shows/saveas", {"name": "Backyard Party"})[0] == 400, "no overwriting"


def test_rig_save_keeps_safety_limits(server, tmp_path):  # noqa: F811
    show, base, _osc, _path = server
    show.settings_path = str(tmp_path / "settings.json")
    post(base + "/api/settings", {"strobe_limit": "off"})
    rig = json.loads(get(base + "/api/rig")[2])
    assert post(base + "/api/rig", rig)[0] == 200
    assert show.engine.limits["strobe"] == "off", "saving the rig used to reset this"


def test_co2_blast_hold_cutoff_auto_and_venue_block():
    import time as _t
    from lightpilot import engine as eng_mod
    from test_engine import wedding_engine
    from lightpilot.fixtures import load_profile, Fixture
    import os
    from conftest import ROOT
    _, e = wedding_engine("club")
    e.command("co2_burst", 0.3)
    assert e.sfx_levels()["co2"] == 1.0
    _t.sleep(0.35)
    assert e.sfx_levels()["co2"] == 0.0
    e.command("co2", True)
    e.sfx["co2_hold_since"] -= eng_mod.CO2_MAX_HOLD + 1          # held too long: cuts out on its own
    assert e.sfx_levels()["co2"] == 0.0 and not e.sfx["co2_hold"]
    e.command("co2", True)
    e.command("blackout", True)
    assert e.sfx_levels()["co2"] == 0.0, "blackout stops CO2"
    e.command("blackout", False)
    e.command("stop")
    assert e.sfx_levels()["co2"] == 0.0
    e.command("co2_burst", 2)
    e.blocked_sfx = {"co2"}
    assert e.sfx_levels()["co2"] == 0.0, "venue said no"
    prof = load_profile(os.path.join(ROOT, "profiles", "generic_co2_jet_1ch.json"))
    assert prof.sfx == ["co2"] and prof.kind == "sfx"


def test_new_show_empty_copy_and_new_venue(tmp_path):
    import shutil, os
    from lightpilot.app import Show
    from lightpilot.fixtures import load_patch
    from lightpilot.output import NullOutput
    from conftest import ROOT, SNAP
    shutil.copytree(os.path.join(ROOT, "shows"), tmp_path / "shows")
    shutil.copytree(os.path.join(ROOT, "profiles"), tmp_path / "profiles")
    path = str(tmp_path / "shows" / "wedding_demo.json")
    show = Show(load_patch(path), NullOutput(), "club", show_path=path)
    fn = show.new_show("Blank Room", "empty")
    assert fn == "blank_room.json" and show.fixtures == [] and show.engine.scenes == []
    show.engine.render(SNAP)                                  # an empty rig still runs
    show.load_show("wedding_demo.json")
    n = len(show.fixtures)
    fn = show.new_show("Grand Ballroom", "current", venue="The Grand Ballroom")
    assert len(show.fixtures) == n and show.venue()["name"] == "The Grand Ballroom" and show.venue()["fog"] is True
    assert len(show.engine.scenes) > 0
    fn = show.new_show("From demo", "wedding_demo.json")
    assert len(show.fixtures) == n
    import pytest
    with pytest.raises(ValueError):
        show.new_show("Grand Ballroom", "empty")
