"""Look library: palettes, intensity/colour effects and moving-head movements.

Everything here is data plus small pure functions, so the autopilot (engine.py) can pick
from hundreds of looks and the phone can browse them. Nothing in this file talks to DMX.

Palettes  ~250: hand-named festival / wedding / club sets + colour-theory sets for 24 hues.
Effects   ~160: patterns (chase, wave, sparkle, rainbow...) x direction x speed.
Movements ~130: shapes (circle, figure 8, fan, ballyhoo...) x phase spread x speed.
"""
from __future__ import annotations

import colorsys
import math

# ------------------------------------------------------------------ colour helpers


def hx(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) / 255 for i in (0, 2, 4))


def hsv(h, s=1.0, v=1.0):
    return colorsys.hsv_to_rgb((h % 360) / 360, s, v)


def to_hex(c):
    return "#%02x%02x%02x" % tuple(int(max(0, min(1, x)) * 255 + 0.5) for x in c)


HUE_NAMES = {0: "Red", 15: "Scarlet", 30: "Orange", 45: "Amber", 60: "Yellow", 75: "Lime", 90: "Chartreuse",
             105: "Spring", 120: "Green", 135: "Emerald", 150: "Jade", 165: "Aqua", 180: "Cyan", 195: "Sky",
             210: "Azure", 225: "Cobalt", 240: "Blue", 255: "Indigo", 270: "Violet", 285: "Purple",
             300: "Magenta", 315: "Fuchsia", 330: "Pink", 345: "Rose"}

