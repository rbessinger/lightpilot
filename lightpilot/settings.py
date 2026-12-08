"""Global LightPilot settings (not part of any show): audio, safety limits, startup and updates.

Saved in settings.json next to the program. Updates never touch it (it isn't in the repo).
"""
from __future__ import annotations

import copy
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "settings.json")

DEFAULTS = {
    "audio_input": None,        # device name; None = Serato Virtual Audio if present, else the computer's default input
    "gain": 1.0,                # input gain (0.1..4)
    "auto_gain": True,
    "predict_drops": False,     # beta: hit drops on the phrase grid instead of reacting to them
    "pre_drop": "none",         # none / blackout / lift in the half beat before a predicted drop
    "look_hold": 0,             # beats a look holds before autopilot changes part of it; 0 = by vibe
    "audio_vibe": True,         # with no song info from Serato, let the music's energy move the vibe
    "gate_db": -52.0,           # silence threshold in dBFS (-70 quiet room .. -30 loud room with a mic)
    "default_style": "club",    # vibe at startup
    "master_max": 1.0,          # brightness ceiling for the whole rig
    "strobe_limit": "full",     # full | gentle (slower, no drop strobes) | off (no strobing anywhere)
    "mover_range": 0.6,         # how big autopilot movements are
    "auto_update": True,        # install updates when LightPilot opens
    "serato": False,            # follow Serato's history log (title, BPM, genre): switched off for now, see SERATO_FOLLOW
    "genre_vibe": True,         # let each song's genre move the vibe (calm / party / peak) around the starting vibe
    "midi": {"port": None, "map": []},   # MIDI controller and its learned mappings
    "routes": {},               # per-universe DMX output; empty = everything to the USB interface
    "last_show": None,          # the show (venue) that opens at startup
    "usb_type": "auto",         # auto | pro (ENTTEC Pro style) | open (Open DMX / FTDI) | udmx
    "pin": "",                  # optional PIN for other devices on the network (this computer never needs it)
    "mc_pin": "",               # optional PIN that only opens the run-of-show page
    "auth_secret": "",          # random, made once; signs the login cookies
    "deck": {"model": "mk2", "keys": {}},   # Stream Deck layout from the Mapping page: key index -> action id
    "hidden_shows": [],         # built-in example shows the user deleted (they come with updates, so they're hidden)
}
LOOK_HOLDS = (0, 8, 16, 32, 64)
DECK_MODELS = {"mini": 6, "mk2": 15, "plus": 8, "neo": 8, "xl": 32, "pedal": 3}
# Reading Serato's history while a set plays was too heavy on some DJ laptops. Off until it's
# reworked; LightPilot uses Serato's audio output instead (beat, energy and auto vibe from the sound).
SERATO_FOLLOW = False
CHOICES = {"strobe_limit": ("full", "gentle", "off"), "usb_type": ("auto", "pro", "open", "udmx"),
           "pre_drop": ("none", "blackout", "lift")}
RANGES = {"gain": (0.1, 4.0), "gate_db": (-75.0, -25.0), "master_max": (0.1, 1.0), "mover_range": (0.0, 1.0)}


def load(path: str = PATH) -> dict:
    s = copy.deepcopy(DEFAULTS)
    try:
        with open(path) as f:
            s.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    return validate(s)


def validate(s: dict) -> dict:
    out = copy.deepcopy(DEFAULTS)
    for k, v in s.items():
        if k not in DEFAULTS:
            continue
        if k in RANGES:
            lo, hi = RANGES[k]
            try:
                out[k] = max(lo, min(hi, float(v)))
            except (TypeError, ValueError):
                pass
        elif k in CHOICES:
            if v in CHOICES[k]:
                out[k] = v
        elif k == "audio_input":
            out[k] = str(v) if v not in (None, "", "auto") else None
        elif k == "serato":
            out[k] = bool(v) and SERATO_FOLLOW
        elif k in ("auto_update", "genre_vibe", "auto_gain", "audio_vibe", "predict_drops"):
            out[k] = bool(v)
        elif k in ("pin", "mc_pin"):
            v = "".join(ch for ch in str(v or "") if ch.isdigit())[:8]
            out[k] = v if len(v) >= 4 else ""
        elif k == "deck" and isinstance(v, dict):
            model = v.get("model") if v.get("model") in DECK_MODELS else "mk2"
            keys = {str(int(i)): str(a)[:80] for i, a in (v.get("keys") or {}).items()
                    if str(i).isdigit() and int(i) < DECK_MODELS[model] and a}
            out[k] = {"model": model, "keys": keys}
        elif k == "look_hold":
            try:
                out[k] = int(v) if int(v) in LOOK_HOLDS else 0
            except (TypeError, ValueError):
                out[k] = 0
        elif k == "hidden_shows" and isinstance(v, list):
            out[k] = sorted({os.path.basename(str(x)) for x in v if x})[:200]
        elif k == "auth_secret":
            out[k] = str(v or "")[:64]
        elif k == "default_style":
            from .engine import norm_style
            out[k] = norm_style(v)
        elif k == "last_show":
            out[k] = os.path.basename(str(v)) if v else None
        elif k == "routes" and isinstance(v, dict):
            routes = {}
            for u, r in v.items():
                try:
                    u = int(u)
                except (TypeError, ValueError):
                    continue
                if not (0 <= u < 64) or not isinstance(r, dict) or r.get("type") not in ("usb", "artnet", "sacn", "off"):
                    continue
                net = r.get("net")
                routes[str(u)] = {"type": r["type"], "target": str(r.get("target") or "").strip()[:64],
                                  "net": int(net) if str(net or "").strip().isdigit() else (u if r["type"] == "artnet" else u + 1)}
            out[k] = routes
        elif k == "midi" and isinstance(v, dict):
            maps = [m for m in v.get("map", []) if isinstance(m, dict) and isinstance(m.get("key"), list)
                    and len(m["key"]) == 3 and isinstance(m.get("action"), str)]
            out[k] = {"port": v.get("port") or None, "map": maps}
    return out


def save(s: dict, path: str = PATH):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, indent=2)
    os.replace(tmp, path)
