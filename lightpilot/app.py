"""LightPilot: autonomous, music-driven DMX lighting.

    python3 -m lightpilot --patch shows/tetra12_x4.json --output enttec

Open the printed URL on your phone (same Wi-Fi) for the controller and live preview.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import math
import os
import socket
import struct
import urllib.parse
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

from .audio import Analyzer, LinkClock, start_input
from . import library as lib
from . import updater
from . import settings as settings_mod
from . import serato
from . import builder
from .midi import Midi
from .engine import Engine, PALETTES, STYLES, STYLE_LABELS, STYLE_ALIASES, norm_style, PERF_DEFAULTS, SFX_DEFAULTS, STROBE_PATTERNS
import copy
import re
from .fixtures import load_patch, fixtures_from_dict, scan_library
from .output import build_frames, make_output, Router

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PROFILES = os.path.join(ROOT, "profiles")
STATIC = os.path.join(HERE, "static")
CTYPES = {".js": "text/javascript", ".html": "text/html; charset=utf-8", ".css": "text/css",
          ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain"}


class Show:
    def __init__(self, fixtures, output, style="club", show_path=None):
        self.fixtures = fixtures
        self.show_path = show_path
        self.doc = {}
        if show_path:
            with open(show_path) as f:
                self.doc = json.load(f)
        self.analyzer = Analyzer()
        self.engine = Engine(fixtures, style)
        self.engine.scenes = self.doc.get("scenes", [])
        self.engine.positions = self.doc.get("positions", [])
        self.engine.set_perf(self.doc.get("performance", {}))
        self.engine.sfx_set(self.doc.get("sfx_settings", {}))
        self.output = output
        self.looks = []
        self.frames = {}
        self.running = True
        self.t0 = time.monotonic()
        self._out_ready = threading.Event()
        self.output_ok = True
        self.settings = dict(settings_mod.DEFAULTS)
        self.settings_path = settings_mod.PATH
        self.web_port = 8080
        self.stream = None
        self.raw = {}                 # channel tester: {(universe, 0-based address): value}
        self.usb_output = output      # the USB interface (or preview), even when universes are routed elsewhere
        self.midi = Midi(self)
        self.now = None               # the track on air in Serato
        self.clients = {}             # devices using the web pages: ip -> {ua, role, page, seen}
        self._state_lock = threading.Lock()
        self.song_cues_fired = set()

    # ---------------------------------------------------------------- global settings + audio input
    def apply_settings(self, s: dict, reopen_audio=False):
        """Apply global settings live. Returns the validated settings."""
        s = settings_mod.validate(s)
        old = getattr(self, "settings", {})
        self.settings = s
        self.analyzer.gain = s["gain"]
        self.analyzer.auto_gain = bool(s.get("auto_gain", True))
        self.engine.predict_drops = bool(s.get("predict_drops", False))
        self.engine.pre_drop = s.get("pre_drop", "none")
        self.engine.look_hold_beats = int(s.get("look_hold", 0) or 0)
        self.analyzer.gate_db = s["gate_db"]
        self.apply_limits()
        self.engine.ov["mover_range"] = s["mover_range"]
        if s.get("routes") != old.get("routes", {}):
            self.set_routes(s.get("routes") or {})
        try:
            self.midi.configure(s["midi"])
        except Exception as ex:
            print(f"MIDI: {ex}")
        w = getattr(self, "serato", None)
        if old and s["serato"] != old.get("serato"):
            if s["serato"] and not (w and w.running):
                self.serato = serato.SeratoWatcher(self.on_track)
                self.serato.start()
            elif not s["serato"] and w:
                w.running = False
                self.now = None
                self.analyzer.bpm_hint = None
        if reopen_audio and s["audio_input"] != old.get("audio_input") and getattr(self, "audio_live", False):
            self.open_input(s["audio_input"])
        return s

    # ---------------------------------------------------------------- shows and venues
    STROBE_ORDER = ("full", "gentle", "off")

    def venue(self) -> dict:
        return validate_venue(self.doc.get("venue", {}))

    def apply_limits(self):
        """Settings and the venue's rules together: the stricter one wins."""
        v, s = self.venue(), self.settings
        strobe = max(s["strobe_limit"], v["strobe"] or "full", key=self.STROBE_ORDER.index)
        self.engine.limits.update(strobe=strobe, master_max=min(s["master_max"], v["master_max"] or 1.0))
        self.engine.blocked_sfx = {m for m in ("fog", "haze", "sparks", "bubbles", "co2") if not v[m]}

    BUILTIN_SHOWS = ("tetra12_x4.json", "wedding_demo.json")    # ship with LightPilot (kept in git)

    def shows_folder(self) -> str:
        return os.path.dirname(os.path.abspath(self.show_path)) if self.show_path else os.path.join(ROOT, "shows")

    def list_shows(self) -> list:
        folder = self.shows_folder()
        hidden = set(self.settings.get("hidden_shows", []) if hasattr(self, "settings") else [])
        out = []
        for fn in sorted(os.listdir(folder)):
            if not fn.endswith(".json") or fn in hidden:
                continue
            full = os.path.join(folder, fn)
            try:
                with open(full) as f:
                    d = json.load(f)
            except (OSError, ValueError):
                continue
            out.append({"file": fn, "name": d.get("name") or fn[:-5].replace("_", " "),
                        "venue": (d.get("venue") or {}).get("name", ""), "fixtures": len(d.get("fixtures", [])),
                        "cues": len(d.get("scenes", [])), "modified": os.path.getmtime(full),
                        "current": os.path.abspath(full) == os.path.abspath(self.show_path or "")})
        return out

    def delete_show(self, fn: str):
        """Delete a show (and the venue saved in it). Never the open one. Your own shows go to
        shows/.trash so they can be restored; the built-in examples are hidden instead, because
        updates would bring them back."""
        fn = os.path.basename(fn or "")
        folder = self.shows_folder()
        path = os.path.join(folder, fn)
        if not fn.endswith(".json") or not os.path.isfile(path):
            raise ValueError(f"no show called {fn!r}")
        if os.path.abspath(path) == os.path.abspath(self.show_path or ""):
            raise ValueError("that show is open: load another show first, then delete this one")
        if fn in self.BUILTIN_SHOWS:
            self.settings["hidden_shows"] = sorted(set(self.settings.get("hidden_shows", [])) | {fn})
        else:
            trash = os.path.join(folder, ".trash")
            os.makedirs(trash, exist_ok=True)
            os.replace(path, os.path.join(trash, f"{fn[:-5]}~{time.strftime('%Y%m%d-%H%M%S')}.json"))
        if self.settings.get("last_show") == fn:
            self.settings["last_show"] = os.path.basename(self.show_path or "") or None
        settings_mod.save(self.settings, self.settings_path)

    def deleted_shows(self) -> list:
        folder, out = self.shows_folder(), []
        for fn in self.settings.get("hidden_shows", []):
            if os.path.isfile(os.path.join(folder, fn)):
                out.append({"id": fn, "name": fn[:-5].replace("_", " "), "deleted": None})
        trash = os.path.join(folder, ".trash")
        if os.path.isdir(trash):
            for fn in sorted(os.listdir(trash), reverse=True):
                if fn.endswith(".json") and "~" in fn:
                    base, stamp = fn[:-5].rsplit("~", 1)
                    out.append({"id": ".trash/" + fn, "name": base.replace("_", " "), "deleted": stamp})
        return out

    def restore_show(self, ident: str) -> str:
        folder = self.shows_folder()
        ident = str(ident or "")
        if ident in self.settings.get("hidden_shows", []):
            self.settings["hidden_shows"] = [x for x in self.settings["hidden_shows"] if x != ident]
            settings_mod.save(self.settings, self.settings_path)
            return ident
        fn = os.path.basename(ident)
        src = os.path.join(folder, ".trash", fn)
        if not ident.startswith(".trash/") or "~" not in fn or not os.path.isfile(src):
            raise ValueError("that deleted show isn't there any more")
        base = fn[:-5].rsplit("~", 1)[0]
        dest, k = os.path.join(folder, base + ".json"), 2
        while os.path.exists(dest):
            dest, k = os.path.join(folder, f"{base}_{k}.json"), k + 1
        os.replace(src, dest)
        return os.path.basename(dest)

    def edit_list(self, d: dict) -> dict:
        """Rename, reorder, recolour, duplicate, delete or re-time cues and positions."""
        kind = d.get("kind", "cue")
        e = self.engine
        items = e.scenes if kind == "cue" else e.positions
        op, name = d.get("op"), str(d.get("name") or "")
        idx = next((i for i, x in enumerate(items) if x["name"] == name), None)
        if idx is None:
            raise ValueError(f"no {kind} named {name!r}")
        item = items[idx]
        names = {x["name"] for x in items}

        def free(base):
            n, k = base, 2
            while n in names:
                n, k = f"{base} {k}", k + 1
            return n
        if op == "rename":
            new = str(d.get("to") or "").strip()[:60]
            if not new:
                raise ValueError("give it a name")
            if new != name and new in names:
                raise ValueError(f"there's already a {kind} called {new!r}")
            item["name"] = new
            if kind == "cue" and e.ov["scene"] == name:
                e.ov["scene"] = new
            if kind == "position" and e.ov["position"] == name:
                e.ov["position"] = new
        elif op == "move":
            to = max(0, min(len(items) - 1, int(d.get("to", idx))))
            items.insert(to, items.pop(idx))
        elif op == "duplicate":
            items.insert(idx + 1, {**copy.deepcopy(item), "name": free(name + " copy")})
        elif op == "delete":
            items.pop(idx)
            if kind == "cue" and e.ov["scene"] == name:
                e.ov["scene"] = None
            if kind == "position" and e.ov["position"] == name:
                e.ov["position"] = None
        elif op == "set":
            if "color" in d:
                c = str(d["color"] or "")
                if re.fullmatch(r"#[0-9a-fA-F]{6}", c):
                    item["color"] = c.lower()
                else:
                    item.pop("color", None)
            if kind == "cue" and "fade" in d:
                item["fade"] = max(0.0, min(30.0, float(d["fade"])))
            for k in ("note", "song"):
                if kind == "cue" and k in d:
                    v = str(d[k] or "").strip()[:300]
                    if v:
                        item[k] = v
                    else:
                        item.pop(k, None)
        elif op == "load":
            # into the programmer, to change in Rig Studio and record again under the same name
            prog = {}
            for f, o in (item.get("looks") or {}).items():
                prog[f] = {"color": o.get("color", "#ffffff"), "intensity": o.get("intensity", 1.0)}
            for f, o in (item.get("positions") or item.get("pan_tilt") or {}).items():
                prog.setdefault(f, {}).update(pan=o["pan"], tilt=o["tilt"])
            e.programmer = prog
        else:
            raise ValueError(f"unknown op {op!r}")
        if kind == "cue":
            e.cue_index = min(e.cue_index, len(items) - 1)
        self.doc["scenes" if kind == "cue" else "positions"] = items
        if self.show_path:
            self.save()
        return {"ok": True, "items": items}

    def load_show(self, fn: str):
        """Switch to another show file live (rig, cues, positions, button and SFX settings, venue rules)."""
        folder = os.path.dirname(os.path.abspath(self.show_path)) if self.show_path else os.path.join(ROOT, "shows")
        path = os.path.normpath(os.path.join(folder, os.path.basename(fn)))
        with open(path) as f:
            doc = json.load(f)
        fixtures_from_dict(doc, folder)                   # validate before touching anything
        self.show_path, self.doc = path, {}
        self.apply_rig(doc, save=False)
        e = self.engine
        e.perf = copy.deepcopy(PERF_DEFAULTS)
        e.set_perf(doc.get("performance", {}))
        e.sfx_cfg = copy.deepcopy(SFX_DEFAULTS)
        e.sfx_set(doc.get("sfx_settings", {}))
        e.ov["scene"] = None
        e.cue_index = -1
        self.apply_limits()
        self.settings["last_show"] = os.path.basename(path)
        settings_mod.save(self.settings, self.settings_path)
        print(f"Show loaded: {os.path.basename(path)}")

    def save_show_as(self, name: str) -> str:
        name = (name or "").strip()
        slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        if not slug:
            raise ValueError("give it a name, e.g. the venue")
        folder = os.path.dirname(os.path.abspath(self.show_path)) if self.show_path else os.path.join(ROOT, "shows")
        path = os.path.join(folder, slug + ".json")
        if os.path.exists(path):
            raise ValueError(f"there's already a show called {slug}.json")
        self.doc = {**self.rig_doc_raw(), "name": name}
        self.show_path = path
        self.save()
        self.settings["last_show"] = os.path.basename(path)
        settings_mod.save(self.settings, self.settings_path)
        return os.path.basename(path)

    def new_show(self, name: str, start: str = "empty", venue: str | None = None) -> str:
        """Make a new show file and switch to it.
        start: "empty" (no fixtures), "current" (this show's rig, cues and positions) or another show's file."""
        name = (name or "").strip()
        slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        if not slug:
            raise ValueError("give it a name")
        folder = os.path.dirname(os.path.abspath(self.show_path)) if self.show_path else os.path.join(ROOT, "shows")
        path = os.path.join(folder, slug + ".json")
        if os.path.exists(path):
            raise ValueError(f"there's already a show called {slug}.json")
        if start == "current":
            doc = copy.deepcopy(self.rig_doc_raw())
        elif start == "empty":
            doc = {"stage": copy.deepcopy(self.doc.get("stage", {"width": 10, "depth": 6, "height": 4})),
                   "fixtures": [], "scenes": [], "positions": []}
        else:
            src = os.path.normpath(os.path.join(folder, os.path.basename(start)))
            with open(src) as f:
                doc = json.load(f)
        doc["name"] = name
        doc["venue"] = validate_venue({"name": venue if venue is not None else (doc.get("venue") or {}).get("name", "")})
        fixtures_from_dict(doc, folder)                    # make sure it loads before writing it
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(doc, f, indent=1)
        os.replace(tmp, path)
        self.load_show(os.path.basename(path))
        return os.path.basename(path)

    def rig_doc_raw(self) -> dict:
        d = dict(self.doc)
        d["scenes"], d["positions"] = self.engine.scenes, self.engine.positions
        d["performance"], d["sfx_settings"] = self.engine.perf, self.engine.sfx_cfg
        return d

    def set_routes(self, routes: dict):
        """Send each universe where Settings says (USB / Art-Net / sACN). Empty = all to the USB interface."""
        usb = getattr(self, "usb_output", None) or self.output
        self.usb_output = usb
        old = self.output
        self.output = Router(routes, usb=usb) if routes else usb
        self.output_ok = True
        if old is not usb and old is not self.output and isinstance(old, Router):
            old.close()
        self._out_ready.set()

    def reconnect_usb(self) -> str:
        """Reopen the USB interface, or find one plugged in after LightPilot started (or switch type)."""
        from .output import NullOutput
        usb = getattr(self, "usb_output", None) or self.output
        kind = getattr(self, "output_kind", "auto")
        want = self.settings.get("usb_type", "auto")
        if kind in ("auto", "usb") and (isinstance(usb, NullOutput) or want != getattr(self, "usb_type_open", "auto")):
            new = make_output(kind if want == "auto" else want)
            if not isinstance(new, NullOutput) or isinstance(usb, NullOutput):
                try:
                    usb.close()
                except Exception:
                    pass
                self.usb_output, self.usb_type_open = new, want
                if not isinstance(self.output, Router):
                    self.output = new
                self.set_routes(self.settings.get("routes") or {})
        elif hasattr(self.output, "reopen"):
            self.output.reopen()
        self.output_ok = True
        return self.output.name

    def on_track(self, t: dict):
        """Serato put a new track on air."""
        self.now = {k: t.get(k) for k in ("title", "artist", "genre", "bpm", "key", "deck", "row")}
        bpm = t.get("bpm")
        self.analyzer.bpm_hint = float(bpm) if bpm else None
        s = self.settings
        if s.get("genre_vibe"):
            base = norm_style(s["default_style"])
            v = serato.vibe_for(t.get("genre"), bpm, base)
            if v != self.engine.style:
                self.engine.command("style", v)
        # cues that wait for a song (run of show): fire once per play
        title = f'{t.get("artist", "")} - {t.get("title", "")}'.lower()
        for cue in self.engine.scenes:
            want = (cue.get("song") or "").strip().lower()
            fired = (cue["name"], t.get("row"))
            if want and want in title and fired not in self.song_cues_fired:
                self.song_cues_fired.add(fired)
                self.engine.command("cue", cue["name"])
        print(f"Now playing: {t.get('artist', '?')} - {t.get('title', '?')} ({t.get('genre', '')}, {bpm or '?'} BPM)")

    @staticmethod
    def list_inputs():
        try:
            import sounddevice as sd
            default = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else None
            return [{"name": d["name"], "channels": d["max_input_channels"], "default": i == default}
                    for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
        except Exception:
            return []

    def open_input(self, name=None):
        """Open (or switch to) an audio input by name. None = Serato Virtual Audio if present, else default."""
        import sounddevice as sd
        old = getattr(self, "stream", None)
        if old is not None:
            try:
                old.stop()
                old.close()
            except Exception:
                pass
            self.stream = None
        dev = None
        devices = list(enumerate(sd.query_devices()))
        if name:
            dev = next((i for i, d in devices if d["name"] == name and d["max_input_channels"] > 0), None)
            if dev is None:
                print(f"Audio input '{name}' not found; using automatic choice")
        if dev is None:
            dev = next((i for i, d in devices if "serato" in d["name"].lower() and d["max_input_channels"] > 0), None)
        self.stream = start_input(self.analyzer, dev)
        self.input_name = sd.query_devices(dev, "input")["name"]
        self.audio_live = True
        self.engine.warning = "" if self.engine.warning.startswith("No audio input") else self.engine.warning
        print(f"Listening to: {self.input_name}")
        return self.input_name

    def apply_rig(self, doc: dict, save=True):
        """Validate a rig from Rig Studio, swap it in live, and save it to the show file."""
        base = os.path.dirname(os.path.abspath(self.show_path)) if self.show_path else ROOT
        fixtures = fixtures_from_dict(doc, base)      # raises ValueError on conflicts
        old = self.engine
        eng = Engine(fixtures, old.style)
        eng.ov.update({k: v for k, v in old.ov.items() if k not in ("scene", "identify")})
        eng.palette, eng.palette_lock, eng.effect_lock = old.palette, old.palette_lock, old.effect_lock
        eng.palette_pool, eng.movement_lock, eng.movement = old.palette_pool, old.movement_lock, old.movement
        if eng.effect_lock:
            eng.group_fx = [eng.effect_lock] * len(eng.groups)
        names = {f.name for f in fixtures}
        eng.programmer = {k: v for k, v in old.programmer.items() if k in names}
        eng.scenes = doc.get("scenes", old.scenes)
        eng.positions = doc.get("positions", old.positions)
        eng.sfx = old.sfx
        eng.perf, eng.bump_until, eng.bo_level, eng.last_bpm = old.perf, old.bump_until, old.bo_level, old.last_bpm
        eng.sfx_cfg = old.sfx_cfg
        eng.limits, eng.blocked_sfx = dict(old.limits), set(old.blocked_sfx)
        eng.manual_groups = dict(getattr(old, "manual_groups", {}))
        if getattr(old, "harmony_lock", None):
            eng.harmony_lock = eng.harmony = old.harmony_lock
        self.doc = {**self.doc, **doc, "scenes": eng.scenes, "positions": eng.positions, "performance": eng.perf,
                    "sfx_settings": eng.sfx_cfg}
        # blank channels that are no longer patched (sent by the output thread, never from here)
        self.frames = {uni: bytes(512) for uni in self.frames}
        self._out_ready.set()
        self.fixtures, self.engine = fixtures, eng
        if save and self.show_path:
            self.save()

    def save(self):
        tmp = self.show_path + ".tmp"
        if os.path.exists(self.show_path):
            os.replace(self.show_path, self.show_path + ".bak")
        with open(tmp, "w") as f:
            json.dump(self.doc, f, indent=2)
        os.replace(tmp, self.show_path)

    def rig_doc(self):
        """Current rig for Rig Studio, with profile details resolved."""
        out = dict(self.doc)
        out["fixtures"] = []
        for f in self.fixtures:
            out["fixtures"].append({
                "name": f.name, "profile": f.profile_path, "mode": f.mode, "universe": f.universe,
                "address": f.address, "x": f.x, "y": f.y, "z": f.z, "aim": f.aim, "yaw": f.yaw,
                "beam": f.beam, "group": f.group,
                "footprint": f.profile.footprint, "cells": f.profile.cells,
                "label": f"{f.profile.manufacturer} {f.profile.name}" + (f" [{f.profile.mode}]" if f.profile.mode else ""),
                "roles": [c.role for c in f.profile.channels], "mover": f.profile.is_mover,
                "light": f.profile.is_light, "sfx": f.profile.sfx,
                "kind": f.profile.kind, "beam_range": f.profile.beam_range, "pan_range": f.profile.pan_range,
                "tilt_range": f.profile.tilt_range, "gobo": f.profile.gobo, "prism": f.profile.prism,
                "zoom": bool(f.profile.zoom_range) or f.profile.has("zoom"),
                "hung": f.hung, "auto_beam": f.auto_beam, "fx_rules": f.fx_rules, "invert_pan": f.invert_pan, "invert_tilt": f.invert_tilt,
                "pan_min": f.pan_min, "pan_max": f.pan_max, "tilt_min": f.tilt_min, "tilt_max": f.tilt_max,
                "channels": [{"label": c.label, "role": c.role, "cell": c.cell} for c in f.profile.channels],
                "maker": f.profile.manufacturer, "model": f.profile.name, "profile_mode": f.profile.mode,
                "note": getattr(f.profile, "note", ""),
            })
        out["scenes"] = self.engine.scenes
        out["positions"] = self.engine.positions
        return out

    def tick(self):
        with self.analyzer.lock:
            snap = self.analyzer.snapshot()
        self._audio_vibe(snap)
        self.looks = self.engine.render(snap)
        frames = build_frames(self.fixtures, self.engine.cells, self.looks, time.monotonic() - self.t0,
                              self.engine.sfx_levels())
        for (uni, addr), v in list(self.raw.items()):      # channel tester (load-in check) wins over everything
            frames.setdefault(uni, bytearray(512))[addr] = v
        self.frames = frames
        self._out_ready.set()
        self.snap = snap

    def _audio_vibe(self, snap):
        """No song info from Serato (CDJs, another app, a live band): let the music's own energy move
        the vibe around the starting vibe, the same way song genres do."""
        s = self.settings
        if not (s.get("genre_vibe") and s.get("audio_vibe", True)) or self.now or snap.get("silent_for", 0) > 2:
            return
        mood = snap.get("mood")
        if mood and mood != getattr(self, "_last_mood", None):
            self._last_mood = mood
            v = serato.vibe_for_mood(mood, norm_style(s["default_style"]))
            if v != self.engine.style:
                self.engine.command("style", v)

    def _output_loop(self):
        """Sends the newest frames as fast as the interface takes them (DMX refresh is ~44 Hz).
        Runs apart from rendering so a slow USB interface never delays the lights' timing."""
        last_err = 0.0
        while self.running:
            self._out_ready.wait(0.1)
            self._out_ready.clear()
            frames = dict(self.frames)
            try:
                for uni, data in frames.items():
                    self.output.send(uni, data)
            except Exception as e:
                self.output_ok = False
                if time.monotonic() - last_err > 5:
                    print("DMX output error (retrying):", e, file=sys.stderr)
                    last_err = time.monotonic()
                time.sleep(0.5)
                if hasattr(self.output, "reopen"):
                    try:
                        self.output.reopen()
                        print("DMX interface reconnected", file=sys.stderr)
                    except Exception:
                        pass
            else:
                self.output_ok = True

    def loop(self, hz=40):
        threading.Thread(target=self._output_loop, daemon=True).start()
        period = 1 / hz
        nxt = time.monotonic()
        while self.running:
            try:
                self.tick()
            except Exception as e:  # never let one bad frame kill the show
                print("render error:", e, file=sys.stderr)
            nxt += period
            time.sleep(max(0, nxt - time.monotonic()))
            if time.monotonic() - nxt > 1:
                nxt = time.monotonic()

    def state_json(self) -> bytes:
        """The live state as JSON, built at most every 50 ms however many pages are polling,
        so extra phones, tablets and Rig Studio don't add work for the audio and light threads."""
        now = time.monotonic()
        c = getattr(self, "_state_cache", None)
        if c and now - c[0] < 0.05:
            return c[1]
        with self._state_lock:
            c = getattr(self, "_state_cache", None)
            if c and time.monotonic() - c[0] < 0.05:
                return c[1]
            body = json.dumps(self.state(), separators=(",", ":")).encode()
            self._state_cache = (time.monotonic(), body)
            return body

    def state(self):
        e = self.engine
        cells = []
        for L in self.looks:
            r, g, b = (max(0, min(255, int(c * L.intensity * 255))) for c in L.rgb)
            cells.append(f"#{r:02x}{g:02x}{b:02x}")
        s = getattr(self, "snap", {})
        per_fx, pt, beam = {}, {}, {}
        for (f, _c), col, L in zip(e.cells, cells, self.looks):
            per_fx.setdefault(f.name, []).append(col)
            if f.profile.is_mover:
                pt[f.name] = [round(L.pan, 3), round(L.tilt, 3)]
            if L.zoom is not None and f.name not in beam:
                beam[f.name] = [round(L.zoom, 2), L.gobo, L.prism, round(L.gobo_spin, 2),
                                None if L.focus is None else round(L.focus, 2), L.gobo_shake]
        return {
            "fixtures": per_fx, "pan_tilt": pt, "beam": beam, "scenes": [x["name"] for x in e.scenes], "scene": e.ov.get("scene"),
            "run": [{"name": x["name"], "note": x.get("note", ""), "song": x.get("song", "")} for x in e.scenes],
            "identify": e.ov.get("identify"), "programmer": e.programmer,
            "positions": [x["name"] for x in e.positions], "position": e.ov.get("position"),
            "cue_meta": [{"color": x.get("color"), "fade": x.get("fade", 0)} for x in e.scenes],
            "pos_meta": [{"color": x.get("color")} for x in e.positions],
            "cue_index": e.cue_index, "sfx": e.sfx_status(), "warning": e.warning,
            "cells": cells, "section": e.section, "drop_eta": None if e.drop_eta is None else round(e.drop_eta, 2), "effect": e.effect, "palette": e.palette,
            "palette_lock": e.palette_lock, "effect_lock": e.effect_lock, "style": e.style,
            "bpm": s.get("bpm", 0), "beat": s.get("beat", 0), "level": s.get("level", 0),
            "link": s.get("link", False), "ov": {k: v for k, v in e.ov.items() if k not in ("manual_color",)},
            "perf": e.perf, "fx_view": e.fx_view,
            "fixture_groups": sorted({(f.group or "wash") for f in self.fixtures if f.profile.is_light or f.profile.is_mover}),
            "manual_color": "#%02x%02x%02x" % tuple(int(c * 255) for c in e.ov["manual_color"]),
            "manual_groups": {g: "#%02x%02x%02x" % tuple(int(c * 255) for c in v) for g, v in e.manual_groups.items()},
            "harmony": getattr(e, "harmony", "same"), "harmony_lock": getattr(e, "harmony_lock", None), "history": e.history, "raw_channels": len(self.raw),
            "now_playing": self.now,
            "audio": {k: round(float(self.snap.get(k, 0) or 0), 3) for k in ("agc", "kick_lock", "energy")}
                     | {"mood": self.snap.get("mood")} if getattr(self, "snap", None) else {}, "genre_vibe": self.settings.get("genre_vibe", False),
            "venue": {k: v for k, v in self.venue().items() if k in ("name", "notes")},
            "show_name": self.doc.get("name") or os.path.basename(self.show_path or "")[:-5], "output": self.output.name if self.output_ok else "DMX disconnected",
            "styles": list(STYLES), "style_labels": STYLE_LABELS, "effects": e.effects,
            "palette_name": lib.PALETTES[e.palette]["name"],
            "palette_colors": [lib.to_hex(c) for c in lib.PALETTES[e.palette]["colors"]],
            "palette_pool": e.palette_pool, "effect_name": lib.EFFECTS.get(e.effect, {}).get("name", e.effect),
            "movement": e.movement, "movement_lock": e.movement_lock,
            "movement_name": lib.MOVEMENTS.get(e.movement, {}).get("name", ""),
            "has_movers": any(f.profile.is_mover for f in self.fixtures),
            "auto_groups": e.auto_groups,
            "groups": [{"name": g["name"], "effect": lib.EFFECTS.get(e.group_fx[i], {}).get("name", ""),
                        "fixtures": sorted({e.cells[c][0].name for c in g["cells"]})} for i, g in enumerate(e.groups)],
        }


def control(show: Show, parts: list, value=None):
    """One command surface for the phone UI, Companion (HTTP GET) and OSC.

    parts is the path after /api/, e.g. ["cue", "First dance"], ["fog", "burst", "3"].
    """
    e = show.engine
    p = [urllib.parse.unquote(x) for x in parts if x != ""]
    if not p:
        raise ValueError("empty command")
    head, rest = p[0].lower(), p[1:]
    arg = rest[0] if rest else value

    def onoff(cur, v):
        v = str(v).lower() if v is not None else "toggle"
        return (not cur) if v in ("toggle", "") else v in ("on", "1", "true", "yes")

    if head in ("go", "back", "release", "programmer_clear", "next", "stop_sfx"):
        return e.command(head)
    if head == "stop":
        return e.command("stop_sfx")
    if head == "cue":
        return e.command("cue", " ".join(rest) if rest else value)
    if head == "position":
        name = " ".join(rest) if rest else value
        return e.command("position", None if str(name).lower() in ("release", "none", "off") else name)
    if head == "fog":
        if arg in ("burst",):
            return e.command("fog_burst", float(rest[1]) if len(rest) > 1 else float(value or 3))
        return e.command("fog", onoff(e.sfx["fog_hold"], arg))
    if head == "haze":
        v = float(arg)
        return e.command("haze", v / 100 if v > 1 else v)
    if head == "fan":
        if str(arg).lower() == "auto":
            return e.sfx_set({"fan": None})
        v = float(arg)
        return e.sfx_set({"fan": v / 100 if v > 1 else v})
    if head == "foglevel":
        v = float(arg)
        return e.sfx_set({"fog_level": v / 100 if v > 1 else v})
    if head == "fogtimer":
        return e.sfx_set({"timer_on": onoff(e.sfx_cfg["timer_on"], arg)})
    if head == "bubbles":
        return e.command("bubbles", onoff(e.sfx["bubbles"], arg))
    if head == "autofog":
        return e.command("auto_fog", onoff(e.sfx["auto_fog"], arg))
    if head == "co2":
        sub = (str(arg).lower() if arg is not None else "")
        if sub in ("hold", "press", "release", "on", "off"):
            v = rest[1] if sub == "hold" and len(rest) > 1 else value
            on = sub in ("press", "on") or (sub == "hold" and str(v).lower() in ("1", "on", "true"))
            return e.command("co2", on)
        if sub in ("burst", "blast", "fire", ""):
            return e.command("co2_burst", float(rest[1]) if len(rest) > 1 else (float(value) if value else None))
        if sub == "auto":
            return e.command("auto_co2", onoff(e.sfx["auto_co2"], rest[1] if len(rest) > 1 else value))
        raise ValueError("co2: use burst[/<seconds>], press, release, auto/on|off")
    if head == "sparks":
        sub = (str(arg).lower() if arg is not None else "")
        if sub == "arm":
            return e.command("sparks_arm")
        if sub == "disarm":
            return e.command("sparks_disarm")
        if sub == "fire":
            return e.command("sparks_fire", float(rest[1]) if len(rest) > 1 else float(value or 2))
        if sub == "hold":
            return e.command("sparks_hold", onoff(e.sfx["sparks_hold"], rest[1] if len(rest) > 1 else value))
        if sub == "height":
            v = float(rest[1] if len(rest) > 1 else value)
            return e.command("sparks_height", v / 100 if v > 1 else v)
        raise ValueError("sparks: use arm, disarm, fire/<seconds>, hold/on|off, height/<0-100>")
    if head == "strobe" and str(arg).lower() in STROBE_PATTERNS:
        # strobe/<pattern>/press|release: hold a pattern button; strobe/<pattern> alone picks
        # the pattern the STROBE button uses
        pat, sub = str(arg).lower(), (str(rest[1]).lower() if len(rest) > 1 else "")
        if sub in ("press", "on"):
            e.strobe_override = pat
            return e.command("strobe", True)
        if sub in ("release", "off"):
            e.strobe_override = None
            return e.command("strobe", False)
        return e.set_perf({"strobe": {"pattern": pat}})
    if head in ("blackout", "blinder", "strobe") and str(arg).lower() in ("press", "release"):
        return e.command("perf_" + str(arg).lower(), head)          # honours the button's Flash/Toggle/Bump setting
    if head in ("press", "release"):
        return e.command("perf_" + head, str(arg).lower())
    if head in ("blackout", "blinder", "strobe", "autopilot"):
        return e.command(head, onoff(e.ov[head], arg))
    if head == "master":
        v = float(arg)
        return e.command("master", v / 100 if v > 1 else v)
    if head in ("style", "vibe"):
        if str(arg).lower() == "auto":
            head, arg = "genre_vibe", "1"
        else:
            if show.settings.get("genre_vibe"):
                show.apply_settings({**show.settings, "genre_vibe": False})   # a vibe picked by hand wins
            return e.command("style", arg)
    if head in ("genre_vibe", "auto_vibe"):
        on = str(arg).lower() not in ("0", "off", "false", "no")
        if str(arg).lower() == "toggle":
            on = not show.settings.get("genre_vibe")
        show.apply_settings({**show.settings, "genre_vibe": on})
        return {"genre_vibe": on}
    if head in ("palette", "effect", "color", "identify", "scene", "movement"):
        return e.command(head, None if str(arg).lower() in ("auto", "none", "") else arg) if head in ("palette", "effect", "movement") \
            else e.command(head, arg)
    if head == "harmony":
        return e.command("harmony", None if str(arg).lower() in ("auto", "none", "") else str(arg).lower())
    if head in ("pool", "palette_pool"):
        return e.command("palette_pool", None if str(arg).lower() in ("auto", "all", "none", "") else str(arg).lower())
    if head == "gain":
        show.analyzer.gain = float(arg)
        return
    raise ValueError(f"unknown command: {'/'.join(p)}")


def status(show: Show) -> dict:
    """Compact status for Companion variables / feedback."""
    e, s = show.engine, getattr(show, "snap", {})
    sx = e.sfx_status()
    return {"section": e.section if e.ov["autopilot"] else "manual", "bpm": round(s.get("bpm", 0)),
            "drop_in_beats": None if e.drop_eta is None else max(0, int(math.ceil(e.drop_eta))),
            "cue": e.ov["scene"] or "", "next_cue": (e.scenes[(e.cue_index + 1) % len(e.scenes)]["name"] if e.scenes else ""),
            "position": e.ov["position"] or "", "style": e.style, "blackout": e.ov["blackout"],
            "blinder": e.ov["blinder"], "strobe": e.ov["strobe"],
            "autopilot": e.ov["autopilot"], "fog": sx["fog"], "haze": round(sx["haze"] * 100),
            "bubbles": sx["bubbles"], "sparks_armed": sx["sparks_armed"], "sparks_armed_left": sx["sparks_armed_left"],
            "sparks_firing": sx["sparks_firing"], "co2": sx["co2"], "auto_co2": sx["auto_co2"], "warning": e.warning,
            "cues": [x["name"] for x in e.scenes], "positions": [x["name"] for x in e.positions]}


def osc_server(show: Show, port: int):
    """Minimal OSC listener: /lightpilot/<command>/<...> [optional int/float/string arg]."""
    def read_str(b, i):
        j = b.index(b"\x00", i)
        return b[i:j].decode(errors="replace"), (j + 4) & ~3

    def handle(data):
        if data.startswith(b"#bundle"):
            i = 16
            while i + 4 <= len(data):
                n = struct.unpack(">i", data[i:i + 4])[0]
                handle(data[i + 4:i + 4 + n])
                i += 4 + n
            return
        addr, i = read_str(data, 0)
        args = []
        if i < len(data) and data[i:i + 1] == b",":
            tags, i = read_str(data, i)
            for t in tags[1:]:
                if t == "i":
                    args.append(struct.unpack(">i", data[i:i + 4])[0]); i += 4
                elif t == "f":
                    args.append(struct.unpack(">f", data[i:i + 4])[0]); i += 4
                elif t == "s":
                    v, i = read_str(data, i); args.append(v)
                elif t == "T":
                    args.append("on")
                elif t == "F":
                    args.append("off")
        parts = [x for x in addr.split("/") if x]
        if parts and parts[0].lower() == "lightpilot":
            parts = parts[1:]
        control(show, parts, args[0] if args else None)

    def run():
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("0.0.0.0", port))
        while True:
            data, _ = sock.recvfrom(4096)
            try:
                handle(data)
            except Exception as ex:
                print("OSC:", ex, file=sys.stderr)

    threading.Thread(target=run, daemon=True).start()