# ------------------------------------------------------------------ palettes
# (id, display name, colours, tags). Tags drive the phone's categories and the autopilot's choices.
_CURATED = [
    # --- festival main stage
    ("sunset", "Sunset", "ff3c00 ff8a00 ff0055 ffb300", "festival warm"),
    ("ocean", "Ocean", "0040ff 00c8ff 6a00ff 00ffb4", "festival cool"),
    ("neon", "Neon", "ff00c8 00e5ff 7c00ff 00ff6a", "festival neon"),
    ("fire", "Fire", "ff0000 ff5a00 ffa000 ff2000", "festival warm"),
    ("royal", "Royal", "4b00ff ff00a0 0050ff b400ff", "festival cool deep"),
    ("tropical", "Tropical", "00ff80 ff6a00 00c0ff ff0080", "festival"),
    ("redbull", "Red, Navy & Gold", "d0021b 1e3a8a ffcc00 ff2a3a", "festival"),
    ("mainstage", "Main Stage", "ff0040 0030ff ffffff ff0040", "festival ice"),
    ("laser_grid", "Laser Grid", "00ff40 00ffff 00ff40 ffffff", "festival neon ice"),
    ("acid", "Acid", "b6ff00 ff00d4 00ffcc b6ff00", "festival neon"),
    ("bass_drop", "Bass Drop", "7a00ff ff0050 7a00ff 00a0ff", "festival deep"),
    ("magenta_storm", "Magenta Storm", "ff00b4 4000ff ff00b4 ffffff", "festival ice"),
    ("ultraviolet", "Ultraviolet", "5a00ff 9a00ff 2a00ff c000ff", "festival deep cool mono"),
    ("electric_blue", "Electric Blue", "0028ff 00b4ff ffffff 0028ff", "festival cool ice"),
    ("cyber", "Cyber", "00f0ff ff00a8 2a00ff 00f0ff", "festival neon cool"),
    ("synthwave", "Synthwave", "ff2a6d 05d9e8 d100d1 ff8a00", "festival retro neon"),
    ("miami", "Miami Nights", "ff2bd6 00e8ff ff7a00 ff2bd6", "festival retro neon"),
    ("vapor", "Vaporwave", "ff71ce 01cdfe 05ffa1 b967ff", "retro pastel neon"),
    ("lava", "Lava Lamp", "ff1a00 ff6a00 ff0090 ff1a00", "festival warm"),
    ("toxic", "Toxic", "39ff14 a0ff00 00ff90 ffffff", "festival neon ice"),
    ("hyperdrive", "Hyperdrive", "ffffff 00a0ff 6000ff ffffff", "festival ice cool"),
    ("afterburner", "Afterburner", "ff5000 ffffff ff0000 ffb000", "festival warm ice"),
    ("galaxy", "Galaxy", "3000ff ff00d0 00b0ff 9000ff", "festival deep"),
    ("aurora", "Aurora", "00ff9a 00c8ff 8a00ff 00ff9a", "festival cool nature"),
    ("techno_red", "Techno Red", "ff0000 600000 ff0000 ffffff", "festival mono ice deep"),
    ("berlin", "Berlin Warehouse", "ff0000 ffffff 0000ff ff0000", "festival ice"),
    ("ibiza", "Ibiza Sunrise", "ff6a3d ffb000 ff2d78 00c2ff", "festival warm"),
    ("desert", "Desert Festival", "ff7b00 ffb347 c2410c ff3d00", "warm nature"),
    ("jungle", "Jungle Rave", "00ff40 ffe600 00ff40 ff7a00", "festival nature"),
    ("ice_storm", "Ice Storm", "e8f6ff 00b4ff ffffff 7ad7ff", "cool ice pastel"),
    ("rainbow", "Rainbow", "ff0000 ff8000 ffff00 00ff00 0080ff 8000ff", "festival rainbow"),
    ("rainbow_neon", "Neon Rainbow", "ff0080 ff8000 c0ff00 00ffa0 00a0ff a000ff", "festival rainbow neon"),
    ("pride", "Pride", "e40303 ff8c00 ffed00 008026 004dff 750787", "rainbow"),
    # --- wedding / elegant
    ("warm", "Warm White", "ff9a40 ffb070 ff7a30 ffc890", "wedding warm soft"),
    ("champagne", "Champagne", "ffd7a0 ffc27a ffe8c8 ffb060", "wedding warm soft"),
    ("blush", "Blush", "ff8fb1 ffc2d4 ff6f91 ffd6e0", "wedding pastel soft"),
    ("rose_gold", "Rose Gold", "ff9a8a ffc0a0 ff7f7f ffd0b0", "wedding warm soft"),
    ("first_dance", "First Dance", "ff4d8d c44dff ff8fb1 7a4dff", "wedding romantic"),
    ("candlelight", "Candlelight", "ff8a1f ffa94d ff7300 ffbf73", "wedding warm soft"),
    ("garden", "Garden Party", "ffb3c6 b8f2c8 fff1a8 c9b6ff", "wedding pastel nature"),
    ("lavender", "Lavender Fields", "b49cff d2c2ff 9a7bff e6dcff", "wedding pastel cool"),
    ("blue_hour", "Blue Hour", "3a6bff 7a9cff ff9a6a 2f4fd6", "wedding cool soft"),
    ("emerald_gold", "Emerald & Gold", "00b26b ffcc33 00d47e ffb300", "wedding nature"),
    ("burgundy", "Burgundy & Gold", "a3002a ffb000 7a0020 ffcc4d", "wedding deep warm"),
    ("navy_blush", "Navy & Blush", "1a2fff ff8fb1 2b45ff ffc2d4", "wedding"),
    ("sage", "Sage & Cream", "9fd8a8 ffe9c4 b5e3b8 ffd9a0", "wedding pastel nature"),
    ("peach", "Peach Bellini", "ff9a6b ffc29e ff7f50 ffe0c8", "wedding warm pastel"),
    ("moonlight", "Moonlight", "a0c4ff dce9ff 7aa7ff ffffff", "wedding cool soft ice"),
    ("golden_hour", "Golden Hour", "ffb000 ff7a00 ffd27a ff9a3d", "wedding warm"),
    ("cherry_blossom", "Cherry Blossom", "ffb7c5 ff8fab ffe4ec ff6f91", "wedding pastel"),
    ("tiffany", "Robin's Egg", "57d9c8 a0f0e6 2ec4b6 e0fffb", "wedding pastel cool"),
    ("mitzvah", "Celebration Blue & Silver", "0050ff a0c8ff ffffff 2a7bff", "wedding cool ice"),
    # --- club / lounge
    ("lounge", "Lounge", "ff6a00 8a00ff ff2a6a 4a00ff", "club deep"),
    ("speakeasy", "Speakeasy", "ff8a00 b34700 ffb347 802b00", "club warm deep"),
    ("velvet", "Velvet", "8a0040 ff0060 4a0080 c0006a", "club deep"),
    ("deep_house", "Deep House", "2400ff 00a0ff 6a00ff 0060ff", "club cool deep"),
    ("disco", "Disco", "ff00a0 ffd000 00c0ff ff5000", "club retro festival"),
    ("studio54", "Studio 54", "ffcc00 ff0080 ffffff ffcc00", "club retro ice"),
    ("funk", "Funk", "ff7a00 b000ff ffd000 ff0060", "club retro"),
    ("hip_hop", "Hip-Hop Gold", "ffb000 7a00ff ffd84d 3a00ff", "club"),
    ("latin", "Latin Heat", "ff0030 ff9000 ffd000 ff0080", "club warm festival"),
    ("reggae", "Island", "ff0000 ffd000 00c040 ffd000", "club nature"),
    ("eighties", "Eighties", "ff00ff 00ffff ffff00 ff00ff", "retro neon"),
    ("arcade", "Arcade", "00ff00 ff00ff 00ffff ffff00", "retro neon"),
    ("noir", "Noir", "ffffff 4060ff ffffff 202060", "club ice cool"),
    # --- nature / seasonal
    ("forest", "Forest", "00a040 60d060 008030 a0ff80", "nature mono"),
    ("sea_glass", "Sea Glass", "7fffd4 40e0d0 b0ffe8 00c0b0", "nature pastel cool"),
    ("autumn", "Autumn", "ff5a00 c03000 ffa000 8a2000", "nature warm"),
    ("winter", "Winter", "a0d8ff ffffff 4aa0ff d0f0ff", "nature cool ice"),
    ("spring", "Spring", "b0ff70 ffb0e0 fff070 80e0ff", "nature pastel"),
    ("holiday", "Holiday", "ff0000 00c040 ffffff ff0000", "seasonal ice"),
    ("halloween", "Halloween", "ff6a00 8a00ff 00ff40 ff6a00", "seasonal"),
    ("hanukkah", "Hanukkah", "0050ff ffffff 4a90ff c8e0ff", "seasonal cool ice"),
    ("valentine", "Valentine", "ff0040 ff80a0 c00030 ffc0d0", "seasonal warm"),
    ("july4", "Fourth of July", "ff0000 ffffff 0030ff ff0000", "seasonal ice"),
    ("st_patricks", "Shamrock", "00c040 80ff80 00a030 ffd000", "seasonal nature"),
    ("new_year", "New Year's Eve", "ffd000 ffffff c0c0ff ffb000", "seasonal ice warm"),
    ("sports_red", "Game Day Red", "ff0000 ffffff 800000 ff0000", "sports ice"),
    ("sports_blue", "Game Day Blue", "0030ff ffffff ff6a00 0030ff", "sports ice"),
    ("sports_green", "Game Day Green", "00a040 ffd000 ffffff 00a040", "sports ice"),
]

