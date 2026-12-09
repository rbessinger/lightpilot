"""The autopilot lighting designer.

Reads the analyzer snapshot, decides which section of the song is playing
(silence, ambient/speech, groove, breakdown, build, drop) and renders a look
for every fixture cell. Operator overrides always win.
"""
from __future__ import annotations

import colorsys
import copy
import math
import random
import threading
import time
from dataclasses import dataclass

# ---------------------------------------------------------------- palettes
def hx(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))


from lightpilot import library as lib

# every palette in the library, by id (the original eight ids are still here)
PALETTES = {pid: p["colors"] for pid, p in lib.PALETTES.items()}

# Console-style behaviour for the performance buttons (shared by phone, Stream Deck and OSC).
# mode: "flash" = on while held, "toggle" = tap on / tap off, "bump" = on for `beats` beats then off.
# guard: phone must hold the button ~0.5 s before it fires (protects against accidental taps).
PERF_DEFAULTS = {
    "blackout": {"mode": "toggle", "beats": 4, "guard": False, "fade": 0.0},
    "blinder": {"mode": "flash", "beats": 4, "guard": False, "level": 1.0, "color": "white"},
    "strobe": {"mode": "flash", "beats": 4, "guard": False, "rate": "free", "speed": 0.85, "color": "white",
               "pattern": "all"},
}
# all = every light together; chase = one light at a time, left to right; alternate = left half,
# then right half; random = about a third of the lights at a time, scattered
STROBE_PATTERNS = ("all", "chase", "alternate", "random")
STROBE_PATTERN_LABELS = {"all": "All", "chase": "Chase", "alternate": "Alternate", "random": "Random"}


