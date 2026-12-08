"""What's playing in Serato DJ, from its local history (no plugins, no Serato settings to change).

Serato writes every session to ~/Music/_Serato_/History/Sessions/<n>.session as it plays. The file is
a list of chunks: a 4-byte tag, a 4-byte big-endian length, then data. Each track is an 'oent' chunk
holding one 'adat' chunk, which is a list of fields: 4-byte field id, 4-byte length, value. Strings are
UTF-16 big-endian, numbers are 4-byte big-endian integers. Serato appends updated copies of a track's
entry (same row id) as it is loaded, played and ejected, so entries are merged by row.

Field ids (from SSLScrobbler's SSLTrackAdat.xoup by Ben XO, MIT license):
  1 row, 2 full path, 6 title, 7 artist, 8 album, 9 genre, 15 bpm, 28 start time, 29 end time,
  31 deck, 45 play time, 50 played, 51 key, 53 updated at, 70 ejected
"""
from __future__ import annotations

import glob
import os
import struct
import threading
import time

SESSIONS = os.path.expanduser("~/Music/_Serato_/History/Sessions")
STRING_FIELDS = {2: "path", 3: "location", 4: "filename", 6: "title", 7: "artist", 8: "album", 9: "genre",
                 10: "length", 17: "comments", 19: "grouping", 20: "remixer", 21: "label", 22: "composer",
                 23: "year", 51: "key", 63: "player"}
INT_FIELDS = {1: "row", 15: "bpm", 28: "start", 29: "end", 31: "deck", 45: "playtime", 48: "session",
              50: "played", 53: "updated", 70: "ejected"}


def _chunks(buf: bytes, off: int = 0, end: int | None = None):
    end = len(buf) if end is None else end
    while off + 8 <= end:
        tag = buf[off:off + 4]
        (n,) = struct.unpack(">I", buf[off + 4:off + 8])
        if off + 8 + n > end:
            return                      # partly written (Serato is mid-write): ignore the tail
        yield tag, buf[off + 8:off + 8 + n]
        off += 8 + n


def _adat(data: bytes) -> dict:
    out, off = {}, 0
    while off + 8 <= len(data):
        fid, n = struct.unpack(">II", data[off:off + 8])
        val = data[off + 8:off + 8 + n]
        off += 8 + n
        if fid in STRING_FIELDS:
            out[STRING_FIELDS[fid]] = val.decode("utf-16-be", "ignore").rstrip("\x00").strip()
        elif fid in INT_FIELDS and len(val) == 4:
            out[INT_FIELDS[fid]] = struct.unpack(">I", val)[0]
        elif fid in INT_FIELDS and len(val) == 1:
            out[INT_FIELDS[fid]] = val[0]
    return out


def parse_into(rows: dict, order: list, buf: bytes) -> int:
    """Merge the complete chunks in buf into rows/order. Returns how many bytes were used
    (a chunk Serato is still writing is left for next time)."""
    off = 0
    for tag, data in _chunks(buf):
        off += 8 + len(data)
        if tag != b"oent":
            continue
        for t2, d2 in _chunks(data):
            if t2 != b"adat":
                continue
            e = _adat(d2)
            key = e.get("row", len(order) + 100000)
            if key not in rows:
                rows[key] = {}
                order.append(key)
            rows[key].update({k: v for k, v in e.items() if v not in ("", None)})
    return off


def parse_session(buf: bytes) -> list[dict]:
    """All tracks in a session, merged by row, in the order they first appeared."""
    rows, order = {}, []
    parse_into(rows, order, buf)
    return [rows[k] for k in order]


def now_playing(tracks: list[dict]) -> dict | None:
    """The track that's on air: started, not finished or ejected; the newest one when two are mixing."""
    live = [t for t in tracks if t.get("start") and not t.get("end") and not t.get("ejected")]
    played = [t for t in live if t.get("played")]
    pool = played or live
    if pool:
        return max(pool, key=lambda t: t.get("start", 0))
    done = [t for t in tracks if t.get("played")]
    return done[-1] if done else None


def latest_session(folder: str = SESSIONS) -> str | None:
    """Newest session file. One directory read (no stat per file in Python), so it stays cheap
    even with years of history."""
    best, best_t = None, -1.0
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.name.endswith(".session"):
                    t = e.stat().st_mtime
                    if t > best_t:
                        best, best_t = e.path, t
    except OSError:
        return None
    return best