# style -> palette tags the autopilot prefers (first tag list = groove/drop, second = calm sections)
STYLE_TAGS = {
    "intro": ({"analogous", "pastel", "cool", "deep", "nature", "soft", "gradient"}, {"pastel", "soft", "cool", "mono"}),
    "opener": ({"wedding", "warm", "romantic", "analogous", "pastel", "club", "retro"}, {"wedding", "soft", "warm"}),
    "club": ({"festival", "neon", "complementary", "split", "club", "retro", "duo", "triad"}, {"deep", "analogous", "mono", "club"}),
    "rave": ({"festival", "neon", "complementary", "triad", "square", "ice", "rainbow"}, {"deep", "mono", "cool"}),
    "sicko": ({"festival", "neon", "complementary", "square", "ice", "rainbow", "duo"}, {"deep", "mono", "neon"}),
}
STYLE_TAGS["chill"], STYLE_TAGS["wedding"] = STYLE_TAGS["intro"], STYLE_TAGS["opener"]   # older names

CATEGORY_ORDER = ["festival", "neon", "wedding", "warm", "cool", "pastel", "deep", "club", "retro", "nature",
                  "seasonal", "sports", "rainbow", "ice", "mono", "analogous", "duo", "complementary", "split",
                  "triad", "square", "gradient"]
