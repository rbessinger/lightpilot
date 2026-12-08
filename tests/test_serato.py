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
    w._parsed_at = 0                      # skip the 3 s read throttle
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


def test_watcher_stays_light_with_long_history_and_reads_only_new_bytes(tmp_path, monkeypatch):
    for i in range(1500):                                   # years of old sessions
        (tmp_path / f"{i}.session").write_bytes(session(entry(row=1, title=f"Old {i}", start=1, played=1, end=2)))
    old = time.time() - 3600
    for i in range(1500):
        os.utime(tmp_path / f"{i}.session", (old, old))
    live = tmp_path / "9999.session"
    body = session(*[entry(row=r, title=f"T{r}", start=r, played=1, end=r + 1) for r in range(1, 400)])
    live.write_bytes(body)
    seen = []
    w = serato.SeratoWatcher(seen.append, folder=str(tmp_path))
    w.poll()
    reads = []
    real_open = open

    def counting_open(path, mode="r", *a, **k):
        f = real_open(path, mode, *a, **k)
        if "b" in mode:
            orig = f.read
            def rd(n=-1):
                b = orig(n)
                reads.append(len(b))
                return b
            f.read = rd
        return f
    import builtins
    monkeypatch.setattr(builtins, "open", counting_open)
    t0 = time.perf_counter()
    for _ in range(50):
        w.poll()                                            # nothing changed
    assert (time.perf_counter() - t0) / 50 < 0.005, "an idle poll must be nearly free"
    assert reads == [], "no file reads while nothing changes"
    with real_open(live, "ab") as f:                       # Serato appends the next track
        f.write(entry(row=400, title="New one", start=500, played=1))
    w._parsed_at = 0
    w.poll()
    assert seen[-1]["title"] == "New one"
    # Serato fills in an entry it wrote earlier (loaded, then played): same size, in place
    data = bytearray(real_open(live, "rb").read())
    w._parsed_at = 0
    data += entry(row=401, title="Loaded", start=0, played=0)
    real_open(live, "wb").write(bytes(data))
    w.poll()
    assert seen[-1]["title"] == "New one"
    data = data[:len(data) - len(entry(row=401, title="Loaded", start=0, played=0))] + entry(row=401, title="Loaded", start=900, played=1)
    real_open(live, "wb").write(bytes(data))
    os.utime(live, (time.time() + 9, time.time() + 9))
    w._parsed_at = 0
    w.poll()
    assert seen[-1]["title"] == "Loaded", "in-place updates are seen"
