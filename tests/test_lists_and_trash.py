"""Cue and position editing, deleting and restoring shows, and the look director's pacing."""
import os
import shutil

import pytest

from conftest import ROOT, SNAP
from lightpilot.app import Show
from lightpilot.fixtures import load_patch
from lightpilot.output import NullOutput


@pytest.fixture
def show(tmp_path):
    shutil.copytree(os.path.join(ROOT, "shows"), tmp_path / "shows")
    shutil.copytree(os.path.join(ROOT, "profiles"), tmp_path / "profiles")
    path = str(tmp_path / "shows" / "wedding_demo.json")
    s = Show(load_patch(path), NullOutput(), "club", show_path=path)
    s.settings_path = str(tmp_path / "settings.json")
    return s


def test_edit_cues(show):
    e = show.engine
    names = [x["name"] for x in e.scenes]
    assert len(names) >= 2
    a, b = names[0], names[1]
    show.edit_list({"kind": "cue", "op": "rename", "name": a, "to": "Grand Entrance"})
    assert e.scenes[0]["name"] == "Grand Entrance"
    with pytest.raises(ValueError):
        show.edit_list({"kind": "cue", "op": "rename", "name": "Grand Entrance", "to": b})
    show.edit_list({"kind": "cue", "op": "move", "name": "Grand Entrance", "to": 1})
    assert e.scenes[1]["name"] == "Grand Entrance"
    show.edit_list({"kind": "cue", "op": "duplicate", "name": "Grand Entrance"})
    assert e.scenes[2]["name"] == "Grand Entrance copy"
    show.edit_list({"kind": "cue", "op": "set", "name": "Grand Entrance copy", "color": "#FF0088", "fade": 2.5})
    assert e.scenes[2]["color"] == "#ff0088" and e.scenes[2]["fade"] == 2.5
    show.edit_list({"kind": "cue", "op": "load", "name": "Grand Entrance"})
    assert e.programmer
    e.ov["scene"] = "Grand Entrance copy"
    show.edit_list({"kind": "cue", "op": "delete", "name": "Grand Entrance copy"})
    assert e.ov["scene"] is None and all(x["name"] != "Grand Entrance copy" for x in e.scenes)
    e.render(SNAP)


def test_delete_and_restore_shows(show):
    fn = show.new_show("Old Gig", "current")
    with pytest.raises(ValueError):
        show.delete_show(fn)                       # it's open
    show.load_show("wedding_demo.json")
    show.delete_show(fn)
    assert fn not in [x["file"] for x in show.list_shows()]
    gone = show.deleted_shows()
    assert gone and gone[0]["name"] == "old gig"
    back = show.restore_show(gone[0]["id"])
    assert back == fn and fn in [x["file"] for x in show.list_shows()]
    # built-in examples are hidden, not moved (updates would bring them back)
    show.delete_show("tetra12_x4.json")
    assert os.path.isfile(os.path.join(show.shows_folder(), "tetra12_x4.json"))
    assert "tetra12_x4.json" not in [x["file"] for x in show.list_shows()]
    show.restore_show("tetra12_x4.json")
    assert "tetra12_x4.json" in [x["file"] for x in show.list_shows()]


def test_looks_hold_for_phrases(show):
    """In a steady groove the look changes at most once per 16 beats (club), one layer at a time."""
    e = show.engine
    e.style = "club"
    snap = dict(SNAP, kick_present=True, since_kick=0.1, silent_for=0.0, bpm=128.0)
    changes, prev = [], None
    beat, t = 0.0, 0.0
    while beat < 200:
        snap.update(beat=beat, t=t)
        e.render(snap)
        key = (e.palette, tuple(e.group_fx), e.movement, e.color_phrase)
        if prev is not None and key != prev and e.section == "groove":
            changes.append(beat)
        prev = key
        beat += 0.05
        t += 0.05 * 60 / 128
    gaps = [b - a for a, b in zip(changes, changes[1:])]
    assert gaps and min(gaps) >= 15.5, gaps
