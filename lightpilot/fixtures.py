"""Fixture profiles: native JSON, GDTF (GDTF Share / grandMA3 export) and Open Fixture Library.

Every format is turned into one simple model: a list of DMX channels, each with a
role the engine understands (red, green, blue, amber, white, uv, dimmer, strobe,
dimmer_strobe, pan, tilt ...). Multi-cell fixtures (bars, combo FX) get a `cell`
index per channel so the engine can drive each cell separately.
"""
from __future__ import annotations

import json
import os
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

COLOR_ROLES = ("red", "green", "blue", "amber", "white", "uv", "lime", "cyan")
SFX_ROLES = ("fog", "haze", "fan", "bubbles", "sparks", "sparks_height", "co2")


@dataclass
class Channel:
    role: str                      # e.g. "red", "dimmer", "strobe", "pan", "other"
    cell: int = 0
    default: int = 0               # value sent for roles the engine does not drive
    # strobe channels: DMX value for "no strobe" and the slow..fast strobe range
    off: int = 0
    strobe_range: tuple = (10, 255)
    # combined dimmer/strobe channels (common on cheap pars)
    dim_range: tuple = (0, 255)
    open_value: int = 255
    fine_of: int | None = None     # index of the coarse channel this one refines
    on_value: int = 255            # SFX: value sent when active (e.g. a cold spark machine's fire value)
    presets: list = field(default_factory=list)   # color wheel / macro: [(dmx value, (r, g, b))]
    label: str = ""                # the channel's name in the fixture's manual / profile


@dataclass
class Profile:
    manufacturer: str
    name: str
    mode: str
    channels: list = field(default_factory=list)
    source: str = "json"
    # what the fixture is, for the previs and for limits (filled from the profile, or guessed)
    kind: str | None = None          # par, wash, spot, beam, bar, blinder, strobe, laser, sfx
    beam_range: tuple | None = None  # (min, max) beam angle in degrees
    pan_range: float | None = None   # total pan in degrees (e.g. 540)
    tilt_range: float | None = None  # total tilt in degrees (e.g. 270)
    zoom_range: tuple | None = None  # zoom channel (angle at DMX 0, angle at DMX 255)
    zoom_dir: int = 0                # +1: higher DMX = narrower beam, -1: wider, 0: unknown
    gobo: bool = False
    prism: bool = False
    categories: list = field(default_factory=list)
    note: str = ""                   # setup note from the profile, e.g. "set the fixture to 6-channel mode"

    def infer_kind(self):
        """Best guess for profiles that don't say what they are."""
        if self.kind:
            return self.kind
        if self.sfx and not self.is_light:
            self.kind = "sfx"
        elif self.is_mover:
            self.kind = "spot" if self.gobo else "wash"
        elif self.cells > 1:
            self.kind = "bar"
        else:
            self.kind = "par"
        if self.is_mover:
            self.pan_range = self.pan_range or 540.0
            self.tilt_range = self.tilt_range or 270.0
        return self.kind

    @property
    def footprint(self) -> int:
        return len(self.channels)

    @property
    def cells(self) -> int:
        cells = {c.cell for c in self.channels if c.role in COLOR_ROLES}
        return max(1, len(cells))

    @property
    def is_light(self) -> bool:
        return any(c.role in COLOR_ROLES or c.role in ("dimmer", "dimmer_strobe", "color_wheel") for c in self.channels)

    @property
    def is_mover(self) -> bool:
        return self.has("pan") or self.has("tilt")

    @property
    def sfx(self) -> list:
        return sorted({c.role for c in self.channels if c.role in SFX_ROLES})

    def has(self, role: str) -> bool:
        return any(c.role == role for c in self.channels)

    def describe(self) -> str:
        roles = ", ".join(c.role for c in self.channels)
        return f"{self.manufacturer} {self.name} [{self.mode}] {self.footprint}ch, {self.cells} cell(s): {roles}"