CATEGORY_LABELS = {"ice": "With white", "mono": "Single color", "analogous": "Neighbors", "duo": "Two-tone",
                   "complementary": "Opposites", "split": "Split", "triad": "Triad", "square": "Four-way",
                   "gradient": "Gradients"}


def _contrast(cols):
    """0 = one colour family, 1 = colours spread round the wheel (good for drops)."""
    hs = [colorsys.rgb_to_hsv(*c) for c in cols]
    sat = [h for h in hs if h[1] > 0.25]
    if len(sat) < 2:
        return 0.15
    xs = sum(math.cos(h[0] * 2 * math.pi) for h in sat) / len(sat)
    ys = sum(math.sin(h[0] * 2 * math.pi) for h in sat) / len(sat)
    spread = 1 - math.hypot(xs, ys)
    has_white = any(h[1] < 0.2 and h[2] > 0.8 for h in hs)
    return min(1.0, spread + (0.25 if has_white else 0))


def _build_palettes():
    out = {}
    for pid, name, cols, tags in _CURATED:
        out[pid] = {"id": pid, "name": name, "colors": [hx(c) for c in cols.split()], "tags": set(tags.split())}
    for h, hn in HUE_NAMES.items():
        def add(pid, name, cols, tags):
            out[pid] = {"id": pid, "name": name, "colors": cols, "tags": set(tags.split())}
        cn = HUE_NAMES[(h + 180) % 360]
        add(f"mono_{h}", f"{hn} Only", [hsv(h), hsv(h, 1, .55), hsv(h, .6, 1), hsv(h, 1, .8)], "mono")
        add(f"analog_{h}", f"{hn} Drift", [hsv(h - 30), hsv(h), hsv(h + 30), hsv(h + 15)], "analogous")
        add(f"duo_{h}", f"{hn} & {HUE_NAMES[(h + 60) % 360]}", [hsv(h), hsv(h + 60), hsv(h), hsv(h + 60)], "duo")
        add(f"grad_{h}", f"{hn} Fade", [hsv(h), hsv(h + 30), hsv(h + 60), hsv(h + 90)], "gradient")
        add(f"split_{h}", f"{hn} Split", [hsv(h), hsv(h + 150), hsv(h), hsv(h + 210)], "split")
        add(f"ice_{h}", f"{hn} + White", [hsv(h), (1, 1, 1), hsv(h, 1, .7), hsv(h, .2, 1)], "ice festival")
        add(f"pastel_{h}", f"Soft {hn}", [hsv(h, .35), hsv(h + 25, .3), hsv(h - 25, .4), hsv(h, .2)], "pastel soft")
        if h < 180:
            add(f"comp_{h}", f"{hn} / {cn}", [hsv(h), hsv(h + 180), hsv(h + 10), hsv(h + 190)], "complementary festival")
        if h < 120:
            add(f"triad_{h}", f"{hn} Triad", [hsv(h), hsv(h + 120), hsv(h + 240)], "triad")
        if h < 90:
            add(f"square_{h}", f"{hn} Four-Way", [hsv(h), hsv(h + 90), hsv(h + 180), hsv(h + 270)], "square")
    for p in out.values():
        p["contrast"] = _contrast(p["colors"])
        warm = sum(1 for c in p["colors"] if colorsys.rgb_to_hsv(*c)[1] > .25 and
                   (colorsys.rgb_to_hsv(*c)[0] < 0.17 or colorsys.rgb_to_hsv(*c)[0] > 0.9))
        if warm >= len(p["colors"]) * 0.75 and p["id"].split("_")[0] in ("mono", "analog", "grad", "pastel"):
            p["tags"].add("warm")
        cool = sum(1 for c in p["colors"] if 0.45 < colorsys.rgb_to_hsv(*c)[0] < 0.75)
        if cool >= len(p["colors"]) * 0.75 and p["id"].split("_")[0] in ("mono", "analog", "grad", "pastel"):
            p["tags"].add("cool")
    return out