# ------------------------------------------------------------------ genre -> vibe
_PEAK = ("edm", "house", "techno", "trance", "dubstep", "drum", "dnb", "d&b", "bass", "hardstyle", "electro",
         "big room", "festival", "trap", "rave", "garage", "jungle", "breaks", "moombah")
_CALM = ("ballad", "slow", "acoustic", "jazz", "classical", "ambient", "chill", "lounge", "soul", "singer",
         "folk", "easy", "piano", "love", "worship", "instrumental", "bossa", "lofi", "lo-fi")


def energy_for(genre: str | None, bpm: float | None) -> str:
    """calm | party | peak, from the genre tag and BPM."""
    g = (genre or "").lower()
    b = float(bpm or 0)
    if any(w in g for w in _CALM) or (0 < b < 84 and not any(w in g for w in ("hip", "rap", "trap", "reggaeton"))):
        return "calm"
    if any(w in g for w in _PEAK) and (b == 0 or b >= 118):
        return "peak"
    return "party"


def vibe_for(genre: str | None, bpm: float | None, base: str) -> str:
    """Pick a vibe for this song, staying in the family of the event's starting vibe."""
    return vibe_for_mood(energy_for(genre, bpm), base)


def vibe_for_mood(e: str, base: str) -> str:
    """calm / party / peak -> a vibe near the starting vibe (an Opener set never turns into a rave)."""
    from .engine import norm_style
    table = {
        "intro": {"calm": "intro", "party": "intro", "peak": "opener"},
        "opener": {"calm": "intro", "party": "opener", "peak": "opener"},
        "club": {"calm": "opener", "party": "club", "peak": "rave"},
        "rave": {"calm": "club", "party": "rave", "peak": "rave"},
        "sicko": {"calm": "rave", "party": "sicko", "peak": "sicko"},
    }
    return table[norm_style(base)][e]


class SeratoWatcher:
    """Follows the newest session file and calls on_track(track) when the on-air track changes.

    Kept light on purpose, because it runs next to Serato during a set: one stat per poll when
    nothing changed, a folder scan only when the folder changes (or every 30 s), and only the
    bytes Serato appended since last time are read and parsed."""

    def __init__(self, on_track, folder: str = SESSIONS, interval: float = 2.0):
        self.on_track, self.folder, self.interval = on_track, folder, interval
        self.track = None
        self.path = None
        self._sig = None             # (size, mtime) of the session file last time
        self._dir_mtime = None
        self._scanned = 0.0
        self._reset()
        self.running = False

    def _reset(self):
        self._rows, self._order, self._off, self._tail = {}, [], 0, b""

    def _current_path(self):
        try:
            dm = os.stat(self.folder).st_mtime
        except OSError:
            return None
        now = time.monotonic()
        if self.path is None or dm != self._dir_mtime or now - self._scanned > 30:
            self._dir_mtime, self._scanned = dm, now
            p = latest_session(self.folder)
            if p != self.path:
                self.path, self._sig = p, None
                self._reset()
        return self.path

    def poll(self):
        path = self._current_path()
        if not path:
            return None
        try:
            st = os.stat(path)
        except OSError:
            self.path = None
            return None
        sig = (st.st_size, st.st_mtime)
        if sig == self._sig:
            return self.track
        self._sig = sig
        with open(path, "rb") as f:
            if self._off and st.st_size >= self._off:
                f.seek(self._off - len(self._tail))
                if f.read(len(self._tail)) != self._tail:
                    self._reset()              # rewritten, not appended: start over
                    f.seek(0)
            else:
                self._reset()
                f.seek(0)
            start = f.tell()
            buf = f.read()
        used = parse_into(self._rows, self._order, buf)
        self._off = start + used
        if self._off:
            f_tail_from = max(0, used - 32)
            self._tail = buf[f_tail_from:used] if used else self._tail
        t = now_playing([self._rows[k] for k in self._order])

        def key(x):
            return (x or {}).get("row"), (x or {}).get("title")
        if t and key(t) != key(self.track):
            self.track = dict(t)
            self.on_track(self.track)
        elif t:
            self.track = dict(t)
        return self.track

    def start(self):
        if not os.path.isdir(self.folder):
            return False
        self.running = True

        def run():
            while self.running:
                try:
                    self.poll()
                except Exception:
                    pass        # a half-written file: try again next time
                time.sleep(self.interval)
        threading.Thread(target=run, daemon=True).start()
        return True