# ---------------------------------------------------------------- native JSON
def load_json_profile(path: str) -> Profile:
    with open(path) as f:
        d = json.load(f)
    chans = []
    for c in d["channels"]:
        chans.append(Channel(
            role=c["role"], cell=c.get("cell", 0), default=c.get("default", 0),
            off=c.get("off", 0), strobe_range=tuple(c.get("strobe", (10, 255))),
            dim_range=tuple(c.get("dim", (0, 255))), open_value=c.get("open", 255),
            on_value=c.get("on", 255), label=str(c.get("label") or c.get("name") or ""),
        ))
    pr = Profile(d.get("manufacturer", "Generic"), d.get("name", os.path.basename(path)),
                 d.get("mode", ""), chans, "json")
    pr.note = str(d.get("note", ""))
    for k in ("kind", "pan_range", "tilt_range", "gobo", "prism"):
        if k in d:
            setattr(pr, k, d[k])
    for k in ("beam_range", "zoom_range"):
        if k in d:
            setattr(pr, k, tuple(d[k]))
    return pr


# ---------------------------------------------------------------- GDTF
GDTF_ROLE = {
    "dimmer": "dimmer",
    "coloradd_r": "red", "colorrgb_red": "red",
    "coloradd_g": "green", "colorrgb_green": "green",
    "coloradd_b": "blue", "colorrgb_blue": "blue",
    "coloradd_ry": "amber", "coloradd_a": "amber", "coloradd_amber": "amber",
    "coloradd_w": "white", "coloradd_ww": "white", "coloradd_cw": "white",
    "coloradd_uv": "uv", "coloradd_gy": "lime", "coloradd_c": "cyan",
    "pan": "pan", "tilt": "tilt",
    "shutter1": "strobe", "shutter1strobe": "strobe",
    "fog": "fog", "fog1": "fog", "haze": "haze", "fan": "fan", "fan1": "fan",
}


def _dmx_value(s: str | None) -> int:
    """GDTF DMX values look like '128/1' (value/bytes). Return an 8-bit value."""
    if not s:
        return 0
    try:
        val, nbytes = s.split("/")
        val, nbytes = int(val), int(nbytes)
        return val >> (8 * (nbytes - 1)) if nbytes > 1 else val
    except ValueError:
        return 0


def list_gdtf_modes(path: str) -> list[str]:
    root = _gdtf_root(path)
    return [m.get("Name") for m in root.iter("DMXMode")]


def _gdtf_root(path: str):
    with zipfile.ZipFile(path) as z:
        return ET.fromstring(z.read("description.xml"))


def load_gdtf_profile(path: str, mode: str | None = None) -> Profile:
    root = _gdtf_root(path)
    ft = root.find("FixtureType")
    modes = list(root.iter("DMXMode"))
    if not modes:
        raise ValueError(f"{path}: no DMX modes")
    dm = modes[0]
    if mode:
        match = [m for m in modes if m.get("Name", "").lower() == mode.lower()]
        if not match:
            raise ValueError(f"mode '{mode}' not in {[m.get('Name') for m in modes]}")
        dm = match[0]

    raw = []        # (offset, role, geometry, channel extras)
    for ch in dm.iter("DMXChannel"):
        offs = ch.get("Offset") or ""
        if not offs or offs.lower() == "none":
            continue                       # virtual channel, no DMX footprint
        offsets = [int(o) for o in offs.split(",")]
        lc = ch.find("LogicalChannel")
        attr = (lc.get("Attribute") if lc is not None else "") or ""
        role = GDTF_ROLE.get(attr.lower(), "other")
        extra = {"label": attr}
        default = _dmx_value(ch.get("Default"))
        if lc is not None:
            funcs = list(lc.iter("ChannelFunction"))
            if funcs and ch.get("Default") is None:
                default = _dmx_value(funcs[0].get("Default"))
            if role == "strobe":
                # find open range and strobe range among channel functions / sets
                strobe_lo, open_v = None, None
                for fn in funcs:
                    a = (fn.get("Attribute") or "").lower()
                    frm = _dmx_value(fn.get("DMXFrom"))
                    if "strobe" in a and strobe_lo is None:
                        strobe_lo = frm
                    for cs in fn.iter("ChannelSet"):
                        nm = (cs.get("Name") or "").lower()
                        if "open" in nm and open_v is None:
                            open_v = _dmx_value(cs.get("DMXFrom"))
                        if "strobe" in nm and strobe_lo is None:
                            strobe_lo = _dmx_value(cs.get("DMXFrom"))
                    if open_v is None and ("open" in (fn.get("Name") or "").lower()):
                        open_v = frm
                if strobe_lo is not None:
                    extra["strobe_range"] = (strobe_lo, 255)
                extra["off"] = open_v if open_v is not None else 0
                default = extra["off"]
        raw.append((offsets, role, ch.get("Geometry", ""), default, extra))

    # Geometries that carry colour become separate cells (bars, multi-cell pars)
    color_geoms = []
    for _, role, geo, _, _ in sorted(raw, key=lambda r: r[0][0]):
        if role in COLOR_ROLES and geo not in color_geoms:
            color_geoms.append(geo)
    multi = len(color_geoms) > 1

    footprint = max(o for r in raw for o in r[0])
    chans = [Channel(role="other") for _ in range(footprint)]
    for offsets, role, geo, default, extra in raw:
        cell = color_geoms.index(geo) if (multi and geo in color_geoms) else 0
        coarse = offsets[0] - 1
        chans[coarse] = Channel(role=role, cell=cell, default=default, **extra)
        for fo in offsets[1:]:
            chans[fo - 1] = Channel(role=role + "_fine", cell=cell, fine_of=coarse, label=(extra.get("label") or role) + " fine")
    return Profile(ft.get("Manufacturer", "?"), ft.get("Name", "?"), dm.get("Name", ""),
                   chans, "gdtf")