PALETTES = _build_palettes()


def palette_categories():
    counts = {}
    for p in PALETTES.values():
        for t in p["tags"]:
            counts[t] = counts.get(t, 0) + 1
    cats = [c for c in CATEGORY_ORDER if counts.get(c)]
    return [{"id": c, "label": CATEGORY_LABELS.get(c, c.capitalize()), "count": counts[c]} for c in cats]


def pick_palette(rng, style, section, avoid=None, pool=None):
    """Autopilot palette choice: style-appropriate, high contrast for drops, softer for calm sections."""
    busy, calm = STYLE_TAGS.get(style, STYLE_TAGS["club"])
    if pool:
        cands = [p for p in PALETTES.values() if pool in p["tags"]]
    else:
        tags = calm if section in ("ambient", "breakdown", "silence") else busy
        cands = [p for p in PALETTES.values() if p["tags"] & tags]
    if section == "drop" and style in ("club", "rave", "sicko"):
        hi = [p for p in cands if p["contrast"] >= 0.5]
        cands = hi or cands
    if section in ("ambient", "breakdown"):
        lo = [p for p in cands if p["contrast"] <= 0.6]
        cands = lo or cands
    cands = [p for p in cands if p["id"] != avoid] or list(PALETTES.values())
    # favour the hand-named sets a little: they're the "designed" looks
    weights = [1 if p["id"].split("_")[-1].isdigit() else 3 for p in cands]
    return rng.choices(cands, weights=weights, k=1)[0]["id"]


# ------------------------------------------------------------------ intensity / colour effects
# Each pattern returns (intensity 0..1, colour position k in palette units, white 0..1) for one cell.

PATTERNS = {
    # id: (label, category, spatial?, base energy 1-3)
    "pulse": ("Pulse", "Pulse", False, 2),
    "double": ("Heartbeat", "Pulse", False, 2),
    "breathe": ("Breathe", "Calm", False, 1),
    "color_step": ("Color Step", "Color", False, 2),
    "alternate": ("Odd / Even", "Pulse", False, 2),
    "split": ("Left / Right", "Pulse", False, 2),
    "sparkle": ("Sparkle", "Sparkle", False, 3),
    "twinkle": ("Twinkle", "Calm", False, 1),
    "chase": ("Chase", "Chase", True, 2),
    "comet": ("Comet", "Chase", True, 3),
    "bounce": ("Bounce", "Chase", False, 2),
    "wave": ("Wave", "Wave", True, 1),
    "sweep": ("Sweep", "Wave", True, 2),
    "fill": ("Fill Up", "Build", True, 2),
    "wipe": ("Color Wipe", "Color", True, 2),
    "rainbow": ("Rainbow Roll", "Color", True, 1),
    "stack": ("Stack", "Build", True, 3),
    "pop": ("Strobe Pops", "Sparkle", False, 3),
    "lightning": ("Lightning", "Sparkle", False, 3),
}
SPEEDS = {"slow": (0.25, "slow"), "half": (0.5, "half time"), "beat": (1.0, "on the beat"), "fast": (2.0, "double time")}
DIRS = {"ltr": "left to right", "rtl": "right to left", "out": "center out", "in": "outside in"}
_LEGACY_SPEED = {"pulse": "beat", "chase": "beat", "alternate": "beat", "wave": "slow", "color_step": "beat", "split": "half"}


def _build_effects():
    out = {}
    for pid, (label, cat, spatial, en) in PATTERNS.items():
        speeds = ["slow", "half", "beat"] if pid in ("breathe", "twinkle", "rainbow", "wave") else \
                 ["half", "beat", "fast"] if pid in ("pop", "lightning", "sparkle", "comet") else list(SPEEDS)
        for sp in speeds:
            mult, sp_label = SPEEDS[sp]
            energy = max(1, min(3, en + (1 if mult >= 2 else 0) - (1 if mult <= 0.25 else 0)))
            for d in (DIRS if spatial else [None]):
                eid = f"{pid}.{sp}" + (f".{d}" if d else "")
                name = label + (f" · {DIRS[d]}" if d else "") + f" · {sp_label}"
                out[eid] = {"id": eid, "name": name, "pattern": pid, "cat": cat, "speed": mult, "dir": d,
                            "energy": energy, "spatial": spatial}
    # the original six names keep working (saved shows, Companion buttons)
    for old, sp in _LEGACY_SPEED.items():
        base = next(v for v in out.values() if v["pattern"] == old and v["id"].startswith(f"{old}.{sp}"))
        out[old] = {**base, "id": old}
    return out


