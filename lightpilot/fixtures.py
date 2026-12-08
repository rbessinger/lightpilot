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
SFX_ROLES = ("fog", "haze", "fan", "bubbles", "sparks", "sparks_height")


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


@dataclass
class Profile:
    manufacturer: str
    name: str
    mode: str
    channels: list = field(default_factory=list)
    source: str = "json"

    @property
    def footprint(self) -> int:
        return len(self.channels)

    @property
    def cells(self) -> int:
        cells = {c.cell for c in self.channels if c.role in COLOR_ROLES}
        return max(1, len(cells))

    @property
    def is_light(self) -> bool:
        return any(c.role in COLOR_ROLES or c.role == "dimmer" for c in self.channels)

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
            on_value=c.get("on", 255),
        ))
    return Profile(d.get("manufacturer", "Generic"), d.get("name", os.path.basename(path)),
                   d.get("mode", ""), chans, "json")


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
        extra = {}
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
            chans[fo - 1] = Channel(role=role + "_fine", cell=cell, fine_of=coarse)
    return Profile(ft.get("Manufacturer", "?"), ft.get("Name", "?"), dm.get("Name", ""),
                   chans, "gdtf")


# ---------------------------------------------------------------- Open Fixture Library
def load_ofl_profile(path: str, mode: str | None = None) -> Profile:
    with open(path) as f:
        d = json.load(f)
    avail = d.get("availableChannels", {})
    modes = d.get("modes", [])
    m = modes[0]
    if mode:
        m = next(x for x in modes if x.get("name", "").lower() == mode.lower())
    chans = []
    for key in m["channels"]:
        if key is None:
            chans.append(Channel("other"))
            continue
        spec = avail.get(key, {})
        cap = spec.get("capability") or (spec.get("capabilities") or [{}])[0]
        t = cap.get("type", "")
        role = "other"
        if t == "Intensity":
            role = "dimmer"
        elif t == "ColorIntensity":
            role = {"Red": "red", "Green": "green", "Blue": "blue", "Amber": "amber",
                    "White": "white", "Warm White": "white", "Cold White": "white",
                    "UV": "uv", "Lime": "lime", "Cyan": "cyan"}.get(cap.get("color"), "other")
        elif t in ("ShutterStrobe", "StrobeSpeed"):
            role = "strobe"
        elif t == "Pan":
            role = "pan"
        elif t == "Tilt":
            role = "tilt"
        chans.append(Channel(role=role, default=spec.get("defaultValue", 0) if isinstance(spec.get("defaultValue"), int) else 0))
    return Profile(d.get("manufacturerKey", "?"), d.get("name", "?"), m.get("name", ""), chans, "ofl")


def load_profile(path: str, mode: str | None = None) -> Profile:
    low = path.lower()
    if low.endswith(".gdtf"):
        return load_gdtf_profile(path, mode)
    with open(path) as f:
        head = json.load(f)
    if "availableChannels" in head:
        return load_ofl_profile(path, mode)
    return load_json_profile(path)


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


def load_patch(path: str) -> list[Fixture]:
    base = os.path.dirname(os.path.abspath(path))
    with open(path) as f:
        d = json.load(f)
    return fixtures_from_dict(d, base)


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
        ))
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
    return {"light": pr.is_light, "mover": pr.is_mover, "sfx": pr.sfx, "roles": [c.role for c in pr.channels]}


def scan_library(profiles_dir: str) -> list[dict]:
    """Every profile under profiles/ (native JSON, OFL JSON, GDTF), with its modes."""
    items = []
    for root, _, files in os.walk(profiles_dir):
        for fn in sorted(files):
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, profiles_dir)
            try:
                if fn.lower().endswith(".gdtf"):
                    modes = list_gdtf_modes(path)
                    first = load_gdtf_profile(path, modes[0]) if modes else None
                    mode_info = []
                    for m in modes:
                        try:
                            pr = load_gdtf_profile(path, m)
                            mode_info.append({"name": m, "footprint": pr.footprint, "cells": pr.cells, **_kind(pr)})
                        except Exception:
                            pass
                    items.append({"path": rel, "manufacturer": first.manufacturer if first else "?",
                                  "name": first.name if first else fn, "format": "GDTF", "modes": mode_info})
                elif fn.lower().endswith(".json"):
                    with open(path) as f:
                        d = json.load(f)
                    if "availableChannels" in d:
                        mode_info = []
                        for m in d.get("modes", []):
                            info = {"name": m.get("name"), "footprint": len(m.get("channels", [])), "cells": 1}
                            try:
                                info.update(_kind(load_ofl_profile(path, m.get("name"))))
                            except Exception:
                                pass
                            mode_info.append(info)
                        items.append({"path": rel, "manufacturer": d.get("manufacturerKey", "?"),
                                      "name": d.get("name", fn), "format": "OFL", "modes": mode_info})
                    elif "channels" in d:
                        pr = load_json_profile(path)
                        items.append({"path": rel, "manufacturer": pr.manufacturer, "name": pr.name,
                                      "format": "JSON", "modes": [{"name": None, "label": pr.mode,
                                                                   "footprint": pr.footprint, "cells": pr.cells,
                                                                   **_kind(pr)}]})
            except Exception as e:
                items.append({"path": rel, "error": str(e)})
    return items
