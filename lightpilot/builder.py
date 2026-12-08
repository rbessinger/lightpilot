"""Build a fixture profile for a light that isn't in the library.

Paste the DMX chart from the manual ("1 Red", "CH2: Green", "5 - Strobe 0-10 off") and LightPilot
guesses each channel's job; fix any guess in Rig Studio, then save. Profiles go to profiles/custom/,
which updates never touch.
"""
from __future__ import annotations

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CUSTOM = os.path.join(ROOT, "profiles", "custom")

ROLES = ["red", "green", "blue", "white", "amber", "uv", "lime", "cyan", "dimmer", "dimmer_strobe", "strobe",
         "pan", "pan_fine", "tilt", "tilt_fine", "zoom", "focus", "gobo", "gobo_rot", "prism", "prism_rot", "fog", "haze", "fan", "bubbles", "sparks", "sparks_height", "co2",
         "other"]
KINDS = ["par", "wash", "spot", "beam", "bar", "blinder", "strobe", "laser", "sfx"]

# first match wins, so the specific phrases come before the general words
_RULES = [
    (r"pan.*(fine|16)", "pan_fine"), (r"tilt.*(fine|16)", "tilt_fine"),
    (r"(pan|tilt).*speed|speed|p/t", "other"),
    (r"\bpan\b", "pan"), (r"\btilt\b", "tilt"),
    (r"dimm?er.*strobe|strobe.*dimm?er", "dimmer_strobe"),
    (r"strobe|shutter|flash", "strobe"),
    (r"master|dimm?er|intensity|brightness", "dimmer"),
    (r"\bred\b|^r$", "red"), (r"green|^g$", "green"), (r"\bblue\b|^b$", "blue"),
    (r"warm white|cool white|cold white|\bwhite\b|\bww\b|\bcw\b|^w$", "white"),
    (r"amber|^a$", "amber"), (r"\buv\b|ultra ?violet|^uv$", "uv"), (r"lime", "lime"), (r"cyan", "cyan"),
    (r"zoom", "zoom"), (r"focus", "focus"),
    (r"prism.*rot|rot.*prism", "prism_rot"), (r"prism", "prism"),
    (r"gobo.*(rot|spin|index)|(rot|spin).*gobo", "gobo_rot"), (r"gobo", "gobo"),
    (r"\bco2\b|co₂|cryo|\bjet\b|blast", "co2"),
    (r"haze", "haze"), (r"fog|smoke|output|pump", "fog"), (r"\bfan\b|blower", "fan"),
    (r"bubble", "bubbles"), (r"height", "sparks_height"), (r"spark|fire|ignit", "sparks"),
]
_LINE = re.compile(r"^\s*(?:ch(?:annel)?\.?\s*)?(\d{1,3})\s*[:.)\-–—]?\s*(.+?)\s*$", re.I)


def guess_role(text: str) -> str:
    t = text.lower().strip()
    for pat, role in _RULES:
        if re.search(pat, t):
            return role
    return "other"


def parse_channel_list(text: str) -> list[dict]:
    """'1 Red\\n2 Green\\n...' (any common manual format) -> [{'n', 'label', 'role'}] in channel order."""
    rows = {}
    for line in (text or "").splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        n, label = int(m.group(1)), m.group(2)
        if not 1 <= n <= 512 or n in rows:
            continue
        label = re.sub(r"\s*\(?\d{1,3}\s*[-–]\s*\d{1,3}\)?.*$", "", label).strip() or label   # drop value tables
        rows[n] = {"n": n, "label": label[:60], "role": guess_role(label)}
    if not rows:     # plain list without numbers: one channel per line
        for i, line in enumerate(l for l in (text or "").splitlines() if l.strip()):
            rows[i + 1] = {"n": i + 1, "label": line.strip()[:60], "role": guess_role(line)}
    out = [rows[k] for k in sorted(rows)]
    # numbering gaps become "other" channels so the footprint stays right
    full, want = [], 1
    for r in out:
        while want < r["n"]:
            full.append({"n": want, "label": "(not listed)", "role": "other"})
            want += 1
        full.append(r)
        want += 1
    return full


def build_profile(d: dict) -> dict:
    """Validate a builder form and turn it into LightPilot's profile JSON."""
    name = (d.get("name") or "").strip()
    brand = (d.get("manufacturer") or "").strip() or "Custom"
    if not name:
        raise ValueError("give the fixture a model name")
    chans = d.get("channels") or []
    if not chans:
        raise ValueError("add at least one channel")
    if len(chans) > 512:
        raise ValueError("too many channels")
    kind = d.get("kind") if d.get("kind") in KINDS else None
    seen, out = {}, []
    for c in chans:
        role = c.get("role") if c.get("role") in ROLES else "other"
        ch = {"role": role}
        # repeated colour channels are separate pixels (LED bars): Red, Green, Blue, Red, Green, Blue...
        if role in ("red", "green", "blue", "white", "amber", "uv", "lime", "cyan"):
            ch["cell"] = seen.get(role, 0)
            seen[role] = seen.get(role, 0) + 1
        if c.get("default") not in (None, ""):
            ch["default"] = max(0, min(255, int(c["default"])))
        if c.get("label"):
            ch["label"] = str(c["label"])[:60]
        out.append(ch)
    prof = {"manufacturer": brand, "name": name, "mode": (d.get("mode") or f"{len(out)}-channel").strip(),
            "channels": out, "source": "LightPilot fixture builder"}
    if kind:
        prof["kind"] = kind
    for k in ("beam_range",):
        v = d.get(k)
        if v and len(v) == 2:
            prof[k] = [float(v[0]), float(v[1])]
    for k in ("pan_range", "tilt_range"):
        if d.get(k):
            prof[k] = float(d[k])
    return prof


def save_profile(d: dict, folder: str = CUSTOM) -> str:
    prof = build_profile(d)
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", f"{prof['manufacturer']} {prof['name']} {prof['mode']}".lower()).strip("-")
    path = os.path.join(folder, slug + ".json")
    with open(path, "w") as f:
        json.dump(prof, f, indent=2)
    return path
