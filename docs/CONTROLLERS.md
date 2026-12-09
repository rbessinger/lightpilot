# Controllers: MIDI, Stream Deck, OSC and more

Everything you can press on the phone controller can also come from hardware:

- **MIDI pads, keys, knobs and faders:** plug in and use MIDI learn on the Settings page. No other software is needed.
- **Stream Deck:** through [Bitfocus Companion](https://bitfocus.io/companion) (free), using plain HTTP or OSC.
- **OSC:** from TouchOSC, QLab, Lemur, Open Stage Control, a lighting console or a script.
- **HTTP:** a simple URL for every command, for anything that can open a web address.

All of them work at the same time as the phones and tablets, and they all stay in sync.

**The easiest way to set any of this up is the Mapping page:** pick **MIDI and Stream Deck** in the view menu (or open `/mapping`).

- **MIDI tab:** tap an action, then press the pad or move the fader. Every mapped action lights up green when you press its control, so you can check the whole layout by playing the controller.
- **Stream Deck tab:** lay out your deck visually (Mini, MK.2, Neo, +, XL or Pedal), or start from a starter layout. Then copy each key's address straight into the Stream Deck app. **Try it** fires a key from the page.

The rest of this guide explains the details.

---

## MIDI controllers (MIDI learn)

Any class-compliant USB MIDI device works: pad controllers (Akai APC Mini, MPD, Novation Launchpad), fader boxes (Korg nanoKONTROL, Launch Control XL), keyboards, and most DJ controllers when they're in MIDI mode.

### Set it up

The quickest way is the **Mapping page** (above). It works the same as the Settings page:

1. Plug the controller in before or after LightPilot starts.
2. Open **Settings** (the view menu, or the gear on the controller) and scroll to **MIDI controller**.
3. Pick your device in **Device**. The label next to it shows the last message received, so press a pad to check it's talking.
4. Next to an action, press **Learn**, then press the pad or move the fader you want for it. The row shows what it learned, for example `Note 36 (ch 1)` or `CC 7 (ch 1)`.
5. Repeat for each action. Mappings save immediately and come back every time LightPilot opens.
6. **Clear** removes a mapping. Learning a new control for an action replaces the old one.

### What you can map

| Kind | Actions |
| --- | --- |
| Buttons (pads, keys) | Every cue and every mover position by name, GO, Back, Back to party, Next look, **Blinder**, **Strobe**, **Blackout**, Fog (hold), Fog 3 s, Bubbles on/off, CO2 (hold), CO2 blast, Autopilot on/off, Stop all effects, Vibe: auto / Intro / Opener / Club / Rave / Sicko Mode |
| Faders and knobs | Master brightness, Haze level, Fog output (blast thickness), Fan speed |

- **Pads behave like the phone buttons.** Blinder, Strobe and Blackout follow their **Button settings** on the controller page: Flash (on while held), Toggle (tap on, tap off) or Bump (on for 1 to 16 beats). Change the behavior there, and the MIDI pad follows without re-learning.
- A **knob or fader mapped to a button** counts as pressed above halfway, which suits momentary CC buttons on DJ controllers.
- **Notes with velocity 0** count as a release, like most pad controllers send.
- Cold sparks are deliberately **not** MIDI-mappable. Arm and fire them from the phone or Companion, where it takes two separate actions.

### Tips for common controllers

- **Akai APC Mini / Launchpad:** map the bottom row to Blinder, Strobe, Blackout and GO, and a column of pads to the vibes. Their pads send notes, so Flash mode works naturally.
- **nanoKONTROL / Launch Control:** faders to Master, Haze, Fog output and Fan, and the transport buttons to GO, Back and Back to party.
- **DJ controllers:** most have a MIDI or "Utility" mode, or you can map spare pads (sampler or hot cue pages) while your DJ software ignores them. MIDI goes to every app that listens, so a pad you use in Serato also triggers LightPilot if you map it. Pick pads your DJ software doesn't use.
- **Two controllers?** LightPilot listens to one MIDI device at a time. Use one device, or combine them with your operating system's MIDI tools (macOS: Audio MIDI Setup's IAC bus; Windows: loopMIDI).

---

## Stream Deck

There are three ways to connect a Stream Deck. The Mapping page gives you each key's address for all of them:

