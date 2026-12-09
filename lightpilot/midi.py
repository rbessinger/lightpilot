"""MIDI control: map any pad, button, knob or fader to LightPilot with MIDI learn (no Companion needed).

Pads and keys (notes) act like the phone's buttons: press and release (so Flash / Toggle / Bump on
BLINDER, STROBE and BLACKOUT behave the same). Knobs and faders (CC) drive levels. A CC mapped to a
button counts as pressed above the halfway point. Mappings live in settings.json.
"""
from __future__ import annotations

import threading
import time

# (id, label, kind) kind: button | fader
ACTIONS = [
    ("go", "GO (next cue)", "button"), ("back", "Back (previous cue)", "button"),
    ("release", "Back to party (release cue)", "button"), ("next", "Next look", "button"),
    ("blinder", "Blinder", "button"), ("strobe", "Strobe", "button"), ("blackout", "Blackout", "button"),
    ("strobe_chase", "Strobe: chase (hold)", "button"), ("strobe_alternate", "Strobe: alternate (hold)", "button"),
    ("strobe_random", "Strobe: random (hold)", "button"),
    ("fog", "Fog (hold)", "button"), ("fog_burst", "Fog 3 s", "button"), ("bubbles", "Bubbles on/off", "button"),
    ("autopilot", "Autopilot on/off", "button"), ("stop", "Stop all effects", "button"),
    ("master", "Master brightness", "fader"), ("haze", "Haze level", "fader"),
    ("fog_level", "Fog output", "fader"), ("fan", "Fan speed", "fader"),
    ("co2", "CO2 (hold)", "button"), ("co2_burst", "CO2 blast", "button"),
    ("vibe_auto", "Vibe: auto (by song)", "button"), ("vibe_intro", "Vibe: Intro", "button"),
    ("vibe_opener", "Vibe: Opener", "button"), ("vibe_club", "Vibe: Club", "button"),
    ("vibe_rave", "Vibe: Rave", "button"), ("vibe_sicko", "Vibe: Sicko Mode", "button"),
]
ACTION_KIND = {a: k for a, _l, k in ACTIONS}


def valid_action(a) -> bool:
    """Fixed actions, plus one per cue ("cue:<name>") and per mover position ("pos:<name>")."""
    return isinstance(a, str) and (a in ACTION_KIND or (a.startswith(("cue:", "pos:")) and len(a) > 4))


def kind_of(a) -> str:
    return ACTION_KIND.get(a, "button")


def message_key(msg: dict):
    """('note'|'cc', channel, number), or None for messages we don't map."""
    t = msg.get("type")
    if t in ("note_on", "note_off"):
        return ("note", msg.get("channel", 0), msg.get("note"))
    if t == "control_change":
        return ("cc", msg.get("channel", 0), msg.get("control"))
    return None


def describe(key) -> str:
    if not key:
        return ""
    kind, ch, num = key
    return f"{'Note' if kind == 'note' else 'CC'} {num} (ch {ch + 1})"


class Midi:
    def __init__(self, show):
        self.show = show
        self.port = None
        self.inp = None
        self.learning = None          # action id waiting for a message
        self.last = None              # last message seen, for the Settings page
        self.maps = []                # [{"key": [kind, ch, num], "action": id}]
        self.lock = threading.Lock()

    @staticmethod
    def ports() -> list[str]:
        try:
            import mido
            return list(dict.fromkeys(mido.get_input_names()))
        except Exception:
            return []

    def configure(self, cfg: dict):
        self.maps = [m for m in (cfg or {}).get("map", []) if valid_action(m.get("action"))]
        port = (cfg or {}).get("port")
        if port != self.port or (port and self.inp is None):
            self.open(port)

    def open(self, port):
        if self.inp is not None:
            try:
                self.inp.close()
            except Exception:
                pass
            self.inp = None
        self.port = port
        if not port:
            return False
        try:
            import mido
            self.inp = mido.open_input(port, callback=lambda m: self.handle(m.dict()))
            print(f"MIDI: listening to {port}")
            return True
        except Exception as e:
            print(f"MIDI: could not open {port} ({e})")
            return False

    def learn(self, action):
        self.learning = action if valid_action(action) else None

    def handle(self, msg: dict):
        key = message_key(msg)
        if key is None:
            return
        val = msg.get("velocity", msg.get("value", 0))
        if msg.get("type") == "note_off":
            val = 0
        self.last = {"key": list(key), "value": val, "text": describe(key), "t": time.time()}
        with self.lock:
            if self.learning:
                if msg.get("type") == "note_off" or (key[0] == "note" and val == 0):
                    return    # learn on the press, not the release
                action, self.learning = self.learning, None
                self.maps = [m for m in self.maps if m["action"] != action and tuple(m["key"]) != key]
                self.maps.append({"key": list(key), "action": action})
                self.save()
                return
            hits = [m["action"] for m in self.maps if tuple(m["key"]) == key]
        self.last["actions"] = hits
        for action in hits:
            try:
                self.dispatch(action, key[0], val)
            except Exception as e:
                print(f"MIDI: {action} failed ({e})")

    def dispatch(self, action, kind, val):
        from .app import control
        e = self.show.engine
        if kind_of(action) == "fader":
            v = max(0.0, min(1.0, val / 127))
            if action == "master":
                return e.command("master", v)
            if action == "haze":
                return e.command("haze", v)
            if action == "fog_level":
                return e.sfx_set({"fog_level": max(0.05, v)})
            if action == "fan":
                return e.sfx_set({"fan": v})
            return None
        pressed = val > 0 if kind == "note" else val >= 64
        if action in ("blinder", "strobe", "blackout"):
            return control(self.show, [action, "press" if pressed else "release"])
        if action.startswith("strobe_"):
            return control(self.show, ["strobe", action[7:], "press" if pressed else "release"])
        if action == "fog":
            return e.command("fog", pressed)
        if action == "co2":
            return e.command("co2", pressed)
        if not pressed:
            return None             # everything else fires once, on the press
        if action.startswith("cue:"):
            return control(self.show, ["cue", action[4:]])
        if action.startswith("pos:"):
            return control(self.show, ["position", action[4:]])
        if action == "vibe_auto":
            return control(self.show, ["genre_vibe", "1"])
        if action.startswith("vibe_"):
            return control(self.show, ["style", action[5:]])
        table = {"go": ["go"], "back": ["back"], "release": ["release"], "next": ["next"],
                 "fog_burst": ["fog", "burst", "3"], "co2_burst": ["co2", "burst"], "bubbles": ["bubbles", "toggle"],
                 "autopilot": ["autopilot", "toggle"], "stop": ["stop"]}
        return control(self.show, table[action])

    def save(self):
        from . import settings as settings_mod
        s = dict(self.show.settings)
        s["midi"] = {"port": self.port, "map": self.maps}
        self.show.settings = settings_mod.validate(s)
        settings_mod.save(self.show.settings, self.show.settings_path)

    def status(self) -> dict:
        return {"ports": self.ports(), "port": self.port, "open": self.inp is not None, "learning": self.learning,
                "last": self.last, "actions": [{"id": a, "label": l, "kind": k} for a, l, k in ACTIONS]
                + [{"id": "cue:" + c["name"], "label": "Cue: " + c["name"], "kind": "button"} for c in self.show.engine.scenes]
                + [{"id": "pos:" + p["name"], "label": "Position: " + p["name"], "kind": "button"} for p in self.show.engine.positions],
                "map": [{**m, "text": describe(tuple(m["key"]))} for m in self.maps]}
