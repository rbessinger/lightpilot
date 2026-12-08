"""Serato history: parsing, merging updates, on-air detection, genre vibes and the tempo hint."""
import os
import struct
import time

import numpy as np

from conftest import SNAP, SR, groove_audio
from lightpilot import serato
from lightpilot.audio import Analyzer


def chunk(tag: bytes, data: bytes) -> bytes:
    return tag + struct.pack(">I", len(data)) + data


def field(fid: int, val) -> bytes:
    data = val.encode("utf-16-be") if isinstance(val, str) else struct.pack(">I", val)
    return struct.pack(">II", fid, len(data)) + data


def entry(**kw) -> bytes:
    ids = {"row": 1, "title": 6, "artist": 7, "genre": 9, "bpm": 15, "start": 28, "end": 29, "deck": 31,
           "played": 50, "key": 51, "ejected": 70}
    return chunk(b"oent", chunk(b"adat", b"".join(field(ids[k], v) for k, v in kw.items())))


def session(*entries) -> bytes:
    return chunk(b"vrsn", "1.0/Serato Scratch LIVE Review".encode("utf-16-be")) + b"".join(entries)


def test_parse_merge_and_on_air():
    buf = session(
        entry(row=1, title="Opener", artist="A", genre="House", bpm=124, start=100, deck=1, played=1),
        entry(row=2, title="Next One", artist="B", genre="Hip-Hop", bpm=96, start=200, deck=2),
        entry(row=1, end=260),                            # Serato appends an update: track 1 finished
        entry(row=2, played=1),
    )
    tracks = serato.parse_session(buf)
    assert [t["title"] for t in tracks] == ["Opener", "Next One"]
    assert tracks[0]["end"] == 260 and tracks[0]["bpm"] == 124
    t = serato.now_playing(tracks)
    assert t["title"] == "Next One" and t["deck"] == 2 and t["genre"] == "Hip-Hop"


def test_half_written_file_is_ignored_safely():
    buf = session(entry(row=1, title="Whole", start=5, played=1))
    partial = buf + entry(row=2, title="Half", start=9, played=1)[:-7]
    assert serato.now_playing(serato.parse_session(partial))["title"] == "Whole"


def test_genre_vibes_stay_in_the_family():
    assert serato.vibe_for("Ballad", 70, "wedding") == "intro"    # old names still work
    assert serato.vibe_for("Tech House", 126, "opener") == "opener"      # an opener set never becomes a rave
    assert serato.vibe_for("Tech House", 126, "sicko") == "sicko"
    assert serato.vibe_for("Tech House", 126, "club") == "rave"
    assert serato.vibe_for("Hip-Hop", 92, "club") == "club"
    assert serato.vibe_for("Pop", 120, "club") == "club"
    assert serato.vibe_for(None, None, "club") == "club"


def test_watcher_finds_the_newest_session(tmp_path):
    seen = []
    w = serato.SeratoWatcher(seen.append, folder=str(tmp_path))
    (tmp_path / "1.session").write_bytes(session(entry(row=1, title="Old", start=1, played=1)))
    time.sleep(0.02)
    p = tmp_path / "2.session"
    p.write_bytes(session(entry(row=1, title="First", start=1, played=1)))
    assert w.poll()["title"] == "First"
    p.write_bytes(session(entry(row=1, title="First", start=1, played=1, end=9),
                          entry(row=2, title="Second", start=10, played=1)))
    os.utime(p, (time.time() + 5, time.time() + 5))
    w.poll()
    assert [t["title"] for t in seen] == ["First", "Second"]
    w.poll()
    assert len(seen) == 2, "no repeat when nothing changed"


def test_bpm_hint_fixes_half_time():
    an = Analyzer(SR)
    an.bpm_hint = 87.0
    audio = groove_audio(174, seconds=14)           # drum & bass: audio alone may read 87 or 174
    for i in range(0, len(audio), 512):
        an.feed(audio[i:i + 512])
    assert abs(an.bpm - 87) / 87 < 0.05 or abs(an.bpm - 174) / 174 < 0.05
    an.bpm_hint = 174.0
    an.bpm = 87.0
    for i in range(0, len(audio), 512):
        an.feed(audio[i:i + 512])
    assert abs(an.bpm - 174) / 174 < 0.05


def test_show_reacts_to_a_new_track(tmp_path):
    from lightpilot.app import Show
    from lightpilot.fixtures import load_patch
    from lightpilot.output import NullOutput
    from conftest import ROOT
    import shutil
    shutil.copytree(os.path.join(ROOT, "shows"), tmp_path / "shows")
    shutil.copytree(os.path.join(ROOT, "profiles"), tmp_path / "profiles")
    path = str(tmp_path / "shows" / "wedding_demo.json")
    show = Show(load_patch(path), NullOutput(), "wedding", show_path=path)
    show.apply_settings({**show.settings, "default_style": "wedding", "genre_vibe": True})
    show.engine.scenes[1]["song"] = "perfect"
    show.on_track({"row": 7, "title": "Perfect", "artist": "Ed Sheeran", "genre": "Pop Ballad", "bpm": 63})
    assert show.analyzer.bpm_hint == 63 and show.engine.style == "intro"
    assert show.engine.ov["scene"] == show.engine.scenes[1]["name"], "song-triggered cue fired"
    show.engine.command("release")
    show.on_track({"row": 7, "title": "Perfect", "artist": "Ed Sheeran", "genre": "Pop Ballad", "bpm": 63})
    assert show.engine.ov["scene"] is None, "fires once per play, not on every update"



def test_music_energy_moves_the_vibe_without_serato(tmp_path):
    import shutil
    from lightpilot.app import Show
    from lightpilot.fixtures import load_patch
    from lightpilot.output import NullOutput
    from conftest import ROOT
    shutil.copytree(os.path.join(ROOT, "shows"), tmp_path / "shows")
    shutil.copytree(os.path.join(ROOT, "profiles"), tmp_path / "profiles")
    path = str(tmp_path / "shows" / "wedding_demo.json")
    show = Show(load_patch(path), NullOutput(), "club", show_path=path)
    show.apply_settings({**show.settings, "default_style": "club", "genre_vibe": True, "audio_vibe": True})
    show.now = None
    show._audio_vibe({"mood": "peak", "silent_for": 0})
    assert show.engine.style == "rave"
    show._audio_vibe({"mood": "calm", "silent_for": 0})
    assert show.engine.style == "opener"
    show.now = {"title": "x"}                     # Serato knows the song: genre wins
    show._audio_vibe({"mood": "peak", "silent_for": 0})
    assert show.engine.style == "opener"