EFFECTS = _build_effects()
LEGACY_EFFECTS = list(_LEGACY_SPEED)


def effect_categories():
    cats = []
    for e in EFFECTS.values():
        if e["cat"] not in cats:
            cats.append(e["cat"])
    return cats


SECTION_ENERGY = {  # (min, max) energy the autopilot uses per section, per style
    "intro": {"ambient": (1, 1), "breakdown": (1, 1), "groove": (1, 1), "drop": (1, 2)},
    "opener": {"ambient": (1, 1), "breakdown": (1, 1), "groove": (1, 2), "drop": (2, 3)},
    "club": {"ambient": (1, 1), "breakdown": (1, 1), "groove": (2, 3), "drop": (3, 3)},
    "rave": {"ambient": (1, 2), "breakdown": (1, 2), "groove": (2, 3), "drop": (3, 3)},
    "sicko": {"ambient": (1, 2), "breakdown": (2, 2), "groove": (3, 3), "drop": (3, 3)},
}
SECTION_ENERGY["chill"], SECTION_ENERGY["wedding"] = SECTION_ENERGY["intro"], SECTION_ENERGY["opener"]
# quiet sections only use smooth patterns: no hard chases while someone gives a toast
CALM_PATTERNS = {"breathe", "twinkle", "wave", "rainbow", "sweep", "wipe", "color_step"}


def pick_effect(rng, style, section, n_cells, avoid_patterns=(), allow_strobe=False):
    lo, hi = SECTION_ENERGY.get(style, SECTION_ENERGY["club"]).get(section, (1, 3))
    cands = [e for e in EFFECTS.values()
             if lo <= e["energy"] <= hi and e["id"] not in LEGACY_EFFECTS
             and (n_cells >= 3 or not e["spatial"]) and (n_cells >= 2 or e["pattern"] not in ("alternate", "split", "bounce"))
             and (allow_strobe or e["pattern"] not in ("pop", "lightning"))
             and (section not in ("ambient", "breakdown") or e["pattern"] in CALM_PATTERNS)]
    fresh = [e for e in cands if e["pattern"] not in avoid_patterns]
    cands = fresh or cands or list(EFFECTS.values())
    return rng.choice(cands)["id"]


def _h(i, k):
    """Stable pseudo-random 0..1 per (cell, step)."""
    x = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return x - math.floor(x)


def _dir_pos(x, d):
    if d == "rtl":
        return 1 - x
    if d == "out":
        return abs(x - 0.5) * 2
    if d == "in":
        return 1 - abs(x - 0.5) * 2
    return x