# ---------------------------------------------------------------- Open Fixture Library
_OFL_COLOR = {"Red": "red", "Green": "green", "Blue": "blue", "Amber": "amber", "White": "white",
              "Warm White": "white", "Cold White": "white", "UV": "uv", "Lime": "lime", "Cyan": "cyan",
              "Indigo": "uv"}


def _ofl_value(v, res=255):
    """OFL default values: int, '50%' or a 16-bit int."""
    if isinstance(v, int):
        return v if v <= 255 else v >> 8
    if isinstance(v, str) and v.endswith("%"):
        try:
            return int(round(float(v[:-1]) / 100 * res))
        except ValueError:
            return 0
    return 0


def _deg(v):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and v.endswith("deg"):
        try:
            return float(v[:-3])
        except ValueError:
            return None
    return None


def _ofl_pixel_keys(d, repeat_for):
    mx = d.get("matrix", {})
    if isinstance(repeat_for, list):
        return repeat_for
    if "pixelKeys" in mx:
        keys = [k for z in mx["pixelKeys"] for y in z for k in y if k]
    else:
        x, y, z = (list(mx.get("pixelCount", [1, 1, 1])) + [1, 1, 1])[:3]
        if y == 1 and z == 1:
            keys = [str(i + 1) for i in range(x)]
        else:
            keys = [f"({i + 1}, {j + 1}, {k + 1})" if z > 1 else f"({i + 1}, {j + 1})"
                    for k in range(z) for j in range(y) for i in range(x)]
    groups = mx.get("pixelGroups", {})
    if isinstance(repeat_for, str) and repeat_for in groups and isinstance(groups[repeat_for], list):
        return groups[repeat_for]
    if repeat_for == "eachPixelABC":
        return sorted(keys)
    return keys


def _ofl_expand_mode(d, m):
    """Mode channel list with matrix inserts expanded: [(key, spec, pixel_index or None)]."""
    avail, tmpl = d.get("availableChannels", {}), d.get("templateChannels", {})
    alias = {}
    for k, spec in list(avail.items()) + list(tmpl.items()):
        for a in spec.get("fineChannelAliases", []):
            alias[a] = k
        for a in (spec.get("switchChannels") or {}).keys():
            alias.setdefault(a, k)
    out, pix_index = [], {}
    # template channels can also be named directly in a mode, e.g. "Warm White Left"
    resolved = {}
    if tmpl and d.get("matrix"):
        all_keys = _ofl_pixel_keys(d, "eachPixelXYZ")
        groups = list((d["matrix"].get("pixelGroups") or {}).keys())
        for tname, tspec in tmpl.items():
            for k in all_keys:
                resolved[tname.replace("$pixelKey", str(k))] = (tspec, k)
            for g in groups:       # a pixel group ("Master") drives the whole fixture as one cell
                resolved.setdefault(tname.replace("$pixelKey", g), (tspec, None))
    for item in m.get("channels", []):
        if item is None:
            out.append((None, {}, None))
        elif isinstance(item, dict) and item.get("insert") == "matrixChannels":
            keys = _ofl_pixel_keys(d, item.get("repeatFor", "eachPixelXYZ"))
            names = item.get("templateChannels", [])
            for k in keys:
                pix_index.setdefault(k, len(pix_index))
            order = [(k, n) for k in keys for n in names] if item.get("channelOrder", "perPixel") == "perPixel" \
                else [(k, n) for n in names for k in keys]
            for k, n in order:
                if n is None:
                    out.append((None, {}, None))
                else:
                    out.append((n.replace("$pixelKey", str(k)), tmpl.get(n, {}), pix_index[k], n))
        elif isinstance(item, str):
            if item in avail:
                out.append((item, avail[item], None))
            elif item in resolved:
                tspec, k = resolved[item]
                if k is None:
                    out.append((item, tspec, None))
                else:
                    pix_index.setdefault(k, len(pix_index))
                    out.append((item, tspec, pix_index[k]))
            else:
                # a fine channel or switching alias, possibly of a template channel
                base = alias.get(item)
                if base is None:
                    out.append((item, {}, None))
                else:
                    spec = avail.get(base) or tmpl.get(base, {})
                    out.append((item, {**spec, "_fine_of": base}, None))
    return [x if len(x) == 4 else (*x, None) for x in out]


