# Contributing to LightPilot

Thanks for helping. LightPilot is a beta, and the most valuable thing right now is **real-world testing**: real rigs, real DMX interfaces, real gigs. Bug reports and fixture requests are as welcome as code.

## Contributions and licensing

By opening a pull request or otherwise submitting code, docs, fixture profiles or other material to this repository, you agree that:

- it's your own work (or you have the right to submit it);
- you grant Ross Bessinger a perpetual, worldwide, royalty-free, irrevocable license to use, modify, sublicense and distribute it under the MIT License **or any other license, including commercial licenses**;
- you keep the copyright in your contribution.

This lets the project change its license for future versions or offer a paid edition without having to track down every contributor. Pull requests confirm this with a checkbox. The LightPilot name and logo are covered separately in [TRADEMARK.md](TRADEMARK.md).

## Reporting

Use the [issue forms](https://github.com/rbessinger/lightpilot/issues/new/choose). For bugs, include your version, computer, DMX interface and the end of `logs/lightpilot.log`.

## Running from source

```
git clone https://github.com/rbessinger/lightpilot.git && cd lightpilot
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m lightpilot --output sim --open        # no hardware needed
.venv/bin/python -m pytest -q tests                       # about 340 checks, about a minute
```

On Windows use `.venv\Scripts\python`. Set `LIGHTPILOT_NO_UPDATES=1` while developing so the updater leaves your working copy alone. Tests never touch your real `settings.json`.

## Project layout

| Path | What |
| --- | --- |
| `lightpilot/audio.py` | Analysis: auto-gain, kick detection, tempo, beat phase, energy and mood |
| `lightpilot/engine.py` | Sections, vibes, groups and harmony, effects, movers, SFX, cues, overrides |
| `lightpilot/library.py` | Palettes, effects and movements, and how autopilot picks them |
| `lightpilot/fixtures.py` | GDTF, Open Fixture Library and JSON profiles to channel roles |
| `lightpilot/output.py` | DMX frames, USB interfaces (ENTTEC Pro, Open DMX, uDMX), Art-Net, sACN, routing |
| `lightpilot/app.py` | The show, web server, HTTP/OSC commands, PIN and login |
| `lightpilot/midi.py`, `serato.py`, `builder.py`, `settings.py`, `updater.py` | What their names say |
| `lightpilot/*.html`, `static/lp.js` | Controller, Rig Studio (three.js), Settings, Run of show, Start page, shared nav and theme |
| `profiles/` | Fixture profiles (`ofl/` from the Open Fixture Library) |
| `shows/` | Example shows |
| `tests/` | pytest suite, test-track generator, offline runner |

## Sending changes

1. Fork, branch, and keep each pull request to one change.
2. Add or update tests for behavior changes. CI runs the suite on macOS, Windows and Linux.
3. Update the docs in `docs/` when something a user sees changes.
4. Plain language in the interface: say what a control does for the show, not how it works inside.

## Safety rules for code

These are deliberate. Please keep them:

- Autopilot never fires cold sparks, and never fires fog or CO2 unless the user turned the auto option on.
- Sparks need ARM, and arming expires.
- Held CO2 cuts out.
- Blackout and STOP kill sparks and CO2.
- Venue blocks and the strobe-off setting win over everything, including cues and MIDI.