def effect_cell(eff, i, x, n, beat, t, phrase=None):
    """One cell of an effect. i = index in group, x = position 0..1 in group, n = cells in group.
    Returns (intensity, k colour position, white mix).

    Intensity moves with the beat, colour does not: the colour position only moves when `phrase`
    changes (the engine's look director advances it on phrase boundaries, the way an LD holds a
    colour for a section). Without `phrase` it falls back to one step per 16 beats."""
    p, sp = eff["pattern"], eff["speed"]
    b = beat * sp
    ph = b % 1.0
    decay = math.exp(-ph * 4.0)
    pos = _dir_pos(x, eff["dir"]) if eff["dir"] else x
    bar = phrase if phrase is not None else int(beat) // 16
    if p == "pulse":
        return 0.3 + 0.7 * decay, i + bar, 0
    if p == "double":
        ph2 = (b * 2) % 1.0
        env = math.exp(-ph2 * 6) if ph < 0.5 else 0.15 * math.exp(-ph2 * 6)
        return 0.25 + 0.75 * env, i + bar, 0
    if p == "breathe":
        return 0.35 + 0.65 * (0.5 + 0.5 * math.sin(b * math.pi / 2)), i * 0.5 + bar, 0
    if p == "color_step":
        # neighbours hold different colours of the palette; the accent moves on the beat
        return 0.6 + 0.4 * decay, bar + i, 0
    if p == "alternate":
        on = (int(b) + i) % 2 == 0
        return (0.5 + 0.5 * decay) if on else 0.2, bar + (i % 2), 0
    if p == "split":
        left = x < 0.5 if n > 1 else True
        on = (int(b) % 2 == 0) == left
        return (1.0 if on else 0.25), 0 if left else 2, 0
    if p == "sparkle":
        step = int(b * 2)
        hit = _h(i, step) > 0.6
        return (0.25 + 0.75 * math.exp(-((b * 2) % 1) * 5)) if hit else 0.2, i + bar, 0.3 if hit else 0
    if p == "twinkle":
        w = 0.5 + 0.5 * math.sin(t * (0.8 + _h(i, 1)) * sp * 2 + _h(i, 2) * 6.28)
        return 0.25 + 0.6 * w, i + bar, 0
    if p == "chase":
        step = int(b) % max(1, n)
        idx = round(pos * (n - 1)) if n > 1 else 0
        return (1.0 if idx == step else 0.15), i + bar, 0
    if p == "comet":
        head = (b / max(1, n)) % 1.0 * (n)
        idx = pos * (n - 1) if n > 1 else 0
        d = (head - idx) % n
        return max(0.08, math.exp(-d * 1.6)), bar + idx * 0.3, 0.25 if d < 0.5 else 0
    if p == "bounce":
        if n < 2:
            return 0.3 + 0.7 * decay, bar, 0
        cyc = int(b) % (2 * (n - 1))
        step = cyc if cyc < n else 2 * (n - 1) - cyc
        return (1.0 if i == step else 0.15), i + bar, 0
    if p == "wave":
        return 0.15 + 0.85 * (0.5 + 0.5 * math.sin(2 * math.pi * (b / 4 - pos))), i + bar, 0
    if p == "sweep":
        f = ((b / 2) - pos) % 1.0
        return max(0.1, 1 - f * 2.2), bar + pos, 0
    if p == "fill":
        lvl = (b / 4) % 1.0 * 1.25
        return (1.0 if pos <= lvl else 0.1), bar, 0
    if p == "wipe":
        # a slow wipe: one new colour crosses the group every 8 bars
        cyc = b / 32
        return 1.0, bar + int(cyc) + (1 if pos <= (cyc % 1.0) else 0), 0
    if p == "rainbow":
        return 1.0, pos * 2 + b / 64, 0
    if p == "stack":
        k = int(b) % (n + 1) if n else 0
        idx = round(pos * (n - 1)) if n > 1 else 0
        return (1.0 if idx < k else 0.12) * (0.6 + 0.4 * decay), bar + (idx if idx < k else 0), 0
    if p == "pop":
        step = int(b * 2)
        hit = _h(i, step) > 0.82
        return (1.0 if hit and ((b * 2) % 1) < 0.25 else 0.3), i + bar, 1.0 if hit else 0
    if p == "lightning":
        step = int(b)
        burst = _h(step, 3) > 0.7 and ph < 0.18 and _h(i, step) > 0.3
        return (1.0 if burst else 0.25), bar, 1.0 if burst else 0
    return 0.5, i, 0


# ------------------------------------------------------------------ movements (moving heads)
SHAPES = {
    "circle": ("Circle", 2), "figure8": ("Figure 8", 2), "pan_sweep": ("Pan Sweep", 2), "tilt_sweep": ("Tilt Wave", 1),
    "ballyhoo": ("Ballyhoo", 3), "fan": ("Fan Out", 2), "crossfire": ("Crossfire", 3), "crowd": ("Crowd Sweep", 2),
    "sky": ("Sky Beams", 1), "flower": ("Flower", 2), "lissajous": ("Lissajous", 2),
}
SPREADS = {"sync": "together", "spread": "rolling", "mirror": "mirrored"}
BARS = {1: "fast", 2: "medium", 4: "slow", 8: "very slow"}


