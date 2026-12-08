"""MIDI learn and dispatch, driven with message dicts (no hardware needed)."""
import json

from lightpilot import settings as settings_mod
from test_server import server, get, post  # noqa: F401


def note(n, vel=100, ch=0):
    return {"type": "note_on", "channel": ch, "note": n, "velocity": vel}


def test_learn_and_play(server, tmp_path):  # noqa: F811
    show, base, _osc, _path = server
    show.settings_path = str(tmp_path / "settings.json")
    m = show.midi
    code, j = post(base + "/api/midi/learn", {"action": "go"})
    assert j["learning"] == "go"
    m.handle(note(36))
    assert m.learning is None and m.maps == [{"key": ["note", 0, 36], "action": "go"}]
    assert json.load(open(show.settings_path))["midi"]["map"][0]["action"] == "go", "saved"
    m.handle(note(36))
    assert show.engine.ov["scene"] == show.engine.scenes[0]["name"], "pad fires GO"
    m.handle({"type": "note_off", "channel": 0, "note": 36, "velocity": 0})
    assert show.engine.ov["scene"] == show.engine.scenes[0]["name"], "release doesn't GO again"


def test_flash_buttons_and_faders(server, tmp_path):  # noqa: F811
    show, base, _osc, _path = server
    show.settings_path = str(tmp_path / "settings.json")
    m = show.midi
    m.learn("blinder"); m.handle(note(40))
    m.learn("master"); m.handle({"type": "control_change", "channel": 0, "control": 7, "value": 10})
    m.handle(note(40))
    assert show.engine.ov["blinder"]
    m.handle(note(40, vel=0))                     # note on with velocity 0 = release
    assert not show.engine.ov["blinder"], "flash mode: off on release"
    m.handle({"type": "control_change", "channel": 0, "control": 7, "value": 64})
    assert abs(show.engine.ov["master"] - 64 / 127) < 1e-6
    st = json.loads(get(base + "/api/midi")[2])
    assert {x["action"] for x in st["map"]} == {"blinder", "master"} and st["last"]["text"] == "CC 7 (ch 1)"
    post(base + "/api/midi/clear", {"action": "blinder"})
    assert [x["action"] for x in m.maps] == ["master"]


def test_relearning_moves_the_mapping(server, tmp_path):  # noqa: F811
    show, base, _osc, _path = server
    show.settings_path = str(tmp_path / "settings.json")
    m = show.midi
    m.learn("go"); m.handle(note(1))
    m.learn("back"); m.handle(note(1))            # same pad, new job: old mapping is replaced
    assert m.maps == [{"key": ["note", 0, 1], "action": "back"}]


def test_settings_validate_midi():
    s = settings_mod.validate({"midi": {"port": "", "map": [{"key": ["note", 0, 1], "action": "go"}, {"bad": 1}]}})
    assert s["midi"] == {"port": None, "map": [{"key": ["note", 0, 1], "action": "go"}]}



def test_cues_and_positions_can_be_mapped_and_deck_layout_validates():
    from lightpilot.midi import valid_action, kind_of
    from lightpilot import settings as settings_mod
    assert valid_action("cue:First dance") and valid_action("pos:Home") and not valid_action("cue:") and not valid_action("nope")
    assert kind_of("cue:x") == "button" and kind_of("master") == "fader"
    d = settings_mod.validate({"deck": {"model": "mini", "keys": {"0": "go", "5": "blinder", "9": "too_far", "x": "bad"}}})["deck"]
    assert d == {"model": "mini", "keys": {"0": "go", "5": "blinder"}}
