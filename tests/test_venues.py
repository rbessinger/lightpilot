"""Shows and venues: save as, load live, venue rules beat settings, banned machines get nothing."""
import json
import os

from test_server import server, get, post  # noqa: F401


def test_venue_rules_and_shows(server, tmp_path):  # noqa: F811
    show, base, _osc, path = server
    show.settings_path = str(tmp_path / "settings.json")
    code, j = post(base + "/api/venue", {"name": "Ravenswood", "notes": "Smoke detectors", "fog": False,
                                         "haze": False, "strobe": "off", "master_max": 0.7})
    assert code == 200 and j["venue"]["fog"] is False
    e = show.engine
    assert e.limits == {"strobe": "off", "master_max": 0.7}
    e.command("fog_burst", 5)
    e.command("haze", 0.8)
    lv = e.sfx_levels()
    assert lv["fog"] == 0 and lv["haze"] == 0 and lv["fan"] == 0, "banned machines get no signal"
    assert json.load(open(path))["venue"]["name"] == "Ravenswood"
    st = json.loads(get(base + "/state")[2])
    assert st["venue"]["name"] == "Ravenswood" and "fog" in st["sfx"]["blocked"]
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
    assert show.venue()["name"] == "Ravenswood" and show.engine.blocked_sfx == {"fog", "haze"}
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