1. **Stream Deck's own Website action** (no extra software). Drag **System > Website** onto a key, paste the key's address, and tick **GET request in background**. It fires on press only, so set Blinder, Strobe and Blackout to Toggle or Bump.
2. **The free Web Requests plugin** by BarRaider, from the Elgato Marketplace. It's more reliable than background website requests. Use method GET with the key's address.
3. **Bitfocus Companion with the LightPilot module** (below, recommended). It gives ready-made buttons, real press and release, live feedback, pages, and a deck plugged into another computer.

### Bitfocus Companion: the LightPilot module (recommended)

1. Install [Companion](https://bitfocus.io/companion) 4.x (3.5 and later also work).
2. Get the module file **lightpilot-companion.tgz**:
   - the **Download the LightPilot module** link on the Mapping page;
   - or `http://<LightPilot computer>:8080/static/companion/lightpilot-companion.tgz`;
   - or `lightpilot/static/companion/` in this repo.
3. In Companion, open **Modules**, choose **Import module package**, and pick the file.
4. Open **Connections**, add **LightPilot**, then enter the LightPilot computer's IP (`127.0.0.1` on the same computer), port 8080, and the control PIN if you set one.
5. Open **Presets**, then **LightPilot**, and drag buttons onto your Stream Deck pages:

   | Category | Buttons |
   | --- | --- |
   | Show | GO (shows the next cue's name), Back, Back to party, Next look, Autopilot, Stop FX, a section/BPM display |
   | Performance | Blinder, Strobe, Blackout, with press and release already wired, so they follow Flash/Toggle/Bump |
   | Vibe | One button per vibe, plus Auto. The active one lights up. |
   | Effects | Fog 3 s, fog hold, auto fog, haze 0/40/80, bubbles, CO2 blast and hold |
   | Cold sparks | Arm (shows the countdown), Disarm, Fire hold, Fire 3 s |
   | Master | 100/50/0 |
   | Cues and Positions | One button per cue and position in the loaded show. GO's next cue is highlighted, and the playing cue is green. |

The module also gives you actions with every option (cue by name, colors, harmony, fan, custom command), feedbacks (blackout, blinder, strobe, autopilot, vibe, cue playing, cue next, sparks armed, fog, CO2) and variables such as `$(lightpilot:next_cue)`, `$(lightpilot:bpm)` and `$(lightpilot:section)`. The source is in `companion-module/` in the repo.

### Bitfocus Companion: generic HTTP (without the module)

Companion turns a Stream Deck (or a phone, a tablet, or Stream Deck XL/+/Pedal) into buttons for anything on the network. LightPilot needs no plugin. It uses Companion's generic HTTP or OSC connections.

### Set it up (HTTP, simplest)

1. Install and open **Companion** on any computer on the same network, including the LightPilot computer itself.
2. In Companion, open **Connections** and add **Generic: HTTP Requests**. Set the **Base URL** to `http://<LightPilot computer IP>:8080/api/`. The start page and Settings show the address. If LightPilot runs on the same computer, use `http://127.0.0.1:8080/api/`.
3. Open **Buttons**, make a button, and add a **GET** action with the path from the table below, for example `go` or `fog/burst/3`.
4. For **Blinder / Strobe / Blackout**, put `blinder/press` in the button's **press** actions and `blinder/release` in its **release** actions. The button then behaves exactly like the phone's: flash, toggle or bump, whatever Button settings say.
5. If you set a **control PIN** (Settings, Phones and tablets), add `?pin=YOURPIN` to the end of every path, for example `go?pin=2468`.

### Using OSC instead

Add **Generic: OSC** in Companion, point it at the LightPilot computer, port **9000**, and send `/lightpilot/<path>` with an optional value. For example, `/lightpilot/fog/burst` with the value `3`, or `/lightpilot/haze` with `40`.

### Feedback (button lights)

`GET /api/status` returns JSON: current cue, next cue, section, BPM, vibe, autopilot, blackout, sparks armed, fog, haze, bubbles, CO2 and any warning. In Companion versions whose HTTP module can poll JSON into variables, use these to color buttons, for example red while sparks are armed.

### A good starter page

| Row | Buttons |
| --- | --- |
| 1 | GO · BACK · BACK TO PARTY · NEXT LOOK |
| 2 | BLINDER · STROBE · BLACKOUT · STOP ALL EFFECTS |
| 3 | INTRO · OPENER · CLUB · RAVE · SICKO · AUTO VIBE |
| 4 | FOG 3s · AUTO FOG · HAZE 40 · CO2 BLAST |
| 5 | First dance cue · Cake cue · Grand entrance cue · Couple center position |

Keep **sparks ARM** and **FIRE** on separate buttons, ideally on a separate page, and only give FIRE to people you trust with it.

---

## OSC (TouchOSC, QLab, consoles, scripts)

- **Port:** UDP 9000. Change it with `--osc-port`.
- **Address:** `/lightpilot/` followed by any path from the command table, with slashes. Values can go in the path (`/lightpilot/haze/40`) or as one argument (`/lightpilot/haze 40`): int, float or string.
- **QLab:** add a Network cue with a destination of the LightPilot computer, port 9000, OSC, and a message such as `/lightpilot/cue "First dance"`. Put it in your cue list where the moment happens.
- **TouchOSC:** set the connection to UDP, host = LightPilot computer, send port 9000. Give buttons addresses like `/lightpilot/blinder/press`. Send `release` on button up, or use `/lightpilot/blinder/on` and `/lightpilot/blinder/off`.

---

## Command reference (HTTP and OSC)

HTTP: `GET` or `POST` `http://<computer>:8080/api/<path>` · OSC: `/lightpilot/<path> [value]`.
Names with spaces go in URLs as `%20`, for example `cue/First%20dance`.

| What | Path | Notes |
| --- | --- | --- |
| Next cue / previous / back to autopilot | `go`, `back`, `release` | |
| Fire a cue by name | `cue/First%20dance` | |
| Moving-head position | `position/Couple%20center`, `position/release` | |
| Blinder, strobe, blackout (button behavior) | `blinder/press` + `blinder/release` | Also `strobe/…` and `blackout/…`. Follows Flash/Toggle/Bump. |
| Blinder, strobe, blackout (forced) | `blinder/on`, `blinder/off`, `blinder/toggle` | Also strobe and blackout. |
| Strobe pattern (hold) | `strobe/chase/press` + `strobe/chase/release` | Also `alternate`, `random` and `all`. Strobes in that pattern while held. |
| Strobe pattern (set) | `strobe/chase` | Sets the pattern the STROBE button uses. |
| Autopilot | `autopilot/on`, `autopilot/off`, `autopilot/toggle` | Off = manual color. |
| New look now | `next` | New palette, effects and movement. |
| Vibe | `vibe/intro`, `vibe/opener`, `vibe/club`, `vibe/rave`, `vibe/sicko`, `vibe/auto` | `style/…` works too. Picking one by hand turns auto off. |
| Auto vibe (by song / energy) | `auto_vibe/on`, `auto_vibe/off`, `auto_vibe/toggle` | |
| Master | `master/80` | 0 to 100. |
| Hold a palette / effect / movement | `palette/<id>`, `effect/<id>`, `movement/<id>`, or `…/auto` to release | IDs are listed at `/api/looks`. |
| Palette category | `pool/wedding`, `pool/neon`, `pool/all` | Keeps autopilot to those colors. |
| Group color harmony | `harmony/complement`, `split`, `triad`, `analogous`, `same`, `auto` | |
| Manual color | `color/ff0080` | Hex without `#`. Turns autopilot off. |
| Identify a fixture | `identify/Spot%201`, `identify/none` | Flashes it white. |
| Fog | `fog/on`, `fog/off`, `fog/burst/3`, `autofog/toggle`, `fogtimer/toggle`, `foglevel/70` | foglevel = blast thickness, 5 to 100. |
| Haze and fan | `haze/40`, `fan/60`, `fan/auto` | Auto fan follows the haze level. |
| Bubbles | `bubbles/on`, `bubbles/off`, `bubbles/toggle` | |
| CO2 | `co2/burst`, `co2/burst/1.5`, `co2/press` + `co2/release`, `co2/auto/toggle` | Held CO2 cuts out after 5 s. Blackout stops it. |
| Cold sparks | `sparks/arm`, `sparks/disarm`, `sparks/fire/3`, `sparks/hold/on`, `sparks/hold/off`, `sparks/height/80` | Must be armed first. Arming lasts 5 minutes. |
| Stop all effects | `stop` | Fog, bubbles, CO2 and sparks off, and sparks disarmed. |
| Input gain | `gain/1.5` | 0.1 to 4. |
| Status (JSON) | `status` | For feedback. |

Every command answers with JSON (`{"ok": true, …}`) or an error with HTTP status 400 and a message, for example when sparks aren't armed. With a PIN set, add `?pin=` or send the header `X-LightPilot-PIN`.