LOOKS_JSON = json.dumps(lib.catalog()).encode()

VENUE_DEFAULTS = {"name": "", "notes": "", "fog": True, "haze": True, "sparks": True, "bubbles": True, "co2": True,
                  "strobe": "", "master_max": None}


def validate_venue(v: dict) -> dict:
    out = dict(VENUE_DEFAULTS)
    v = v or {}
    out["name"] = str(v.get("name") or "")[:80]
    out["notes"] = str(v.get("notes") or "")[:1000]
    for k in ("fog", "haze", "sparks", "bubbles", "co2"):
        if k in v:
            out[k] = bool(v[k])
    if v.get("strobe") in ("", "full", "gentle", "off"):
        out["strobe"] = v["strobe"]
    try:
        if v.get("master_max") not in (None, ""):
            out["master_max"] = max(0.1, min(1.0, float(v["master_max"])))
    except (TypeError, ValueError):
        pass
    return out


def settings_payload(show: Show) -> dict:
    a = show.analyzer
    return {"settings": {k: v for k, v in show.settings.items() if k != "auth_secret"}, "inputs": show.list_inputs(), "input": getattr(show, "input_name", None),
            "audio_live": getattr(show, "audio_live", False),
            "output": show.output.name if show.output_ok else "DMX disconnected",
            "level": round(a.level, 3), "rms_db": round(a.rms_db, 1), "bpm": round(a.bpm, 1),
            "styles": list(STYLES), "style_labels": STYLE_LABELS, "version": updater.local_version(),
            "history": show.engine.history[-12:], "url": f"http://{local_ip()}:{show.web_port}",
            "osc_port": getattr(show, "osc_port", None), "show_file": show.show_path,
            "universes": sorted({f.universe for f in show.fixtures}), "usb": getattr(getattr(show, "usb_output", None), "name", None)}