def _ofl_caps(spec):
    if "capability" in spec:
        return [spec["capability"]]
    return spec.get("capabilities") or []


def _hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) if len(h) == 6 else None


def _ofl_presets(caps, wheels, key=""):
    """Single-colour slots of a colour wheel or macro channel: [(dmx centre, rgb)]."""
    out = []
    for c in caps:
        r = c.get("dmxRange", [0, 255])
        cols = None
        if c.get("type") == "ColorPreset":
            cols = c.get("colors")
        elif c.get("type") == "WheelSlot":
            wname = c.get("wheel") or key
            if "gobo" in wname.lower():
                continue
            wheel = wheels.get(wname, {}) if wheels else {}
            slots = wheel.get("slots", [])
            n = c.get("slotNumber")
            if isinstance(n, (int, float)) and float(n).is_integer() and 1 <= n <= len(slots):
                slot = slots[int(n) - 1]
                if slot.get("type") == "Open":
                    cols = ["#ffffff"]
                elif slot.get("type") == "Color":
                    cols = slot.get("colors")
        if cols and len(cols) == 1 and _hexrgb(cols[0]) is not None:
            out.append(((r[0] + r[1]) // 2, _hexrgb(cols[0])))
    colored = [c for _v, c in out if min(c) < 0.9]
    return out if len(out) >= 2 and colored else []


def _rot_presets(caps):
    """Rotation channel (gobo or prism): DMX values for stop and slow/fast in each direction."""
    out = []
    for c in caps:
        r = c.get("dmxRange")
        if not r:
            continue
        a, b = str(c.get("speedStart") or c.get("speed") or ""), str(c.get("speedEnd") or c.get("speed") or "")
        lo, hi = (r[0], r[1]) if "fast" not in a.lower() else (r[1], r[0])
        if "ccw" in (a + b).lower():
            out += [(lo, "ccw_slow"), (hi, "ccw_fast")]
        elif "cw" in (a + b).lower():
            out += [(lo, "cw_slow"), (hi, "cw_fast")]
        elif "stop" in (a + b).lower() or c.get("angle") is not None or c.get("angleStart") is not None:
            if not any(k == "stop" for _v, k in out):
                out.append((r[0], "stop"))
    return out if any(k.startswith("cw") or k.startswith("ccw") for _v, k in out) else []


def _ofl_channel(spec, cats, wheels=None, key=""):
    """Map one OFL channel to a LightPilot Channel."""
    caps = _ofl_caps(spec)
    types = {c.get("type") for c in caps}
    default = _ofl_value(spec.get("defaultValue", 0))
    ch = Channel("other", default=default)
    first = caps[0] if caps else {}
    t = first.get("type", "")
    if "Pan" in types and len(types - {"Pan", "NoFunction"}) == 0:
        ch.role = "pan"
    elif "Tilt" in types and len(types - {"Tilt", "NoFunction"}) == 0:
        ch.role = "tilt"
    elif types & {"ColorPreset", "WheelSlot"} and _ofl_presets(caps, wheels, key):
        ch.role = "color_wheel"
        ch.presets = _ofl_presets(caps, wheels, key)
        ch.default = ch.presets[0][0]
    elif t == "ColorIntensity" and len(caps) <= 2:
        ch.role = _OFL_COLOR.get(first.get("color"), "other")
    elif "Intensity" in types and ("ShutterStrobe" in types or "StrobeSpeed" in types):
        ch.role = "dimmer_strobe"
        for c in caps:
            r = c.get("dmxRange", [0, 255])
            if c.get("type") == "Intensity":
                ch.dim_range = (r[0], r[1])
            elif c.get("type") == "ShutterStrobe" and c.get("shutterEffect") == "Strobe":
                ch.strobe_range = (r[0], r[1])
            elif c.get("type") == "ShutterStrobe" and c.get("shutterEffect") == "Open":
                ch.open_value = r[0]
    elif t == "Intensity" and len(types) == 1:
        ch.role = "dimmer"
    elif "ShutterStrobe" in types or "StrobeSpeed" in types:
        ch.role = "strobe"
        opens = [c for c in caps if c.get("type") == "ShutterStrobe" and c.get("shutterEffect") == "Open"]
        strobes = [c for c in caps if c.get("type") in ("ShutterStrobe", "StrobeSpeed")
                   and c.get("shutterEffect", "Strobe") in ("Strobe",)]
        ch.off = opens[0]["dmxRange"][0] if opens and "dmxRange" in opens[0] else (0 if not opens else 255)
        if strobes and "dmxRange" in strobes[0]:
            ch.strobe_range = tuple(strobes[0]["dmxRange"])
        ch.default = ch.off
    elif t == "Zoom":
        ch.role = "zoom"
    elif t == "Focus":
        ch.role = "focus"
    elif types & {"WheelSlotRotation", "WheelRotation", "PrismRotation"} and not types & {"WheelSlot", "Prism"} \
            and _rot_presets(caps):
        ch.role = "prism_rot" if ("PrismRotation" in types or "prism" in key.lower()) else "gobo_rot"
        ch.presets = _rot_presets(caps)
        ch.default = next((v for v, k in ch.presets if k == "stop"), 0)
    elif types & {"WheelSlot", "WheelShake", "WheelRotation"} and "gobo" in str(first.get("wheel") or key).lower():
        ch.role = "gobo"
        slots = (wheels or {}).get(first.get("wheel") or key, {}).get("slots", [])
        for c in caps:
            n = c.get("slotNumber")
            if c.get("type") == "WheelSlot" and isinstance(n, (int, float)) and float(n).is_integer() and 1 <= n <= len(slots):
                kind = slots[int(n) - 1].get("type")
                if kind in ("Open", "Gobo") and "dmxRange" in c:
                    r = c["dmxRange"]
                    ch.presets.append(((r[0] + r[1]) // 2, "open" if kind == "Open" else "gobo"))
            if c.get("type") == "WheelShake" and isinstance(n, (int, float)) and 1 <= n <= len(slots) \
                    and slots[int(n) - 1].get("type") == "Gobo" and "dmxRange" in c:
                r = c["dmxRange"]
                ch.presets.append(((r[0] + r[1]) // 2, "shake"))
        ch.default = next((v for v, k in ch.presets if k == "open"), ch.default)
    elif "Prism" in types:
        ch.role = "prism"
        off = next((c for c in caps if c.get("type") == "NoFunction" and "dmxRange" in c), None)
        on = next((c for c in caps if c.get("type") == "Prism" and "dmxRange" in c), None)
        ch.off = off["dmxRange"][0] if off else 0
        ch.on_value = (on["dmxRange"][0] + on["dmxRange"][1]) // 2 if on else 255
        ch.default = ch.off
    elif t in ("FogOutput", "Fog"):
        haze = "Hazer" in cats or first.get("fogType") == "Haze"
        ch.role = "haze" if haze else "fog"
        if len(caps) > 1 and all("dmxRange" in c for c in caps):
            # e.g. 0-9 off, 10-255 output: send from the first "on" value up
            on = [c for c in caps if c.get("type") in ("FogOutput", "Fog")]
            ch.off = caps[0]["dmxRange"][0] if caps[0].get("type") not in ("FogOutput", "Fog") else 0
            ch.on_value = on[-1]["dmxRange"][1] if on else 255
    elif t in ("Rotation", "Speed") and "Fan" in cats:
        ch.role = "fan"
    return ch


def _ofl_kind(d, chans):
    cats = d.get("categories", [])
    roles = {c.role for c in chans}
    lens = d.get("physical", {}).get("lens", {})
    beam = lens.get("degreesMinMax")
    caps = [c for spec in d.get("availableChannels", {}).values() for c in _ofl_caps(spec)]
    has_gobo = any(c.get("type") in ("WheelSlot", "WheelShake", "WheelRotation") and "gobo" in str(c.get("wheel", "")).lower()
                   for c in caps) or any("gobo" in k.lower() for k in d.get("availableChannels", {}))
    has_prism = any(c.get("type") in ("Prism", "PrismRotation") for c in caps)
    if "Smoke" in cats or "Hazer" in cats or roles & {"fog", "haze", "co2"}:
        kind = "sfx"
    elif "Moving Head" in cats or "Scanner" in cats or roles & {"pan", "tilt"}:
        narrow = beam and beam[0] <= 4 and beam[1] <= 12
        if narrow:
            kind = "beam"
        elif has_gobo:
            kind = "spot"
        else:
            kind = "wash"
    elif "Pixel Bar" in cats:
        kind = "bar"
    elif "Blinder" in cats:
        kind = "blinder"
    elif "Strobe" in cats and not roles & set(COLOR_ROLES):
        kind = "strobe"
    elif "Laser" in cats:
        kind = "laser"
    elif "Matrix" in cats:
        kind = "bar"
    else:
        kind = "par"
    pan = next((c for c in caps if c.get("type") == "Pan"), {})
    tilt = next((c for c in caps if c.get("type") == "Tilt"), {})
    span = lambda c: (abs(_deg(c.get("angleEnd")) - _deg(c.get("angleStart")))
                      if _deg(c.get("angleEnd")) is not None and _deg(c.get("angleStart")) is not None else None)
    zoom = next((c for c in caps if c.get("type") == "Zoom"), None)
    zoom_range, zoom_dir = None, 0
    if zoom and _deg(zoom.get("angleStart")) is not None and _deg(zoom.get("angleEnd")) is not None:
        zoom_range = (_deg(zoom.get("angleStart")), _deg(zoom.get("angleEnd")))
        zoom_dir = 1 if zoom_range[0] > zoom_range[1] else -1
    elif zoom:
        a, b = str(zoom.get("angleStart", "")), str(zoom.get("angleEnd", ""))
        zoom_dir = 1 if (a, b) == ("wide", "narrow") else -1 if (a, b) == ("narrow", "wide") else 0
    return dict(kind=kind, beam_range=tuple(beam) if beam else None, pan_range=span(pan), tilt_range=span(tilt),
                zoom_range=zoom_range, zoom_dir=zoom_dir, gobo=has_gobo, prism=has_prism, categories=cats)


def load_ofl_profile(path: str, mode: str | None = None) -> Profile:
    """Open Fixture Library JSON (https://open-fixture-library.org), including pixel bars and fine channels."""
    with open(path) as f:
        d = json.load(f)
    modes = d.get("modes", [])
    m = modes[0]
    if mode:
        m = next(x for x in modes if x.get("name", "").lower() == mode.lower()
                 or x.get("shortName", "").lower() == mode.lower())
    cats = d.get("categories", [])
    entries = _ofl_expand_mode(d, m)
    chans, index_of = [], {}
    for i, (key, spec, pix, _tname) in enumerate(entries):
        if key is None:
            chans.append(Channel("other"))
            continue
        index_of.setdefault(key, i)
        if "_fine_of" in spec:
            coarse = index_of.get(spec["_fine_of"])
            base = _ofl_channel(spec, cats, d.get("wheels"), key)
            role = base.role + "_fine" if base.role in ("pan", "tilt", "dimmer") else "other"
            chans.append(Channel(role, cell=pix or 0, fine_of=coarse, label=key))
            continue
        ch = _ofl_channel(spec, cats, d.get("wheels"), key)
        ch.cell = pix or 0
        ch.label = key
        chans.append(ch)
    pr = Profile(d.get("manufacturerKey", os.path.basename(os.path.dirname(path))), d.get("name", "?"),
                 m.get("name", ""), chans, "ofl")
    for k, v in _ofl_kind(d, chans).items():
        setattr(pr, k, v)
    return pr


def load_profile(path: str, mode: str | None = None) -> Profile:
    low = path.lower()
    if low.endswith(".gdtf"):
        pr = load_gdtf_profile(path, mode)
    else:
        with open(path) as f:
            head = json.load(f)
        is_ofl = "availableChannels" in head or "templateChannels" in head or "modes" in head
        pr = load_ofl_profile(path, mode) if is_ofl else load_json_profile(path)
    pr.infer_kind()
    return pr


# ---------------------------------------------------------------- patch
@dataclass
class Fixture:
    name: str
    profile: Profile
    universe: int
    address: int                   # 1-based start address
    group: str = "wash"
    x: float = 0.0                 # stage position 0..1, left to right
    y: float = 0.0                 # height in metres (previs)
    z: float = 0.0                 # depth in metres, + toward audience (previs)
    aim: float = 0.0               # beam tilt in degrees below horizontal (90 = straight down, -90 = straight up)
    yaw: float = 0.0               # beam direction around vertical (0 = toward audience, 180 = toward back wall)
    beam: float = 25.0             # beam angle in degrees (previs)
    profile_path: str = ""
    mode: str | None = None
    # moving heads: how it's mounted and where it may point (0..1 of the full pan/tilt range)
    auto_beam: bool = True         # let the music drive zoom, gobos and prism (movers that have them)
    hung: bool = False             # hanging upside down from a truss
    fx_rules: dict = field(default_factory=dict)   # what BLINDER / STROBE / BLACKOUT do to this fixture
    invert_pan: bool = False
    invert_tilt: bool = False
    pan_min: float = 0.0
    pan_max: float = 1.0
    tilt_min: float = 0.0
    tilt_max: float = 1.0


FX_RULES = {"blinder": ("join", "ignore", "dark", "strobe"), "strobe": ("join", "ignore", "dark", "solid"),
            "blackout": ("join", "ignore")}


def clean_fx_rules(d) -> dict:
    """Only the non-default, valid rules."""
    out = {}
    for k, opts in FX_RULES.items():
        v = (d or {}).get(k) if isinstance(d, dict) else None
        if v in opts and v != "join":
            out[k] = v
    return out


def load_patch(path: str) -> list[Fixture]:
    base = os.path.dirname(os.path.abspath(path))
    with open(path) as f:
        d = json.load(f)
    return fixtures_from_dict(d, base)


def _unit(v) -> float:
    return max(0.0, min(1.0, float(v)))


def fixtures_from_dict(d: dict, base: str) -> list[Fixture]:
    out, cache = [], {}
    n = len(d.get("fixtures", []))
    for i, fx in enumerate(d.get("fixtures", [])):
        ppath = fx["profile"]
        full = ppath if os.path.isabs(ppath) else os.path.normpath(os.path.join(base, ppath))
        key = (full, fx.get("mode"))
        if key not in cache:
            cache[key] = load_profile(full, fx.get("mode"))
        out.append(Fixture(
            name=fx.get("name", f"Fixture {i + 1}"), profile=cache[key],
            universe=int(fx.get("universe", 0)), address=int(fx["address"]),
            group=fx.get("group", "wash"),
            x=float(fx.get("x", (i + 0.5) / max(1, n))), y=float(fx.get("y", 2.5)),
            z=float(fx.get("z", 0.0)), aim=float(fx.get("aim", 30.0)),
            yaw=float(fx.get("yaw", 0.0)), beam=float(fx.get("beam", 25.0)),
            profile_path=ppath, mode=fx.get("mode"),
            hung=bool(fx.get("hung", False)), fx_rules=clean_fx_rules(fx.get("fx_rules")), auto_beam=bool(fx.get("auto_beam", True)), invert_pan=bool(fx.get("invert_pan", False)),
            invert_tilt=bool(fx.get("invert_tilt", False)),
            pan_min=_unit(fx.get("pan_min", 0.0)), pan_max=_unit(fx.get("pan_max", 1.0)),
            tilt_min=_unit(fx.get("tilt_min", 0.0)), tilt_max=_unit(fx.get("tilt_max", 1.0)),
        ))
        f = out[-1]
        if f.pan_min > f.pan_max or f.tilt_min > f.tilt_max:
            raise ValueError(f"{f.name}: the lowest pan/tilt limit is above the highest")
    names = [f.name for f in out]
    dupes = {x for x in names if names.count(x) > 1}
    if dupes:
        raise ValueError(f"Fixture names must be unique: {', '.join(sorted(dupes))}")
    check_addresses(out)
    return out


def check_addresses(fixtures: list[Fixture]):
    used = {}
    for f_ in fixtures:
        if f_.address < 1:
            raise ValueError(f"{f_.name}: address must be 1 or higher")
        for a in range(f_.address, f_.address + f_.profile.footprint):
            k = (f_.universe, a)
            if k in used:
                raise ValueError(f"{f_.name} overlaps {used[k]} on universe {f_.universe + 1}, channel {a}")
            if a > 512:
                raise ValueError(f"{f_.name} runs past channel 512 on universe {f_.universe + 1}")
            used[k] = f_.name


def _kind(pr) -> dict:
    """What a profile is, so Rig Studio can draw it right before the rig is saved."""
    pr.infer_kind()
    return {"light": pr.is_light, "mover": pr.is_mover, "sfx": pr.sfx, "roles": [c.role for c in pr.channels],
            "kind": pr.kind, "beam_range": pr.beam_range, "pan_range": pr.pan_range, "tilt_range": pr.tilt_range,
            "zoom": bool(pr.zoom_range) or any(c.role == "zoom" for c in pr.channels),
            "gobo": pr.gobo, "prism": pr.prism}


_BRANDS = {}
_LIB_CACHE = {}


def _brand(profiles_dir, key):
    if not _BRANDS:
        try:
            with open(os.path.join(profiles_dir, "ofl", "manufacturers.json")) as f:
                _BRANDS.update({k: v["name"] for k, v in json.load(f).items()})
        except Exception:
            _BRANDS["_"] = "_"
    return _BRANDS.get(key, key.replace("-", " ").title())


def _scan_file(path, rel, fn, profiles_dir):
    if fn.lower().endswith(".gdtf"):
        modes = list_gdtf_modes(path)
        first = load_profile(path, modes[0]) if modes else None
        mode_info = []
        for m in modes:
            try:
                pr = load_profile(path, m)
                mode_info.append({"name": m, "footprint": pr.footprint, "cells": pr.cells, **_kind(pr)})
            except Exception:
                pass
        return {"path": rel, "manufacturer": first.manufacturer if first else "?",
                "name": first.name if first else fn, "format": "GDTF", "modes": mode_info,
                "kind": mode_info[-1]["kind"] if mode_info else "par"}
    if not fn.lower().endswith(".json") or fn in ("manufacturers.json",):
        return None
    with open(path) as f:
        d = json.load(f)
    if "modes" in d and ("availableChannels" in d or "templateChannels" in d):
        mode_info = []
        for m in d.get("modes", []):
            try:
                pr = load_profile(path, m.get("name"))
                mode_info.append({"name": m.get("name"), "footprint": pr.footprint, "cells": pr.cells, **_kind(pr)})
            except Exception:
                pass
        if not mode_info:
            return None
        # most capable mode first: that's the one Rig Studio picks by default
        best = max(range(len(mode_info)), key=lambda i: (mode_info[i]["cells"] > 1, mode_info[i]["footprint"]))
        mode_info.insert(0, mode_info.pop(best))
        brand_key = os.path.basename(os.path.dirname(path))
        return {"path": rel, "manufacturer": _brand(profiles_dir, brand_key), "name": d.get("name", fn),
                "format": "OFL", "modes": mode_info, "kind": mode_info[0]["kind"],
                "categories": d.get("categories", [])}
    if "channels" in d:
        pr = load_profile(path)
        return {"path": rel, "manufacturer": pr.manufacturer, "name": pr.name, "format": "JSON", "kind": pr.kind,
                "modes": [{"name": None, "label": pr.mode, "footprint": pr.footprint, "cells": pr.cells, **_kind(pr)}]}
    return None


def scan_library(profiles_dir: str) -> list[dict]:
    """Every profile under profiles/ (native JSON, Open Fixture Library JSON, GDTF), with its modes.
    Cached per file, so the ~200 bundled fixtures cost nothing after the first scan."""
    items = []
    for root, _, files in os.walk(profiles_dir):
        for fn in sorted(files):
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, profiles_dir)
            try:
                key = (path, os.path.getmtime(path))
                if key not in _LIB_CACHE:
                    _LIB_CACHE[key] = _scan_file(path, rel, fn, profiles_dir)
                if _LIB_CACHE[key]:
                    items.append(_LIB_CACHE[key])
            except Exception as e:
                items.append({"path": rel, "error": str(e)})
    items.sort(key=lambda x: (x.get("path", "").startswith("ofl"), x.get("manufacturer", ""), x.get("name", "")))
    return items