def _build_movements():
    out = {"still": {"id": "still", "name": "Still · center", "shape": "still", "spread": "sync", "bars": 4,
                     "energy": 1}}
    for sid, (label, en) in SHAPES.items():
        for spr, spr_l in SPREADS.items():
            for bars, bl in BARS.items():
                mid = f"{sid}.{spr}.{bars}"
                energy = max(1, min(3, en + (1 if bars == 1 else 0) - (1 if bars >= 8 else 0)))
                out[mid] = {"id": mid, "name": f"{label} · {spr_l} · {bl}", "shape": sid, "spread": spr,
                            "bars": bars, "energy": energy}
    return out


MOVEMENTS = _build_movements()
MOVE_ENERGY = {"silence": (1, 1), "ambient": (1, 1), "breakdown": (1, 2), "groove": (1, 2), "build": (2, 3), "drop": (2, 3)}


def pick_movement(rng, section, avoid=None):
    lo, hi = MOVE_ENERGY.get(section, (1, 2))
    cands = [m for m in MOVEMENTS.values() if lo <= m["energy"] <= hi and m["id"] != avoid and m["shape"] != "still"]
    return rng.choice(cands)["id"] if cands else "still"


def movement_cell(mv, i, x, n, beat, rng_):
    """Pan/tilt (0..1) for one moving head. rng_ = size of the movement (mover_range)."""
    shape = mv["shape"]
    if shape == "still":
        return 0.5, 0.62
    cyc = beat / (4 * mv["bars"])
    a = 2 * math.pi * cyc
    side = 1 if x >= 0.5 else -1
    if mv["spread"] == "spread":
        a += 2 * math.pi * (i / max(1, n))
    s_pan = side if mv["spread"] == "mirror" else 1
    P, T = 0.22 * rng_, 0.14 * rng_
    if shape == "circle":
        dp, dt = math.cos(a), math.sin(a)
    elif shape == "figure8":
        dp, dt = math.sin(a), math.sin(2 * a) * 0.8
    elif shape == "pan_sweep":
        dp, dt = math.sin(a), 0.0
    elif shape == "tilt_sweep":
        dp, dt = 0.0, math.sin(a + i * 0.8)
    elif shape == "ballyhoo":
        dp = math.sin(a * 1.0) * 0.7 + math.sin(a * 2.7 + i) * 0.3
        dt = math.sin(a * 1.6 + i * 1.3) * 0.8 + math.sin(a * 3.1) * 0.2
    elif shape == "fan":
        f = 0.5 + 0.5 * math.sin(a)
        dp, dt = (x - 0.5) * 2 * f * 1.4, -0.3
    elif shape == "crossfire":
        dp, dt = -side * (0.4 + 0.6 * math.sin(a)), 0.3 * math.cos(a)
    elif shape == "crowd":
        dp, dt = math.sin(a), 1.2
    elif shape == "sky":
        dp, dt = math.sin(a) * 0.6, -1.6
    elif shape == "flower":
        r = math.cos(3 * a)
        dp, dt = r * math.cos(a), r * math.sin(a)
    else:  # lissajous
        dp, dt = math.sin(3 * a), math.sin(2 * a)
    pan = 0.5 + P * dp * s_pan
    tilt = 0.62 + T * dt
    return max(0.0, min(1.0, pan)), max(0.0, min(1.0, tilt))


# ------------------------------------------------------------------ browse payload for the phone
def catalog():
    return {
        "palettes": [{"id": p["id"], "name": p["name"], "colors": [to_hex(c) for c in p["colors"]],
                      "tags": sorted(p["tags"])} for p in PALETTES.values()],
        "palette_categories": palette_categories(),
        "effects": [{"id": e["id"], "name": e["name"], "cat": e["cat"], "energy": e["energy"]}
                    for e in EFFECTS.values() if e["id"] not in LEGACY_EFFECTS],
        "effect_categories": effect_categories(),
        "movements": [{"id": m["id"], "name": m["name"], "shape": SHAPES.get(m["shape"], ("Still",))[0],
                       "energy": m["energy"]} for m in MOVEMENTS.values()],
    }