def serve(show: Show, port: int):
    def page(name):
        with open(os.path.join(HERE, name), "rb") as f:
            return f.read()

    import hashlib
    import hmac
    import secrets
    if not show.settings.get("auth_secret"):
        show.settings = settings_mod.validate({**show.settings, "auth_secret": secrets.token_hex(16)})
        try:
            settings_mod.save(show.settings, show.settings_path)
        except Exception:
            pass

    def token(pin):
        return hmac.new(show.settings["auth_secret"].encode(), pin.encode(), hashlib.sha256).hexdigest()[:32]

    MC_GET = ("/show", "/show/", "/mc", "/mc/", "/state", "/login", "/api/status", "/api/go", "/api/back",
              "/api/release", "/favicon.ico")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _role(self):
            """full | mc | None. This computer, and everyone when no PIN is set, gets full control."""
            ip = self.client_address[0]
            pin, mc = show.settings.get("pin", ""), show.settings.get("mc_pin", "")
            local = ip in ("127.0.0.1", "::1") or ip.startswith("::ffff:127.")
            if (local and getattr(show, "trust_local", True)) or not (pin or mc):
                return "full"
            cookies = dict(c.strip().split("=", 1) for c in (self.headers.get("Cookie") or "").split(";") if "=" in c)
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            given = (self.headers.get("X-LightPilot-PIN") or (q.get("pin") or [""])[0]).strip()
            if pin and (cookies.get("lp_auth") == token(pin) or given == pin):
                return "full"
            if mc and (cookies.get("lp_mc") == token(mc) or given == mc):
                return "mc"
            if not pin:
                return "full"        # only an MC PIN is set: everything else stays open
            return None

        def _gate(self, path, post=False):
            """True when the request may go ahead; otherwise answers it (login page or 401)."""
            role = self._role()
            ua = (self.headers.get("User-Agent") or "")[:160]
            show.clients[self.client_address[0]] = {"ip": self.client_address[0], "ua": ua, "role": role or "locked",
                                                    "page": path if not path.startswith(("/api", "/state", "/static")) else
                                                    show.clients.get(self.client_address[0], {}).get("page", ""),
                                                    "seen": time.time()}
            if path.startswith("/static/") or path in ("/login", "/api/login"):
                return True
            if role == "full":
                return True
            if role == "mc" and (path in MC_GET or path.startswith("/api/cue/")):
                return True
            if not post and not path.startswith(("/api", "/state", "/cmd")):
                self.send_response(302)
                self.send_header("Location", "/login?next=" + urllib.parse.quote(self.path))
                self.end_headers()
            else:
                self._json({"error": "locked: enter the PIN"}, 401)
            return False

        def _send(self, code, body, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode())

        def do_GET(self):
            path = self.path.split("?")[0]
            if not self._gate(path):
                return
            if path == "/login":
                return self._send(200, page("login.html"), CTYPES[".html"])
            if path == "/api/clients":
                now = time.time()
                return self._json({"clients": sorted([c for c in show.clients.values() if now - c["seen"] < 30],
                                                     key=lambda c: c["ip"])})
            if path == "/state":
                self._send(200, show.state_json())
            elif path == "/api/rig":
                self._json(show.rig_doc())
            elif path in ("/settings", "/settings/"):
                self._send(200, page("settings.html"), CTYPES[".html"])
            elif path == "/api/settings":
                if "meter" in self.path:
                    an = show.analyzer
                    return self._json({"rms_db": round(an.rms_db, 1), "level": round(an.level, 3)})
                self._json(settings_payload(show))
            elif path == "/api/midi":
                self._json(show.midi.status())
            elif path == "/api/shows":
                self._json({"shows": show.list_shows(), "venue": show.venue(), "deleted": show.deleted_shows(),
                            "current": os.path.basename(show.show_path or "")})
            elif path == "/api/update":
                self._json(updater.check() if "check" in self.path else updater.status())
            elif path == "/api/looks":
                self._send(200, LOOKS_JSON)
            elif path == "/api/library":
                self._json(scan_library(PROFILES))
            elif path == "/api/status":
                self._json(status(show))
            elif path.startswith("/api/") and path not in ("/api/rig", "/api/library", "/api/looks", "/api/update",
                                                           "/api/settings", "/api/midi", "/api/shows"):
                # Companion / browser friendly: GET /api/cue/First%20dance, /api/fog/burst/3 ...
                try:
                    q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    control(show, path[len("/api/"):].split("/"), (q.get("value") or [None])[0])
                    self._json({"ok": True, **status(show)})
                except Exception as ex:
                    self._json({"error": str(ex)}, 400)
            elif path in ("/start", "/start/"):
                self._send(200, page("start.html").replace(b"{{URL}}", f"http://{local_ip()}:{self.server.server_address[1]}".encode()),
                           CTYPES[".html"])
            elif path in ("/paperwork", "/paperwork/", "/plot"):
                self._send(200, page("paperwork.html"), CTYPES[".html"])
            elif path in ("/mapping", "/mapping/"):
                self._send(200, page("mapping.html"), CTYPES[".html"])
            elif path in ("/show", "/show/", "/mc", "/mc/"):
                self._send(200, page("show.html"), CTYPES[".html"])
            elif path in ("/both", "/both/"):
                self._send(200, page("both.html"), CTYPES[".html"])
            elif path in ("/rig", "/rig/"):
                self._send(200, page("rig.html"), CTYPES[".html"])
            elif path.startswith("/static/"):
                full = os.path.normpath(os.path.join(STATIC, path[len("/static/"):]))
                if not full.startswith(STATIC) or not os.path.isfile(full):
                    return self._send(404, b"not found", "text/plain")
                with open(full, "rb") as f:
                    self._send(200, f.read(), CTYPES.get(os.path.splitext(full)[1], "application/octet-stream"))
            else:
                self._send(200, page("ui.html"), CTYPES[".html"])

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            path = self.path.split("?")[0]
            if not self._gate(path, post=True):
                return
            try:
                d = json.loads(self.rfile.read(n) or b"{}")
                if path == "/api/login":
                    given = "".join(ch for ch in str(d.get("pin", "")) if ch.isdigit())
                    pin, mc = show.settings.get("pin", ""), show.settings.get("mc_pin", "")
                    role = "full" if pin and given == pin else "mc" if mc and given == mc else None
                    if not role:
                        time.sleep(0.6)           # slows down guessing
                        return self._json({"ok": False, "error": "Wrong PIN"}, 401)
                    body = json.dumps({"ok": True, "role": role}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Set-Cookie", f"{'lp_auth' if role == 'full' else 'lp_mc'}={token(given)}; Path=/; Max-Age=31536000; SameSite=Lax")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if path == "/api/rig":
                    show.apply_rig(d)
                    return self._json({"ok": True, "rig": show.rig_doc()})
                if path == "/api/scene":
                    name = (d.get("name") or "").strip()
                    if not name:
                        raise ValueError("scene needs a name")
                    scenes = [x for x in show.engine.scenes if x["name"] != name]
                    if not d.get("delete"):
                        prog = show.engine.programmer
                        looks = d.get("looks") or {k: {"color": v["color"], "intensity": v.get("intensity", 1)}
                                                   for k, v in prog.items() if "color" in v}
                        positions = d.get("positions") or {k: {"pan": v["pan"], "tilt": v["tilt"]}
                                                           for k, v in prog.items() if "pan" in v and "tilt" in v}
                        if not looks and not positions and not d.get("sfx"):
                            raise ValueError("nothing to store: set some fixtures in the programmer first")
                        cue = {"name": name, "fade": float(d.get("fade", 1.0)), "looks": looks}
                        if positions:
                            cue["positions"] = positions
                        if d.get("sfx"):
                            cue["sfx"] = d["sfx"]
                        old = [i for i, x in enumerate(show.engine.scenes) if x["name"] == name]
                        prev = show.engine.scenes[old[0]] if old else {}
                        for k in ("note", "song"):        # run-of-show notes survive re-recording a cue
                            v = d.get(k, prev.get(k))
                            if v:
                                cue[k] = v
                        if old:
                            scenes.insert(old[0], cue)       # keep its place in the cue list
                        else:
                            scenes.append(cue)
                    show.engine.scenes = scenes
                    show.doc["scenes"] = scenes
                    if show.show_path:
                        show.save()
                    return self._json({"ok": True, "scenes": scenes})
                if path == "/api/update/apply":
                    res = updater.apply()
                    if res.get("updated"):
                        threading.Timer(0.8, updater.restart).start()
                    return self._json({"ok": True, **res})
                if path == "/api/update/undo":
                    res = updater.rollback()
                    threading.Timer(0.8, updater.restart).start()
                    return self._json({"ok": True, **res})
                if path == "/api/quit":
                    show.engine.command("blackout", True)
                    def _bye():
                        time.sleep(0.5)
                        os._exit(0)
                    threading.Thread(target=_bye, daemon=True).start()
                    return self._json({"ok": True})
                if path == "/api/settings":
                    new = show.apply_settings({**show.settings, **d}, reopen_audio=True)
                    settings_mod.save(new, show.settings_path)
                    return self._json({"ok": True, **settings_payload(show)})
                if path == "/api/test/raw":
                    if d.get("clear"):
                        show.raw.clear()
                    else:
                        uni, addr, val = int(d["universe"]), int(d["address"]), int(d.get("value", 0))
                        if not (0 <= uni < 64 and 1 <= addr <= 512 and 0 <= val <= 255):
                            raise ValueError("universe 1-64, address 1-512, value 0-255")
                        if d.get("release"):
                            show.raw.pop((uni, addr - 1), None)
                        else:
                            show.raw[(uni, addr - 1)] = val
                    return self._json({"ok": True, "raw": len(show.raw)})
                if path == "/api/dmx/reconnect":
                    try:
                        name = show.reconnect_usb()
                    except Exception as ex:
                        return self._json({"ok": False, "error": f"Couldn't open the USB interface: {ex}",
                                           "output": show.output.name})
                    return self._json({"ok": True, "output": name})
                if path == "/api/dmx/devices":
                    from .output import list_usb_serial, UDMX
                    devs = [{"port": h["port"], "name": h["name"]} for h in list_usb_serial()]
                    if UDMX.present():
                        devs.append({"port": "udmx", "name": "uDMX"})
                    return self._json({"devices": devs, "output": show.output.name})
                if path == "/api/sfx":
                    cfg = show.engine.sfx_set(d)
                    show.doc["sfx_settings"] = cfg
                    if show.show_path:
                        show.save()
                    return self._json({"ok": True, "cfg": cfg})
                if path == "/api/perf":
                    perf = show.engine.command("perf", d)
                    show.doc["performance"] = perf
                    if show.show_path:
                        show.save()
                    return self._json({"ok": True, "perf": perf})
                if path == "/api/shows/load":
                    show.load_show(d.get("file", ""))
                    return self._json({"ok": True, "shows": show.list_shows(), "venue": show.venue()})
                if path == "/api/shows/new":
                    fn = show.new_show(d.get("name", ""), d.get("start", "empty"), d.get("venue"))
                    return self._json({"ok": True, "file": fn, "shows": show.list_shows(), "venue": show.venue()})
                if path == "/api/shows/delete":
                    show.delete_show(d.get("file", ""))
                    return self._json({"ok": True, "shows": show.list_shows(), "deleted": show.deleted_shows()})
                if path == "/api/shows/restore":
                    fn = show.restore_show(d.get("id", ""))
                    return self._json({"ok": True, "file": fn, "shows": show.list_shows(), "deleted": show.deleted_shows()})
                if path == "/api/list":
                    return self._json(show.edit_list(d))
                if path == "/api/shows/saveas":
                    fn = show.save_show_as(d.get("name", ""))
                    return self._json({"ok": True, "file": fn, "shows": show.list_shows()})
                if path == "/api/venue":
                    show.doc["venue"] = validate_venue({**show.venue(), **d})
                    show.apply_limits()
                    if show.show_path:
                        show.save()
                    return self._json({"ok": True, "venue": show.venue()})
                if path == "/api/midi":
                    show.midi.open(d.get("port") or None)
                    show.midi.save()
                    return self._json({"ok": True, **show.midi.status()})
                if path == "/api/midi/learn":
                    show.midi.learn(d.get("action"))
                    return self._json({"ok": True, **show.midi.status()})
                if path == "/api/midi/clear":
                    show.midi.maps = [m for m in show.midi.maps if d.get("action") != "*" and m["action"] != d.get("action")]
                    show.midi.save()
                    return self._json({"ok": True, **show.midi.status()})
                if path == "/api/profile/parse":
                    return self._json({"ok": True, "channels": builder.parse_channel_list(d.get("text", "")),
                                       "roles": builder.ROLES, "kinds": builder.KINDS})
                if path == "/api/profile/save":
                    full = builder.save_profile(d, os.path.join(PROFILES, "custom"))
                    return self._json({"ok": True, "path": os.path.relpath(full, PROFILES)})
                if path == "/api/scene/meta":
                    cue = next((x for x in show.engine.scenes if x["name"] == d.get("name")), None)
                    if cue is None:
                        raise ValueError(f"no cue named {d.get('name')!r}")
                    for k in ("note", "song"):
                        if k in d:
                            v = str(d[k] or "").strip()[:300]
                            if v:
                                cue[k] = v
                            else:
                                cue.pop(k, None)
                    show.doc["scenes"] = show.engine.scenes
                    if show.show_path:
                        show.save()
                    return self._json({"ok": True, "cue": cue})
                if path == "/api/position":
                    name = (d.get("name") or "").strip()
                    if not name:
                        raise ValueError("position needs a name")
                    pos = [x for x in show.engine.positions if x["name"] != name]
                    if not d.get("delete"):
                        pt = {k: {"pan": v["pan"], "tilt": v["tilt"]} for k, v in show.engine.programmer.items()
                              if "pan" in v and "tilt" in v}
                        if not pt:
                            raise ValueError("set pan/tilt for some moving heads in the programmer first")
                        pos.append({"name": name, "pan_tilt": pt})
                    show.engine.positions = pos
                    show.doc["positions"] = pos
                    if show.show_path:
                        show.save()
                    return self._json({"ok": True, "positions": pos})
                if path.startswith("/api/"):
                    control(show, path[len("/api/"):].split("/"), d.get("value"))
                    return self._json({"ok": True, **status(show)})
                if d.get("action") == "style" and show.settings.get("genre_vibe"):
                    # picking a vibe by hand turns "vibe follows the song" off
                    show.apply_settings({**show.settings, "genre_vibe": False})
                    settings_mod.save(show.settings, show.settings_path)
                if d.get("action") == "genre_vibe":
                    show.apply_settings({**show.settings, "genre_vibe": bool(d.get("value"))})
                    settings_mod.save(show.settings, show.settings_path)
                    return self._json({"ok": True})
                if d.get("action") == "gain":
                    show.analyzer.gain = float(d["value"])
                else:
                    show.engine.command(d.get("action"), d.get("value"))
                self._json({"ok": True})
            except Exception as ex:
                self._json({"error": str(ex)}, 400)

    for attempt in range(20):            # after an update restart the old copy may still hold the port
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", port), H)
            break
        except OSError:
            if attempt == 19:
                raise
            time.sleep(0.5)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def play_wav(show: Show, path: str, realtime=True):
    """Feed a WAV file instead of a live input (for testing without a gig)."""
    with wave.open(path) as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    show.analyzer.__init__(sr)
    block = 512
    t0 = time.monotonic()
    for i in range(0, len(data), block):
        with show.analyzer.lock:
            show.analyzer.feed(data[i:i + block])
        if realtime:
            target = t0 + (i + block) / sr
            time.sleep(max(0, target - time.monotonic()))


MAC_APP_VERSION = 3     # matches APP_VERSION in extras/make-mac-app.sh


def _refresh_mac_app():
    """Rebuild LightPilot.app when it's from an older installer. Updates come through git and
    can't replace the app itself, so LightPilot does it here, in the background. (Older apps ran
    the server as the app, so opening it again said "LightPilot is not open anymore".)"""
    if sys.platform != "darwin" or os.environ.get("LIGHTPILOT_CI"):
        return
    home = os.path.expanduser("~")
    apps = [p for p in ("/Applications/LightPilot.app", os.path.join(home, "Applications", "LightPilot.app")) if os.path.isdir(p)]
    for app in apps:
        try:
            with open(os.path.join(app, "Contents", "Resources", "lightpilot-app-version")) as f:
                if int(f.read().strip() or 0) >= MAC_APP_VERSION:
                    return
        except (OSError, ValueError):
            pass
    if not apps:
        return              # no app installed (running from a terminal): leave it alone
    script = os.path.join(ROOT, "extras", "make-mac-app.sh")
    try:
        subprocess.Popen(["/bin/bash", script], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        print("Rebuilding LightPilot.app as a normal Mac app (Dock icon, Cmd+Q to quit)")
    except OSError as e:
        print("Couldn't rebuild LightPilot.app:", e)


def _start_tray(show, port):
    """Windows: a LightPilot icon in the notification area, like any background app. Click it
    for the start page; right-click for Open or Stop. Skipped quietly if it can't load."""
    if sys.platform != "win32" or os.environ.get("LIGHTPILOT_CI"):
        return
    try:
        import pystray
        from PIL import Image
        import webbrowser
        img = Image.open(os.path.join(ROOT, "extras", "LightPilot.ico"))

        def open_start(icon=None, item=None):
            webbrowser.open(f"http://127.0.0.1:{port}/start")

        def stop(icon, item):
            show.engine.command("blackout", True)
            icon.stop()
            threading.Timer(0.5, lambda: os._exit(0)).start()
        icon = pystray.Icon("LightPilot", img, "LightPilot", menu=pystray.Menu(
            pystray.MenuItem("Open LightPilot", open_start, default=True),
            pystray.MenuItem("Stop LightPilot", stop)))
        icon.run_detached()
        show.tray = icon
    except Exception as e:
        print("Notification-area icon not available:", e)


def main(argv=None):
    p = argparse.ArgumentParser(prog="lightpilot", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--patch", help="show file listing your fixtures (default: shows/my_show.json, created on first run)")
    p.add_argument("--output", default="auto", help="auto (USB interface if plugged in, else preview) | usb | enttec | opendmx | artnet | sim")
    p.add_argument("--open", action="store_true", help="open the start page in the browser")
    p.add_argument("--log", default=None, help="write output to this file (the background app on Windows uses it)")
    p.add_argument("--port", help="serial port for USB DMX (auto-detected if omitted)")
    p.add_argument("--artnet-target", default="2.255.255.255")
    p.add_argument("--input", help="audio input device name or index (default system input)")
    p.add_argument("--wav", help="play a WAV file instead of live audio (testing)")
    p.add_argument("--style", default=None, choices=list(STYLES) + list(STYLE_ALIASES), help="starting vibe (default: Settings)")
    p.add_argument("--web-port", type=int, default=8080)
    p.add_argument("--osc-port", type=int, default=9000, help="OSC control port (Companion, QLab, TouchOSC)")
    p.add_argument("--list-inputs", action="store_true")
    a = p.parse_args(argv)
    if a.open:
        # already running (opened twice from the dock, Start menu or desktop): just show it
        try:
            import urllib.request
            urllib.request.urlopen(f"http://127.0.0.1:{a.web_port}/api/status", timeout=1).read()
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{a.web_port}/start")
            return
        except Exception:
            pass
    if a.log or sys.stdout is None:
        path = a.log or os.path.join(ROOT, "logs", "lightpilot.log")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > 5_000_000:
            os.replace(path, path + ".1")
        fh = open(path, "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = fh
    try:   # write the log as it happens (LightPilot.app sends output to logs/lightpilot.log)
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:
        pass

    _refresh_mac_app()

    if a.list_inputs:
        import sounddevice as sd
        print(sd.query_devices())
        return

    prefs = settings_mod.load()
    # updates install at launch only (never mid-show); no internet just skips this
    if updater.enabled() and prefs["auto_update"] and not a.wav and not a.list_inputs:
        st = updater.check(timeout=6)
        if st.get("available"):
            print(f"Updating LightPilot {st['version']} -> {st.get('remote_version')}...")
            try:
                if updater.apply().get("updated"):
                    print("Updated. Restarting...")
                    updater.restart()
            except Exception as e:
                print(f"Update skipped ({e}); starting the current version.")
        elif st.get("error"):
            print(f"Update check skipped ({st['error']}).")

    def _periodic_check():
        while True:
            time.sleep(1800)
            updater.check()
    if updater.enabled():
        threading.Thread(target=_periodic_check, daemon=True).start()

    if not a.patch and prefs.get("last_show") and os.path.exists(os.path.join(ROOT, "shows", prefs["last_show"])):
        a.patch = os.path.join(ROOT, "shows", prefs["last_show"])
    if not a.patch:
        a.patch = os.path.join(ROOT, "shows", "my_show.json")
        if not os.path.exists(a.patch):
            import shutil
            shutil.copy(os.path.join(ROOT, "shows", "tetra12_x4.json"), a.patch)
            print("Created shows/my_show.json from the 4x Tetra 12 template (edit it in Rig Studio).")
    fixtures = load_patch(a.patch)
    for f in fixtures:
        print(f"  {f.name:<14} U{f.universe} @{f.address:<3} {f.profile.describe()}")
    kind = a.output
    if kind == "auto" and prefs.get("usb_type", "auto") != "auto":
        kind = prefs["usb_type"]
    try:
        output = make_output(kind, port=a.port, target=a.artnet_target)
    except Exception as ex:
        from .output import NullOutput
        print(f"DMX interface not opened ({ex}); running in preview. Use Reconnect DMX in Settings.")
        output = NullOutput()
    style = norm_style(a.style or prefs["default_style"])
    show = Show(fixtures, output, style, show_path=a.patch)
    show.web_port, show.osc_port = a.web_port, a.osc_port
    show.output_kind, show.usb_type_open = a.output, prefs.get("usb_type", "auto")
    show.apply_settings(prefs)

    link = LinkClock()
    if link.available():
        show.analyzer.link = link
        print("Ableton Link: listening (turn on Link in Serato / Beat Link Trigger)")
    else:
        print("Ableton Link: library not installed, using audio beat tracking")

    try:
        serve(show, a.web_port)
    except OSError:
        print(f"\nLightPilot already seems to be running (port {a.web_port} is busy). Opening it instead.")
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{a.web_port}/start")
        return
    osc_server(show, a.osc_port)
    print(f"\nOutput: {output.name}")
    if output.name == "simulator":
        print("No USB DMX interface found: running in PREVIEW mode (lights shown on screen only).")
        print("Plug the interface in and restart LightPilot to drive real lights.")
    print(f"Controller: http://{local_ip()}:{a.web_port}  (open on your phone, same Wi-Fi)")
    print(f"Rig Studio: http://{local_ip()}:{a.web_port}/rig  (design the rig, patch, program cues)")
    print(f"Companion / Stream Deck: HTTP GET http://{local_ip()}:{a.web_port}/api/go  ...  or OSC to port {a.osc_port}\n")

    threading.Thread(target=show.loop, daemon=True).start()
    _start_tray(show, a.web_port)
    if prefs.get("serato") and not a.wav:
        show.serato = serato.SeratoWatcher(show.on_track)
        if show.serato.start():
            print("Serato: following the history log for what's playing")
        else:
            print("Serato: no history folder on this computer (Serato not installed here), skipping")
    if a.open:
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{a.web_port}/start")
    try:
        if a.wav:
            play_wav(show, a.wav)
        else:
            dev = a.input or prefs["audio_input"]
            try:
                if dev is not None and str(dev).isdigit():
                    import sounddevice as sd
                    dev = sd.query_devices(int(dev))["name"]
                show.open_input(dev)
            except Exception as ex:
                print(f"\nCould not open the audio input ({ex}).")
                print("Pick another input on the Settings page, or check that Serato Virtual Audio is installed.")
                print("LightPilot keeps running: lights follow autopilot ambient looks and your phone controls.\n")
                show.engine.warning = "No audio input: lights are running without music analysis (see Settings)"
            else:
                print("Listening… Ctrl+C to stop.")
            started = time.monotonic()
            while True:
                time.sleep(1)
                quiet = show.analyzer.t - show.analyzer.silent_since
                if time.monotonic() - started > 20 and quiet > 20 and not show.engine.warning:
                    msg = ("No audio detected for 20 s. Check the input on the Settings page, the Booth/Serato level, "
                           "and that LightPilot may use the microphone (System Settings, Privacy & Security, Microphone).")
                    print(msg)
                    show.engine.warning = "No audio detected: check the input and microphone permission"
                elif quiet < 2 and show.engine.warning.startswith("No audio"):
                    show.engine.warning = ""
    except KeyboardInterrupt:
        pass
    finally:
        show.running = False
        time.sleep(0.3)      # let the output thread finish its last frame
        # leave the rig dark rather than frozen on the last frame
        for uni in show.frames:
            show.output.send(uni, bytes(512))
        if show.output is not output:
            show.output.close()
        output.close()


if __name__ == "__main__":
    main()