def strobe_active(pattern, step, k, n):
    """Is the k-th light (left to right, of n) lit on this step of a strobe pattern? The 3D
    preview and the controller use the same rule, so they show exactly what the rig does."""
    if n <= 0 or k < 0:
        return False
    if pattern == "chase":
        return k == step % n
    if pattern == "alternate":
        return (k < (n + 1) // 2) == (step % 2 == 0)
    if pattern == "random":
        if n <= 2:
            return k == step % n
        h = (((step * 73856093) ^ (k * 19349663)) & 0xFFFFFFFF) >> 8
        if h % 3 == 0:
            return True
        # never a step with nothing lit: the light the chase would use is always on
        return k == step % n
    return True
PERF_MODES = ("flash", "toggle", "bump")
# what each fixture group does while BLINDER / STROBE is on: join in, go dark, or keep its current look
GROUP_FX_MODES = ("on", "dark", "keep")
FX_COLORS = {"white": (1.0, 1.0, 1.0), "warm": (1.0, 0.62, 0.25)}   # warm = tungsten-style blinder


def valid_fx_color(c):
    if c in ("white", "warm", "look", "manual"):
        return True
    return isinstance(c, str) and len(c) == 7 and c[0] == "#" and all(ch in "0123456789abcdefABCDEF" for ch in c[1:])


# Effects-machine settings. Fog output and fan speed are 0..1 of the machine's range.
SFX_DEFAULTS = {
    "fog_level": 1.0,          # how hard the fogger pumps when it fires
    "auto_fog_secs": 3.0,      # auto fog: burst length on each drop
    "auto_fog_gap": 60.0,      # auto fog: at least this many seconds between bursts
    "timer_on": False,         # timed fog: a burst every few minutes, all night
    "timer_every": 5.0,        # minutes
    "timer_secs": 4.0,         # seconds
    "fan": None,               # hazer / fan machine speed; None = follow the haze level
    "co2_secs": 1.0,           # CO2 blast length (burst button, cues, auto on drops)
    "auto_co2_gap": 45.0,      # auto CO2: at least this many seconds between blasts
}
CO2_MAX_HOLD = 5.0             # a held CO2 button cuts out after this long (empties tanks, chills people)

STROBE_RATES = {"1/4": 1, "1/8": 2, "1/16": 4, "1/32": 8}   # flashes per beat when beat-synced

STYLES = {
    #            strobe beats on drop, strobe in build, speed mult, max brightness, flashes on hits
    "intro":   dict(drop_strobe=0, build_strobe=False, speed=0.45, bright=0.7, flash=False),
    "opener":  dict(drop_strobe=0.5, build_strobe=False, speed=0.75, bright=0.9, flash=True),
    "club":    dict(drop_strobe=2, build_strobe=True, speed=1.0, bright=1.0, flash=True),
    "rave":    dict(drop_strobe=4, build_strobe=True, speed=1.5, bright=1.0, flash=True),
    "sicko":   dict(drop_strobe=8, build_strobe=True, speed=2.0, bright=1.0, flash=True, strobe_fills=True),
}
STYLE_LABELS = {"intro": "Intro", "opener": "Opener", "club": "Club", "rave": "Rave", "sicko": "Sicko Mode"}
# older shows and settings used these names
STYLE_ALIASES = {"chill": "intro", "wedding": "opener", "party": "club", "sicko_mode": "sicko", "sickomode": "sicko"}
GENTLE_STYLES = ("intro", "opener")

# How long a look holds before the autopilot changes one layer of it, in beats. An LD holds a look
# for a phrase (4 to 8 bars) and changes one thing at a time; the big changes are saved for the
# moments the music earns them (a drop, a new song, a breakdown).
LOOK_HOLD = {"intro": 32, "opener": 32, "club": 16, "rave": 16, "sicko": 8}
# the order layers change in during a groove: colour changes least often
LAYERS = ("effect", "movement", "beam", "effect", "movement", "palette")


def norm_style(v, default="club"):
    v = str(v or "").strip().lower().replace(" ", "_")
    v = STYLE_ALIASES.get(v, v)
    return v if v in STYLES else default


@dataclass
class CellLook:
    rgb: tuple = (0.0, 0.0, 0.0)
    intensity: float = 0.0
    strobe: float = 0.0          # 0 = off, 0..1 = strobe speed
    pan: float = 0.5
    tilt: float = 0.5
    zoom: float | None = None    # 0 = widest, 1 = tightest (None: leave the fixture's set beam angle)
    gobo: int = -1               # -1 = open, n = n-th gobo
    prism: bool = False
    focus: float | None = None   # 0 = soft .. 1 = sharp (None: leave the fixture's focus)
    gobo_spin: float = 0.0       # -1..1, rotating gobos (0 = still)
    gobo_shake: bool = False
    prism_spin: float = 0.0      # -1..1


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(lerp(x, y, t) for x, y in zip(c1, c2))


def saturate(c, s):
    h, l, sat = colorsys.rgb_to_hls(*c)
    return colorsys.hls_to_rgb(h, l, min(1, sat * s))


def is_whiteish(c):
    h, s, v = colorsys.rgb_to_hsv(*c)
    return s < 0.15 and v > 0.6


def hue_shift(c, deg):
    h, l, sat = colorsys.rgb_to_hls(*c)
    return colorsys.hls_to_rgb((h + deg / 360) % 1.0, l, sat)


# how groups relate to each other's colours (degrees of hue rotation per group)
HARMONIES = {"same": 0, "complement": 180, "split": 150, "triad": 120, "analogous": 35}


class Engine:
    def __init__(self, fixtures, style: str = "club"):
        self.fixtures = fixtures
        # each (fixture, cell) pair is one controllable light, ordered left to right
        self.cells = []
        for f in sorted(fixtures, key=lambda f: f.x):
            if not f.profile.is_light and not f.profile.is_mover:
                continue                      # pure effects machines (fog, sparks...) get no look
            for c in range(f.profile.cells):
                self.cells.append((f, c))
        self.n = len(self.cells)
        self.sfx_fixtures = [f for f in fixtures if f.profile.sfx]
        # effects machines. Cold sparks need ARM then FIRE and never fire from autopilot.
        self.sfx = dict(fog_hold=False, fog_until=0.0, haze=0.0, bubbles=False,
                        sparks_armed_until=0.0, sparks_until=0.0, sparks_hold=False,
                        sparks_height=0.8, auto_fog=False, last_auto_fog=-999.0, next_timed_fog=0.0,
                        co2_hold=False, co2_hold_since=0.0, co2_until=0.0, auto_co2=False, last_auto_co2=-999.0)
        # effects-machine settings (saved in the show file; see sfx_set)
        self.sfx_cfg = copy.deepcopy(SFX_DEFAULTS)
        self.positions = []          # [{"name", "pan_tilt": {fixture: {"pan", "tilt"}}}]
        self.cue_index = -1
        self.trans_from = None       # looks captured when a cue starts/ends, for fades
        self.trans_start = 0.0
        self.trans_dur = 0.0
        self.last_pre = None
        self.warning = ""
        self.lock = threading.Lock()
        self.style = norm_style(style)
        self.section = "silence"
        self.section_since = 0.0
        self.music_since = 0.0
        self.section_beat = 0.0
        self.palette = "sunset"
        self.palette_lock = None
        self.effect = "pulse"
        self.effect_lock = None
        self.effects = list(lib.LEGACY_EFFECTS)      # short names kept for old buttons; any library id works
        self.palette_pool = None     # limit autopilot palettes to one category (e.g. "wedding")
        self.movement = "figure8.spread.4"
        self.beam_look = {"zoom": 0.3, "gobo": -1, "prism": False, "spin": 0.0, "shake": False,
                          "focus": "sharp", "breathe": False, "prism_spin": 0.0, "since": 0.0}   # movers' beam look
        self.movement_lock = None
        self._build_groups()
        self.last_effect_change = 0
        self.last_palette_change = 0
        self.groove_level = 0.0
        self.build_start_level = 0.0
        self.rng = random.Random(7)
        # overrides set from the phone UI
        self.ov = dict(blackout=False, blinder=False, strobe=False, autopilot=True,
                       master=1.0, manual_color=hx("ff5a00"), fog=False,
                       scene=None, identify=None, position=None, mover_range=0.6)
        self.perf = copy.deepcopy(PERF_DEFAULTS)
        self.limits = {"strobe": "full", "master_max": 1.0}   # from Settings
        self.blocked_sfx = set()     # machines this venue doesn't allow (fog, haze, sparks, bubbles)
        self.bump_until = {}         # perf button -> monotonic time its bump ends
        self.fx_view = {"blinder": False, "strobe": None}
        self.strobe_override = None    # a pattern held from a pattern button (Stream Deck, MIDI), else None
        self.manual_groups = {}       # per-group manual colours
        self.bo_level = 0.0          # 0 = lights up, 1 = fully blacked out (fades with perf.blackout.fade)
        self._bo_t = time.monotonic()
        self.last_bpm = 120.0
        self.scenes = []             # [{"name": str, "looks": {fixture_name: {"color": "#rrggbb", "intensity": 0..1}}}]
        self.programmer = {}         # live edits from Rig Studio: {fixture_name: {"color", "intensity"}}
        self.prev_t = 0.0
        self.history = []            # recent section changes for the UI
        # drop prediction on the phrase grid (off by default; see _predict)
        self.predict_drops = False
        self.look_hold_beats = 0      # 0 = by vibe (LOOK_HOLD); otherwise beats between look changes
        self.last_look_change = 0.0
        self.color_phrase = 0
        self._last_phrase = None
        self._layer_i = 0
        self.drop_count = 0           # drops in the last 15 minutes: the big tricks build up over a set
        self.last_drop_t = -9999.0
        self.pre_drop = "none"        # none / blackout / lift, in the last half beat before a predicted drop
        self.phrase_anchor = None     # beat where the current breakdown (or kick run) started
        self.kick_run_start = None
        self.build_beat = None
        self.drop_plan = None         # {"beat": predicted drop beat, "fired": bool}
        self.drop_eta = None          # beats until the predicted drop, for the UI
        self._had_kick = False

    # ---------------------------------------------------------------- safety limits
    def style_now(self):
        """The vibe's settings with the global strobe limit applied."""
        st = dict(STYLES[self.style])
        if self.limits["strobe"] != "full":
            st.update(drop_strobe=0, build_strobe=False)
        return st

    # ---------------------------------------------------------------- groups
    def _build_groups(self):
        """Cells grouped by the fixture's group, so groups can run different effects.
        One plain line of 4+ identical lights is split into outer and inner pairs automatically."""
        groups = {}
        for idx, (f, _c) in enumerate(self.cells):
            groups.setdefault(f.group or "wash", []).append(idx)
        self.auto_groups = False
        if len(groups) == 1:
            # nobody set groups: moving heads get their own group, and a line of 4+ other
            # lights splits into outer and inner pairs
            idxs = next(iter(groups.values()))
            movers = [i for i in idxs if self.cells[i][0].profile.is_mover]
            rest = [i for i in idxs if i not in movers]
            fx = []
            for i in rest:
                if self.cells[i][0] not in fx:
                    fx.append(self.cells[i][0])
            new = {}
            if len(fx) >= 4:
                cx = sum(f.x for f in fx) / len(fx)
                ranked = sorted(fx, key=lambda f: -abs(f.x - cx))
                outer = set(id(f) for f in ranked[:len(fx) // 2])
                new["outer"] = [i for i in rest if id(self.cells[i][0]) in outer]
                new["inner"] = [i for i in rest if id(self.cells[i][0]) not in outer]
            elif rest:
                new[next(iter(groups))] = rest
            if movers and rest:
                new["movers"] = movers
            if len(new) > 1:
                groups, self.auto_groups = new, True
        self.groups = [{"name": k, "cells": v} for k, v in groups.items()]
        self.group_fx = ["pulse"] * len(self.groups)

    # ---------------------------------------------------------------- sections
    def _set_section(self, name, a):
        if name in ("silence", "ambient") or self.section in ("silence", "ambient"):
            self.music_since = a["t"]
        if name != self.section:
            self.section = name
            self.section_since = a["t"]
            self.section_beat = a["beat"]
            self.history.append((round(a["t"], 1), name))
            self.history = self.history[-12:]
            if name == "drop":
                now = time.monotonic()
                if self.sfx["auto_co2"] and now - self.sfx["last_auto_co2"] > self.sfx_cfg["auto_co2_gap"]:
                    self.sfx["co2_until"] = max(self.sfx["co2_until"], now + self.sfx_cfg["co2_secs"])
                    self.sfx["last_auto_co2"] = now
                if self.sfx["auto_fog"] and now - self.sfx["last_auto_fog"] > self.sfx_cfg["auto_fog_gap"]:
                    self.sfx["fog_until"] = max(self.sfx["fog_until"], now + self.sfx_cfg["auto_fog_secs"])
                    self.sfx["last_auto_fog"] = now
                # the drop is the moment the whole look is allowed to change at once
                self.drop_count = self.drop_count + 1 if a["t"] - self.last_drop_t < 900 else 1
                self.last_drop_t = a["t"]
                self._new_palette(a, force=True)
                self._new_effect(a, force=True)
            prev = self.history[-2][1] if len(self.history) > 1 else "silence"
            since_change = a["beat"] - self.last_look_change
            if name == "ambient" or (name == "groove" and prev in ("silence", "ambient")):
                # a new song: new colours and a new look
                self._new_palette(a, force=True)
                self._new_effect(a, force=True)
            elif name == "breakdown":
                # calm patterns and soft beams, and keep the colours unless they've been up a while
                if a["beat"] - self.last_palette_change >= 32:
                    self._new_palette(a, force=True)
                self._new_effect(a, force=True, parts=("effect", "beam"))
            elif name == "build":
                self._new_effect(a, force=True, parts=("beam",))
            elif name == "groove":
                # out of a drop or a breakdown: same colours, a calmer pattern (a breather)
                if since_change >= 8:
                    self._new_effect(a, force=True, parts=("effect", "movement"))
            if name == "build":
                self.build_start_level = a["e_short"]

    def _decide(self, a):
        t, beat = a["t"], a["beat"]
        in_section = t - self.section_since
        beats_in = beat - self.section_beat
        kick = a["kick_present"]
        rising = a["e_short"] > a["e_long"] * 1.12 and a["high_short"] > a["high_long"] * 1.05
        jump = a["e_short"] > max(0.35, a["e_long"] * 1.15)
        s = self.section

        if a["silent_for"] > 2.0:
            return self._set_section("silence", a)
        if s == "drop":
            gone = a["since_kick"] > 2.5 * 60 / max(60, a["bpm"])
            if beats_in >= 16 or gone:
                return self._set_section("breakdown" if gone else "groove", a)
            return
        if kick:
            bass_back = a["low_short"] > a["low_long"] * 1.25
            if s in ("breakdown", "build") and bass_back and (jump or s == "build") and in_section > 1.0:
                return self._set_section("drop", a)
            if s in ("silence", "ambient"):
                return self._set_section("groove", a)
            if s == "groove" and rising and in_section > 8 and t - self.music_since > 20:
                return self._set_section("build", a)
            if s == "build" and (in_section > 20 or not rising and beats_in > 16):
                return self._set_section("groove", a)
            if s not in ("build",):
                return self._set_section("groove", a)
            return
        # no kick drum
        if s in ("groove", "drop") and a["since_kick"] > 1.5:
            return self._set_section("breakdown", a)
        if s == "breakdown" and rising and in_section > 2:
            return self._set_section("build", a)
        if s == "build" and in_section > 32:
            return self._set_section("breakdown", a)
        if s == "silence":
            return self._set_section("ambient", a)

    # ---------------------------------------------------------------- look director
    def look_hold(self):
        """Beats a look holds before one layer of it changes."""
        h = self.look_hold_beats or LOOK_HOLD.get(self.style, 16)
        if self.section in ("ambient", "breakdown"):
            h *= 2                       # quiet parts change even less
        return h

    def _direct(self, a):
        """Change one layer of the look on a phrase boundary once it has held long enough, the way
        an LD busks: colour for the section, a new pattern or position every few phrases, and
        never everything at once outside a drop or a new song."""
        beat = a["beat"]
        hold = self.look_hold()
        step = min(16, hold)                                  # 4-bar lines (2-bar for the fastest vibe)
        phrase = int((beat - self.section_beat) // step)     # counted from where the section started
        if phrase == self._last_phrase:
            return
        self._last_phrase = phrase
        if beat - self.last_look_change < hold - 0.5:
            return
        layer = LAYERS[self._layer_i % len(LAYERS)]
        self._layer_i += 1
        if layer == "palette":
            if beat - self.last_palette_change >= 2 * hold:
                self._new_palette(a)
            else:
                self._new_effect(a, parts=("effect",))
        elif self.section in ("ambient", "breakdown") and layer in ("movement", "beam"):
            self._new_effect(a, parts=("effect",))
        else:
            self._new_effect(a, parts=(layer,))

    # ---------------------------------------------------------------- drop prediction
    PHRASE = 16          # beats in 4 bars: builds and breakdowns come in multiples of this

    def _snap(self, beat, origin):
        """Round a beat down to the 4-bar grid that starts at origin."""
        return origin + self.PHRASE * math.floor((beat - origin) / self.PHRASE + 0.25)

    def _predict(self, a):
        """Phrase-grid drop prediction. Dance music drops land on a phrase boundary, so once a
        build is running we work out which boundary and switch to the drop look exactly on that
        beat, instead of waiting a beat or two to hear the kick come back.

        Costs a few comparisons per frame. Returns True when it handled this frame's section."""
        beat = a["beat"]
        lkb = a.get("last_kick_beat", beat - a["since_kick"] * a["bpm"] / 60)
        kick_now = a["kick_present"]
        # where phrases start: the first kick of a run (it takes 3 kicks to be sure), and the
        # beat after the last kick when the kick drum stops
        if kick_now and not self._had_kick:
            self.kick_run_start = round(lkb) - 2
        if not kick_now and self._had_kick:
            self.phrase_anchor = round(lkb) + 1
            if self.section == "build" and not self.drop_plan:
                self._set_section("breakdown", a)     # the kick stopped: that was a breakdown, not a build
                self.build_beat = None
        self._had_kick = kick_now
        s = self.section
        if s == "build" and self.build_beat is None:
            self.build_beat = beat
        if s != "build" and not (self.drop_plan and not self.drop_plan["fired"]):
            self.build_beat = None
        plan = self.drop_plan

        # a fired prediction: keep it if the kick came back, otherwise fall back quietly
        if plan and plan["fired"]:
            if beat >= plan["beat"] + 2:
                self.drop_plan = None
                if lkb < plan["beat"] - 0.3 and a["since_kick"] > 0.4:
                    self.phrase_anchor = plan["beat"]
                    self.build_beat = None
                    self._set_section("breakdown", a)
                    return True
            return s == "drop"

        # make a plan once a build has run for 2 bars
        # (a build over a running kick is left to the reactive detector: the kick never stops, so
        # the bass coming back is heard within a few frames, and guessing there caused false drops)
        if plan is None and s == "build" and self.build_beat is not None and a["silent_for"] < 1 and not kick_now:
            kick_build = False
            origin = self.kick_run_start if kick_build else self.phrase_anchor
            if origin is not None and beat - self.build_beat >= (16 if kick_build else 8):
                start = self._snap(self.build_beat, origin)
                if kick_build:
                    # build over a running kick: drop on the next 8-bar line
                    target = origin + 32 * math.ceil((start + 8 - origin) / 32)
                else:
                    # build is usually as long as the breakdown before it, at most 8 bars
                    target = start + max(self.PHRASE, min(32, start - origin))
                if target > beat:
                    self.drop_plan = plan = {"beat": target, "fired": False}
        if plan and not plan["fired"]:
            self.drop_eta = plan["beat"] - beat
            if s not in ("build", "breakdown") or self.drop_eta < -1:
                self.drop_plan, self.drop_eta = None, None
                return False
            if self.drop_eta <= 0:
                plan["fired"] = True
                self.drop_eta = None
                self._set_section("drop", a)
                self.section_beat = plan["beat"]
                return True
            return s == "build" and a["silent_for"] < 2.0   # hold the build until the drop
        self.drop_eta = None
        return False

    def _pattern_strobe(self, looks, pattern, beat, steps):
        """Autopilot's own strobe hits (Sicko Mode): the accent colour flashing in a pattern.
        Respects the strobe limit and each fixture's strobe rule."""
        if self.limits["strobe"] == "off":
            return
        if self.limits["strobe"] == "gentle":
            steps = min(steps, 2)
        rules = [(getattr(f, "fx_rules", None) or {}).get("strobe", "join") for f, _c in self.cells]
        who = [i for i, r in enumerate(rules) if r in ("join", "strobe")]
        who.sort(key=lambda i: (self.cells[i][0].x, self.cells[i][1], i))
        order = {i: k for k, i in enumerate(who)}
        step, frac = int(beat * steps), (beat * steps) % 1.0
        self.auto_strobe_frames = getattr(self, "auto_strobe_frames", 0) + 1
        for i, L in enumerate(looks):
            if i not in order:
                if rules[i] == "dark":
                    L.intensity = 0.0
                continue
            if pattern == "all":
                lit = frac < 0.5
            else:
                lit = strobe_active(pattern, step, order[i], len(who)) and frac < 0.5
            L.intensity, L.strobe = (1.0 if lit else 0.0), 0.0
            if lit:
                L.rgb = tuple(c + (1 - c) * 0.6 for c in L.rgb)     # towards white, keeping a hint of colour

    def pre_drop_level(self, beat):
        """Intensity multiplier for the last half beat before a predicted drop."""
        if self.pre_drop == "none" or not self.drop_plan or self.drop_plan["fired"]:
            return None
        eta = self.drop_plan["beat"] - beat
        return eta if 0 < eta <= 0.5 else None

    def _new_palette(self, a, force=False):
        if self.palette_lock:
            self.palette = self.palette_lock
            return
        self.palette = lib.pick_palette(self.rng, self.style, self.section, avoid=self.palette, pool=self.palette_pool)
        self.last_palette_change = int(a["beat"])
        self.last_look_change = a["beat"]
        self.color_phrase = 0
        self._new_harmony()

    def _new_harmony(self):
        """Groups get their own colours that belong together (complementary, split, triad, analogous),
        and one group is the 'accent' that is allowed to go white on hits and builds."""
        r = self.rng
        gentle = self.style in GENTLE_STYLES
        opts = ["same", "analogous", "analogous"] if gentle else ["complement", "split", "triad", "analogous", "same"]
        self.harmony = getattr(self, "harmony_lock", None) or r.choice(opts)
        ng = max(1, len(getattr(self, "groups", []) or [1]))
        self.accent_group = r.randrange(ng)

    def _group_of(self, i):
        for g, grp in enumerate(self.groups):
            if i in grp["cells"]:
                return g
        return 0

    def _accent_cells(self):
        """Cells allowed to go white: the accent group, or every other light when there's one group."""
        if not self.groups:
            return set()
        g = getattr(self, "accent_group", 0) % len(self.groups)
        cells = self.groups[g]["cells"]
        lights = [i for i, (f, _c) in enumerate(self.cells) if not f.profile.is_mover]
        own = [i for i in cells if i in lights]
        if len(self.groups) == 1 or (lights and len(own) > len(lights) / 2):
            return set(cells[g % 2::2])        # a big group: every other light, never the whole rig
        return set(cells)

    def group_palette(self, pal, g):
        """Palette for group g: hue-rotated by the harmony, with near-whites swapped for real colour
        (straight white is kept for the accent group and for hits)."""
        deg = HARMONIES.get(getattr(self, "harmony", "same"), 0) * g
        out = [hue_shift(c, deg) if deg and not is_whiteish(c) else c for c in pal]
        coloured = [c for c in out if not is_whiteish(c)]
        if coloured and g != getattr(self, "accent_group", 0):
            out = [c if not is_whiteish(c) else coloured[i % len(coloured)] for i, c in enumerate(out)]
        return out

    def _new_effect(self, a, force=False, parts=("effect", "movement", "beam")):
        """Pick an effect per group (contrasting patterns), a beam look and a movement for the
        moving heads. `parts` limits which layers change."""
        sec = self.section if self.section in lib.SECTION_ENERGY["club"] else "groove"
        st = self.style_now()
        beat = a.get("beat", 0.0) if isinstance(a, dict) else 0.0
        self.last_look_change = beat
        if "beam" in parts:
            self._new_beam_look(sec, beat)
        if "movement" in parts:
            if self.movement_lock:
                self.movement = self.movement_lock
            else:
                self.movement = lib.pick_movement(self.rng, self.section, avoid=self.movement)
        if "effect" not in parts:
            return
        self.color_phrase = getattr(self, "color_phrase", 0) + 1     # rotate colours within the palette
        used = []
        for g, grp in enumerate(self.groups):
            if self.effect_lock:
                self.group_fx[g] = self.effect_lock
                continue
            eid = lib.pick_effect(self.rng, self.style, sec, len(grp["cells"]), avoid_patterns=used,
                                  allow_strobe=st["drop_strobe"] > 0 and sec == "drop")
            self.group_fx[g] = eid
            used.append(lib.EFFECTS[eid]["pattern"])
        if self.group_fx:
            self.effect = self.group_fx[0]
        self.last_effect_change = int(beat)

    def _new_beam_look(self, sec, beat=0.0):
        """Washes stay wide and open in calm parts; spots throw gobos in the groove; drops go tight,
        with a prism now and then. Size breathes with the phrase, gobos rotate or shake, focus goes
        soft and sharp. Gentle vibes never go fully tight, shake or use the prism."""
        r = self.rng
        gentle = self.style in GENTLE_STYLES
        wild = self.style in ("rave", "sicko")
        look = {"spin": 0.0, "shake": False, "focus": "sharp", "breathe": False, "prism_spin": 0.0, "since": beat}
        if sec in ("ambient", "breakdown", "silence"):
            look.update(zoom=0.1, gobo=r.randint(0, 7) if r.random() < 0.35 else -1, prism=False,
                        focus="soft", spin=r.choice((-0.15, 0.15)))
        elif sec == "build":
            look.update(zoom=0.2, gobo=-1, prism=False, focus="sharp")       # tightens as the build goes on
        elif sec == "drop":
            # save the tricks: the first drop of a set is a clean slam, later ones add the prism
            level = getattr(self, "drop_count", 1)
            look.update(zoom=0.6 if gentle else 1.0, gobo=r.randint(0, 7) if r.random() < 0.6 else -1,
                        prism=(not gentle) and level >= 2 and r.random() < (0.4 if level == 2 else 0.7))
            if look["gobo"] >= 0:
                look["spin"] = r.choice((-1, 1)) * (0.3 if gentle else r.uniform(0.5, 1.0))
                look["shake"] = wild and r.random() < 0.4
            if look["prism"]:
                look["prism_spin"] = r.choice((-1, 1)) * r.uniform(0.3, 0.8)
        else:   # groove
            look.update(zoom=r.uniform(0.25, 0.55), gobo=r.randint(0, 7) if r.random() < 0.6 else -1,
                        prism=False, breathe=r.random() < 0.6,
                        focus=r.choice(("sharp", "sharp", "breathe")))
            if look["gobo"] >= 0:
                look["spin"] = r.choice((-1, 1)) * r.uniform(0.15, 0.5 if gentle else 0.7)
                look["shake"] = False         # shake is a drop trick
            if look["prism"]:
                look["prism_spin"] = r.choice((-1, 1)) * r.uniform(0.2, 0.5)
        self.beam_look = look

    # ---------------------------------------------------------------- render
    def render(self, a) -> list[CellLook]:
        with self.lock:
            return self._render(a)

    def _render(self, a):
        st = self.style_now()
        self.last_beat = a["beat"]
        if self.ov["autopilot"]:
            if self.predict_drops and self._predict(a):
                pass
            else:
                self._decide(a)
        beat = a["beat"]
        if self.ov["autopilot"] and self.section in ("groove", "drop", "breakdown", "ambient"):
            self._direct(a)
        pal = PALETTES[self.palette_lock or self.palette]
        looks = [CellLook() for _ in range(self.n)]
        sp = st["speed"]
        bright = st["bright"]
        phase = beat % 1.0
        sec = self.section if self.ov["autopilot"] else "manual"
        beats_in = beat - self.section_beat

        if sec == "manual":
            for (f, _c), L in zip(self.cells, looks):
                L.rgb, L.intensity = self.manual_groups.get(f.group or "wash", self.ov["manual_color"]), 1.0
        elif sec == "silence":
            w = PALETTES["warm"]
            for i, L in enumerate(looks):
                L.rgb = w[i % len(w)]
                L.intensity = 0.18 + 0.05 * math.sin(a["t"] * 0.6 + i)
        elif sec == "ambient":
            self._run_groups(looks, pal, beat, a, lambda v: (0.25 + 0.35 * v) * (0.6 + 0.4 * a["e_short"]))
        elif sec == "breakdown":
            self._run_groups(looks, pal, beat, a, lambda v: (0.2 + 0.6 * v) * (0.6 + 0.4 * min(1, a["e_short"] * 1.5)))
        elif sec == "build":
            # chase accelerates: 1 step/beat -> 2 -> 4 as the build goes on
            steps = 1 if beats_in < 8 else (2 if beats_in < 16 else 4)
            pos = int(beat * steps * sp) % max(1, self.n)
            ramp = min(1.0, 0.4 + beats_in / 24)
            whiten = min(0.7, beats_in / 32)
            acc = self._accent_cells()
            for i, L in enumerate(looks):
                g = self._group_of(i)
                gp = self.group_palette(pal, g)
                base = mix(gp[i % len(gp)], (1, 1, 1), whiten if i in acc else whiten * 0.25)
                L.rgb = base
                L.intensity = ramp * (1.0 if i == pos else 0.35)
                if st["build_strobe"] and beats_in > 28:
                    L.intensity, L.strobe = ramp, 0.6
        elif sec == "drop":
            # the hit: the accent group goes white, everyone else slams their own colour
            acc = self._accent_cells()
            if st["flash"] and beats_in < 1:
                for i, L in enumerate(looks):
                    gp = self.group_palette(pal, self._group_of(i))
                    L.rgb, L.intensity = ((1, 1, 1) if i in acc else saturate(gp[i % len(gp)], 1.4)), 1.0
            elif st["drop_strobe"] > 0 and beats_in < (1 if st["flash"] else 0) + st["drop_strobe"]:
                for i, L in enumerate(looks):
                    gp = self.group_palette(pal, self._group_of(i))
                    L.rgb, L.intensity, L.strobe = ((1, 1, 1) if i in acc else saturate(gp[i % len(gp)], 1.4)), 1.0, 0.85
                if st.get("strobe_fills"):
                    # Sicko: each drop gets a different strobe pattern, stepped on 1/16s
                    pat = ("chase", "random", "all", "alternate")[(self.drop_count - 1) % 4]
                    if pat != "all":
                        self._pattern_strobe(looks, pat, beat, 4)
            else:
                self._groove(looks, pal, beat, phase, a, sp, hard=True)
        else:  # groove
            self._groove(looks, pal, beat, phase, a, sp)
            if st.get("strobe_fills"):
                # Sicko: a strobe fill on the last beat of every 4-bar line, and the last two beats
                # of every 8-bar line, cycling through the patterns
                pos = (beat - self.section_beat) % 32
                line = int((beat - self.section_beat) // 16)
                if pos >= 30 or 15 <= pos < 16:
                    pat = ("random", "chase", "alternate", "all")[line % 4]
                    self._pattern_strobe(looks, pat, beat, 4)

        # autopilot movement for moving heads (gentle, beat-locked figure-eight)
        rng_ = self.ov["mover_range"]
        movers = [i for i, (f, _c) in enumerate(self.cells) if f.profile.is_mover]
        for i, (f, _c) in enumerate(self.cells):
            if not f.profile.is_mover:
                continue
            L = looks[i]
            k = movers.index(i)
            if sec in ("groove", "drop", "build", "breakdown", "ambient"):
                mv = lib.MOVEMENTS.get(self.movement, lib.MOVEMENTS["still"])
                L.pan, L.tilt = lib.movement_cell(mv, k, k / max(1, len(movers) - 1), len(movers),
                                                  beat * sp, rng_ * (0.5 if sec in ("ambient", "breakdown") else 1.0))
            else:
                L.pan, L.tilt = 0.5, 0.62
            # zoom / gobo / prism follow the music
            if f.auto_beam and any(f.profile.has(x) for x in ("zoom", "gobo", "prism", "focus", "gobo_rot", "prism_rot")):
                bl = self.beam_look
                if sec == "build":
                    L.zoom = min(1.0, 0.2 + max(0.0, beats_in) / 32)
                elif bl.get("breathe"):     # size swells and tightens over 8 beats, neighbours out of step
                    L.zoom = max(0.0, min(1.0, bl["zoom"] + 0.22 * math.sin(2 * math.pi * (beat / 8 + k * 0.25))))
                else:
                    L.zoom = bl["zoom"]
                L.gobo, L.prism = bl["gobo"], bl["prism"]
                L.gobo_spin, L.gobo_shake, L.prism_spin = bl.get("spin", 0.0), bl.get("shake", False), bl.get("prism_spin", 0.0)
                fm = bl.get("focus", "sharp")
                L.focus = 0.15 if fm == "soft" else (0.55 + 0.4 * math.sin(2 * math.pi * beat / 16) if fm == "breathe" else 0.85)
                # a fresh gobo every 8 bars in the groove keeps it from going stale
                if sec == "groove" and bl["gobo"] >= 0 and beat - bl.get("since", 0.0) > 32:
                    bl["gobo"], bl["since"] = (bl["gobo"] + 1 + self.rng.randint(0, 3)) % 8, beat
            # autopilot moves inside the fixture's position limits (cues/positions are clamped at output)
            L.pan = f.pan_min + L.pan * (f.pan_max - f.pan_min)
            L.tilt = f.tilt_min + L.tilt * (f.tilt_max - f.tilt_min)

        # cue playback, position presets and the live programmer sit on top of autopilot
        overlay, pos_overlay = {}, {}
        cue = self.current_cue()
        if cue:
            overlay.update(cue.get("looks", {}))
            pos_overlay.update(cue.get("positions", {}))
        if self.ov["position"]:
            pr = next((x for x in self.positions if x["name"] == self.ov["position"]), None)
            if pr:
                pos_overlay.update(pr.get("pan_tilt", {}))
        for name, o in self.programmer.items():
            if "color" in o:
                overlay[name] = o
            if "pan" in o or "tilt" in o:
                pos_overlay[name] = {**pos_overlay.get(name, {}), **{k: o[k] for k in ("pan", "tilt") if k in o}}
        for i, (f, _c) in enumerate(self.cells):
            o = overlay.get(f.name)
            if o is not None:
                looks[i].rgb = hx(o.get("color", "#ffffff"))
                looks[i].intensity = float(o.get("intensity", 1.0)) / max(0.01, bright)
                looks[i].strobe = 0.0
            p = pos_overlay.get(f.name)
            if p is not None:
                looks[i].pan = float(p.get("pan", looks[i].pan))
                looks[i].tilt = float(p.get("tilt", looks[i].tilt))

        # crossfade from the look captured when a cue started or was released
        now = time.monotonic()
        if self.trans_from is not None and len(self.trans_from) == len(looks) and self.trans_dur > 0:
            k = (now - self.trans_start) / self.trans_dur
            if k >= 1:
                self.trans_from = None
            else:
                k = k * k * (3 - 2 * k)
                for L, F in zip(looks, self.trans_from):
                    L.rgb = mix(F.rgb, L.rgb, k)
                    L.intensity = lerp(F.intensity, L.intensity, k)
                    L.pan = lerp(F.pan, L.pan, k)
                    L.tilt = lerp(F.tilt, L.tilt, k)
        self.last_pre = copy.deepcopy(looks)

        if self.ov["identify"]:
            for i, (f, _c) in enumerate(self.cells):
                hit = f.name == self.ov["identify"]
                looks[i].rgb = (1, 1, 1) if hit else looks[i].rgb
                looks[i].intensity = (1.0 / max(0.01, bright)) if hit else looks[i].intensity * 0.1
                looks[i].strobe = 0.0

        # overrides
        for L in looks:
            L.intensity *= bright
        now = time.monotonic()
        if a.get("bpm"):
            self.last_bpm = float(a["bpm"])
        for k, until in list(self.bump_until.items()):
            if now >= until:
                self.ov[k] = False
                del self.bump_until[k]
        self.fx_view = {"blinder": bool(self.ov["blinder"]), "strobe": None}
        gnames = [(f.group or "wash") for f, _c in self.cells]
        fxr = [getattr(f, "fx_rules", None) or {} for f, _c in self.cells]

        def cell_mode(name, i, gm):
            """A fixture's own rule wins; otherwise its group's (on / dark / keep)."""
            r = fxr[i].get(name, "join")
            if r != "join":
                return {"ignore": "keep"}.get(r, r)
            return gm.get(gnames[i], "on")

        ps = self.perf["strobe"]
        div = STROBE_RATES.get(ps["rate"])
        if self.limits["strobe"] == "gentle" and div:
            div = min(div, 2)
        gate = 1.0 if div is None else (1.0 if (beat * div) % 1.0 < 0.5 else 0.0)
        can_strobe = self.limits["strobe"] != "off"

        def strobe_cell(L, col):
            if col is not None:
                L.rgb = col
            L.intensity = gate
            L.strobe = ps["speed"] if div is None else 0.0

        if self.ov["blinder"]:
            pb = self.perf["blinder"]
            col = self._fx_rgb(pb["color"])
            gm = pb.get("groups") or {}
            modes = [cell_mode("blinder", i, gm) for i in range(len(looks))]
            self.fx_view["blinder_mask"] = modes
            for L, mode in zip(looks, modes):
                if mode == "on" or (mode == "strobe" and not can_strobe):
                    L.rgb, L.intensity, L.strobe = (col or L.rgb), pb["level"], 0.0
                elif mode == "dark":
                    L.intensity, L.strobe = 0.0, 0.0
                elif mode == "strobe":
                    strobe_cell(L, col)
        if self.ov["strobe"] and can_strobe:
            col = self._fx_rgb(ps["color"])
            gm = ps.get("groups") or {}
            modes = [cell_mode("strobe", i, gm) for i in range(len(looks))]
            pattern = self.strobe_override or ps.get("pattern", "all")
            order, steps = [-1] * len(looks), None
            if pattern != "all":
                # patterns are stepped on the beat: the rate picks the step (Free = 1/16)
                steps = div or 4
                if self.limits["strobe"] == "gentle":
                    steps = min(steps, 2)
                who = [i for i, m in enumerate(modes) if m not in ("dark", "keep", "solid")]
                who.sort(key=lambda i: (self.cells[i][0].x, self.cells[i][1], i))
                for k, i in enumerate(who):
                    order[i] = k
                step, frac = int(beat * steps), (beat * steps) % 1.0
            for i, (L, mode) in enumerate(zip(looks, modes)):
                if mode == "dark":
                    L.intensity, L.strobe = 0.0, 0.0
                elif mode == "keep":
                    continue
                elif mode == "solid":          # steady full light while everything else strobes
                    L.rgb, L.intensity, L.strobe = (col or L.rgb), 1.0, 0.0
                elif pattern != "all":
                    if col is not None:
                        L.rgb = col
                    lit = strobe_active(pattern, step, order[i], len(who)) and frac < 0.5
                    L.intensity, L.strobe = (1.0 if lit else 0.0), 0.0
                else:
                    strobe_cell(L, col)
            # for the previs: what the strobe looks like when it flashes, and how fast
            self.fx_view["strobe"] = {"hz": round(4 + 10 * ps["speed"], 2) if div is None else None, "div": div,
                                      "pattern": pattern, "steps": steps, "order": order,
                                      "n": sum(1 for k in order if k >= 0), "mask": modes,
                                      "colors": ["#%02x%02x%02x" % tuple(int(max(0, min(1, c)) * 255) for c in L.rgb)
                                                 for L in looks]}
        # the half beat before a predicted drop: a short blackout (or a white lift), then the slam
        if self.ov["autopilot"] and self.pre_drop_level(a["beat"]) is not None:
            for i, L in enumerate(looks):
                if fxr[i].get("blackout") == "ignore":
                    continue
                if self.pre_drop == "blackout":
                    L.intensity, L.strobe = 0.0, 0.0
                else:
                    L.rgb, L.intensity = tuple(c + (1 - c) * 0.8 for c in L.rgb), 1.0
        # blackout, with an optional fade time
        dt, self._bo_t = now - self._bo_t, now
        target = 1.0 if self.ov["blackout"] else 0.0
        fade = self.perf["blackout"]["fade"]
        if fade <= 0:
            self.bo_level = target
        else:
            step = dt / fade
            self.bo_level = min(target, self.bo_level + step) if target > self.bo_level else max(target, self.bo_level - step)
        m0 = self.ov["master"] * self.limits["master_max"]
        m = m0 * (1.0 - self.bo_level)
        cap = {"off": 0.0, "gentle": 0.35}.get(self.limits["strobe"])
        for i, L in enumerate(looks):
            # house lights, aisle or emergency-path lights can ignore blackout
            mm = m0 if fxr[i].get("blackout") == "ignore" else m
            L.intensity = max(0.0, min(1.0, L.intensity * mm))
            if cap is not None:
                L.strobe = min(L.strobe, cap)
        return looks

    def _fx_rgb(self, c):
        """Resolve a blinder/strobe color setting. None means keep the current look's color."""
        if c == "look":
            return None
        if c == "manual":
            return self.ov["manual_color"]
        return FX_COLORS.get(c) or hx(c[1:])

    def set_perf(self, d: dict):
        """Update performance-button settings (validated). Unknown keys are ignored."""
        for name, cfg in (d or {}).items():
            if name not in self.perf or not isinstance(cfg, dict):
                continue
            cur = self.perf[name]
            if cfg.get("mode") in PERF_MODES:
                cur["mode"] = cfg["mode"]
            if "beats" in cfg:
                cur["beats"] = max(0.25, min(64.0, float(cfg["beats"])))
            if "guard" in cfg:
                cur["guard"] = bool(cfg["guard"])
            if name == "blackout" and "fade" in cfg:
                cur["fade"] = max(0.0, min(10.0, float(cfg["fade"])))
            if name == "blinder" and "level" in cfg:
                cur["level"] = max(0.05, min(1.0, float(cfg["level"])))
            if name in ("blinder", "strobe") and valid_fx_color(cfg.get("color")):
                cur["color"] = cfg["color"].lower()
            if name in ("blinder", "strobe") and isinstance(cfg.get("groups"), dict):
                cur["groups"] = {str(g)[:40]: m for g, m in cfg["groups"].items() if m in GROUP_FX_MODES and m != "on"}
            if name == "strobe":
                if cfg.get("pattern") in STROBE_PATTERNS:
                    cur["pattern"] = cfg["pattern"]
                if cfg.get("rate") in ("free", *STROBE_RATES):
                    cur["rate"] = cfg["rate"]
                if "speed" in cfg:
                    cur["speed"] = max(0.0, min(1.0, float(cfg["speed"])))
        return self.perf

    def _palette_at(self, pal, k):
        k = k * len(pal)
        i = int(k) % len(pal)
        return mix(pal[i], pal[(i + 1) % len(pal)], k - int(k))

    def _groove(self, looks, pal, beat, phase, a, sp, hard=False):
        energy = 0.55 + 0.45 * min(1.0, a["e_short"] / max(0.3, a["e_long"]))
        self._run_groups(looks, pal, beat, a, lambda v: energy * v, hard=hard)

    def _run_groups(self, looks, pal, beat, a, level, hard=False):
        """Each group runs its own effect across its own fixtures, with its colours rotated so
        neighbouring groups contrast."""
        sp = STYLES[self.style]["speed"]
        ng = max(1, len(self.groups))
        harm = getattr(self, "harmony", "same")
        shift = (max(1, len(pal) // ng) if ng > 1 else 0) if harm == "same" else 0
        base_pal = pal
        acc = self._accent_cells()
        for g, grp in enumerate(self.groups):
            pal = self.group_palette(base_pal, g)
            eff = lib.EFFECTS.get(self.group_fx[g] if g < len(self.group_fx) else "pulse", lib.EFFECTS["pulse"])
            if self.limits["strobe"] == "off" and eff["pattern"] in ("pop", "lightning"):
                eff = lib.EFFECTS["sparkle.beat"]       # no flashing effects when strobing is off
            cells = grp["cells"]
            n = len(cells)
            for k, idx in enumerate(cells):
                x = k / (n - 1) if n > 1 else 0.5
                inten, ck, white = lib.effect_cell(eff, k, x, n, beat * sp, a["t"], phrase=self.color_phrase)
                L = looks[idx]
                col = self._palette_at(pal, ((ck + g * shift) % len(pal)) / len(pal))
                if white:
                    col = mix(col, (1, 1, 1), min(1.0 if idx in acc else 0.3, white))
                L.rgb = saturate(col, 1.3) if hard else col
                L.intensity = max(0.0, min(1.0, level(inten)))

    # ---------------------------------------------------------------- cues + sfx
    def current_cue(self):
        if not self.ov["scene"]:
            return None
        return next((x for x in self.scenes if x["name"] == self.ov["scene"]), None)

    def _start_transition(self, dur):
        if self.last_pre is not None and dur > 0:
            self.trans_from = copy.deepcopy(self.last_pre)
            self.trans_start = time.monotonic()
            self.trans_dur = dur

    def _fire_cue(self, cue):
        self.warning = ""
        self._start_transition(float(cue.get("fade", 0) or 0))
        self.ov["scene"] = cue["name"]
        self.cue_index = self.scenes.index(cue)
        fx = cue.get("sfx") or {}
        now = time.monotonic()
        if fx.get("fog"):
            self.sfx["fog_until"] = max(self.sfx["fog_until"], now + min(30, float(fx["fog"])))
        if "haze" in fx:
            self.sfx["haze"] = max(0.0, min(1.0, float(fx["haze"])))
        if "bubbles" in fx:
            self.sfx["bubbles"] = bool(fx["bubbles"])
        if fx.get("co2"):
            self.sfx["co2_until"] = max(self.sfx["co2_until"], now + min(3.0, float(fx["co2"])))
        if fx.get("sparks"):
            if self.sparks_armed():
                self.sfx["sparks_until"] = now + min(5.0, float(fx["sparks"]))
                self.warning = ""
            else:
                self.warning = f"Cue '{cue['name']}' wanted cold sparks but they are not armed"

    def sparks_armed(self):
        return time.monotonic() < self.sfx["sparks_armed_until"]

    def sfx_set(self, d: dict):
        """Update effects-machine settings (validated)."""
        c = self.sfx_cfg
        for k, lo, hi in (("fog_level", 0.05, 1.0), ("auto_fog_secs", 0.5, 30), ("auto_fog_gap", 10, 900),
                          ("timer_every", 0.5, 60), ("timer_secs", 0.5, 30),
                          ("co2_secs", 0.2, 3.0), ("auto_co2_gap", 15, 900)):
            if k in d and d[k] is not None:
                c[k] = max(lo, min(hi, float(d[k])))
        if "timer_on" in d:
            c["timer_on"] = bool(d["timer_on"])
            self.sfx["next_timed_fog"] = time.monotonic() + 2 if c["timer_on"] else 0.0
        if "fan" in d:
            c["fan"] = None if d["fan"] in (None, "auto") else max(0.0, min(1.0, float(d["fan"])))
        return c

    def sfx_levels(self) -> dict:
        now = time.monotonic()
        sx = self.sfx
        if self.sfx_cfg["timer_on"] and now >= sx["next_timed_fog"] and not self.ov["blackout"]:
            sx["fog_until"] = max(sx["fog_until"], now + self.sfx_cfg["timer_secs"])
            sx["next_timed_fog"] = now + self.sfx_cfg["timer_every"] * 60
        armed = now < sx["sparks_armed_until"]
        if not armed:
            sx["sparks_hold"] = False
        sparks = armed and (sx["sparks_hold"] or now < sx["sparks_until"]) and not self.ov["blackout"]
        if sx["co2_hold"] and now - sx["co2_hold_since"] > CO2_MAX_HOLD:
            sx["co2_hold"] = False
        co2 = (sx["co2_hold"] or now < sx["co2_until"]) and not self.ov["blackout"]
        b = self.blocked_sfx
        levels = {
            "co2": 1.0 if co2 else 0.0,
            "fog": self.sfx_cfg["fog_level"] if (sx["fog_hold"] or now < sx["fog_until"]) else 0.0,
            "haze": sx["haze"], "fan": sx["haze"] if self.sfx_cfg["fan"] is None else self.sfx_cfg["fan"],
            "bubbles": 1.0 if sx["bubbles"] else 0.0,
            "sparks": 1.0 if sparks else 0.0,
            "sparks_height": sx["sparks_height"],
        }
        for m in b:                  # the venue said no: the machine never gets a signal
            levels[m] = 0.0
            if m == "haze":
                levels["fan"] = 0.0
        return levels

    def sfx_status(self) -> dict:
        now = time.monotonic()
        lv = self.sfx_levels()
        return {"fog": lv["fog"] > 0, "fog_hold": self.sfx["fog_hold"], "haze": self.sfx["haze"],
                "bubbles": self.sfx["bubbles"], "sparks_armed": self.sparks_armed(),
                "sparks_armed_left": max(0, int(self.sfx["sparks_armed_until"] - now)),
                "sparks_firing": lv["sparks"] > 0, "auto_fog": self.sfx["auto_fog"],
                "co2": lv["co2"] > 0, "auto_co2": self.sfx["auto_co2"],
                "fan": lv["fan"], "cfg": self.sfx_cfg, "blocked": sorted(self.blocked_sfx),
                "next_timed_fog": max(0, int(self.sfx["next_timed_fog"] - now)) if self.sfx_cfg["timer_on"] else None,
                "machines": sorted({r for f in self.sfx_fixtures for r in f.profile.sfx})}

    # ---------------------------------------------------------------- commands
    def command(self, action: str, value=None):
        with self.lock:
            now = time.monotonic()
            if action == "cue":
                cue = next((x for x in self.scenes if x["name"] == value), None)
                if cue is None:
                    raise ValueError(f"no cue named {value!r}")
                return self._fire_cue(cue)
            if action == "go":
                if not self.scenes:
                    raise ValueError("no cues in this show")
                nxt = (self.cue_index + 1) if self.ov["scene"] else max(0, self.cue_index + 1)
                return self._fire_cue(self.scenes[nxt % len(self.scenes)])
            if action == "back":
                if not self.scenes:
                    raise ValueError("no cues in this show")
                return self._fire_cue(self.scenes[max(0, self.cue_index - 1)])
            if action == "release":
                cue = self.current_cue()
                self._start_transition(float((cue or {}).get("fade", 1.0) or 1.0))
                self.ov["scene"] = None
                return
            if action == "position":
                self.ov["position"] = value if any(x["name"] == value for x in self.positions) else None
                return
            if action == "fog":
                self.sfx["fog_hold"] = bool(value)
                return
            if action == "fog_burst":
                self.sfx["fog_until"] = now + max(0.5, min(30.0, float(value or 3)))
                return
            if action == "haze":
                self.sfx["haze"] = max(0.0, min(1.0, float(value)))
                return
            if action == "bubbles":
                self.sfx["bubbles"] = (not self.sfx["bubbles"]) if value == "toggle" else bool(value)
                return
            if action == "co2":           # hold: on while held, cut off after CO2_MAX_HOLD
                on = bool(value)
                if on and not self.sfx["co2_hold"]:
                    self.sfx["co2_hold_since"] = now
                self.sfx["co2_hold"] = on
                return
            if action == "co2_burst":
                self.sfx["co2_until"] = now + max(0.2, min(3.0, float(value or self.sfx_cfg["co2_secs"])))
                return
            if action == "auto_co2":
                self.sfx["auto_co2"] = (not self.sfx["auto_co2"]) if value == "toggle" else bool(value)
                return
            if action == "auto_fog":
                self.sfx["auto_fog"] = (not self.sfx["auto_fog"]) if value == "toggle" else bool(value)
                return
            if action == "sparks_arm":
                # armed for 5 minutes, then disarms itself
                self.sfx["sparks_armed_until"] = now + float(value or 300) if value is not False else 0.0
                return
            if action == "sparks_disarm":
                self.sfx.update(sparks_armed_until=0.0, sparks_until=0.0, sparks_hold=False)
                return
            if action == "sparks_fire":
                if not self.sparks_armed():
                    raise ValueError("cold sparks are not armed")
                self.sfx["sparks_until"] = now + max(0.5, min(5.0, float(value or 2)))
                return
            if action == "sparks_hold":
                if value and not self.sparks_armed():
                    raise ValueError("cold sparks are not armed")
                self.sfx["sparks_hold"] = bool(value)
                return
            if action == "sparks_height":
                self.sfx["sparks_height"] = max(0.0, min(1.0, float(value)))
                return
            if action in ("stop_sfx", "sfx_stop"):
                self.sfx.update(fog_hold=False, fog_until=0.0, bubbles=False, sparks_armed_until=0.0,
                                sparks_until=0.0, sparks_hold=False, co2_hold=False, co2_until=0.0, auto_co2=False)
                return
            if action == "mover_range":
                self.ov["mover_range"] = max(0.0, min(1.0, float(value)))
                return
            if action == "perf":
                return self.set_perf(value)
            if action in ("perf_press", "perf_release"):
                name = value
                if name not in self.perf:
                    raise ValueError(f"press/release works on {', '.join(self.perf)}")
                mode = self.perf[name]["mode"]
                if action == "perf_release":
                    if mode == "flash":
                        self.ov[name] = False
                    return
                if mode == "flash":
                    on = True
                elif mode == "toggle":
                    on = not self.ov[name]
                else:   # bump: beat-length hit; pressing again during a bump restarts it
                    on = True
                    beats = self.perf[name]["beats"]
                    self.bump_until[name] = now + beats * 60.0 / max(40.0, min(240.0, self.last_bpm or 120.0))
                if mode != "bump":
                    self.bump_until.pop(name, None)
                action, value, from_press = name, on, True
            else:
                from_press = False
            if action in ("blackout", "blinder", "strobe", "autopilot", "fog"):
                self.ov[action] = bool(value)
                if not value or not from_press:
                    self.bump_until.pop(action, None)   # an explicit on/off/toggle overrides a running bump
                if action == "blackout" and value:
                    # safety: a blackout cancels any cold spark burst instead of pausing it
                    self.sfx.update(sparks_until=0.0, sparks_hold=False, co2_hold=False, co2_until=0.0)
            elif action == "master":
                self.ov["master"] = max(0.0, min(1.0, float(value)))
            elif action == "style" and norm_style(value, None):
                self.style = norm_style(value)
            elif action == "palette":
                self.palette_lock = value if value in PALETTES else None
                if self.palette_lock:
                    self.palette = value
            elif action == "harmony":
                self.harmony_lock = value if value in HARMONIES else None
                self.harmony = self.harmony_lock or getattr(self, "harmony", "same")
            elif action == "palette_pool":
                self.palette_pool = value if value and any(value in p["tags"] for p in lib.PALETTES.values()) else None
                if self.palette_pool and not self.palette_lock:
                    self._new_palette({"beat": getattr(self, "last_beat", 0)})
            elif action == "effect":
                self.effect_lock = value if value in lib.EFFECTS else None
                if self.effect_lock:
                    self.effect = value
                    self.group_fx = [value] * len(self.groups)
            elif action == "movement":
                self.movement_lock = value if value in lib.MOVEMENTS else None
                if self.movement_lock:
                    self.movement = value
            elif action == "color":
                # "#rrggbb" for the whole rig, or {"color": "#rrggbb", "group": name} for one group
                if isinstance(value, dict) and value.get("group"):
                    self.manual_groups[str(value["group"])] = hx(str(value["color"]))
                else:
                    c = value.get("color") if isinstance(value, dict) else value
                    self.ov["manual_color"] = hx(str(c))
                    self.manual_groups = {}
                self.ov["autopilot"] = False
            elif action == "scene":
                cue = next((x for x in self.scenes if x["name"] == value), None)
                if cue:
                    self._fire_cue(cue)
                else:
                    self._start_transition(1.0)
                    self.ov["scene"] = None
            elif action == "identify":
                self.ov["identify"] = value or None
            elif action == "programmer":
                # value: {fixture_name: {"color": "#rrggbb", "intensity": 0..1}} merged in
                for name, look in (value or {}).items():
                    if look is None:
                        self.programmer.pop(name, None)
                    else:
                        self.programmer[name] = look
            elif action == "programmer_clear":
                self.programmer = {}
            elif action == "next":
                fake = {"beat": getattr(self, "last_beat", 0)}
                self._new_palette(fake)
                self._new_effect(fake)
