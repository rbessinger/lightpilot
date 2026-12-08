# LightPilot full guide

Autonomous, music-driven DMX lighting. It listens to the music, finds the beat and the
song sections (silence, speech, groove, breakdown, build, drop) and runs your lights on
its own. Your phone is the remote: blinder, strobe, blackout, vibe, palette and effect.

Built for Ross Aaron Music gigs first. Runs on a Mac today; the same code is meant to run
on a small standalone Linux box later.

---

## Saturday checklist

### 1. Buy a USB DMX interface (the only thing you need)

LightPilot detects which kind you plug in, or runs in preview mode if none is plugged in.

| Option | Price | Notes |
| --- | --- | --- |
| ProX X-DMX2USB | about $27 at SoundPro | Cheapest. "Open DMX" type (FTDI chip): the Mac does the DMX timing. **3-pin** output, plugs straight into the Tetras. Ships in about 5 to 7 business days. |
| ENTTEC Open DMX USB | $67 at Sweetwater (open box about $57) | Same "Open DMX" type, sturdier. **5-pin** output: add a 5-pin female to 3-pin male adapter. |
| ENTTEC DMX USB Pro | about $162 new (open box about $138) | Has its own processor, so timing never depends on the laptop; electrically isolated. 5-pin, needs the adapter. |
| DMXking ultraDMX Micro | check stock | Same protocol as the ENTTEC Pro, 3-pin output. |

"Open DMX" types are fine for testing and small rigs. If you ever see flicker with one, the Pro type fixes it.
Avoid the SoundSwitch Micro and Chauvet Xpress interfaces: they only work with their own software.

### 2. Install

Already done on your Mac Mini: LightPilot lives in `/Users/rossbessinger/LightPilot` and **LightPilot** is in `/Users/rossbessinger/Applications`. It runs in the background (no Terminal window) and updates itself from the private GitHub repo each time you open it. For another Mac, see the README. The first time it listens, macOS asks to let **LightPilot** use the microphone: click Allow (Serato's virtual audio counts as a microphone too).

### 3. Set up the Tetra 12s

- Put every Tetra in **6-channel DMX mode** (menu shows `d` for address and a channel-mode setting).
- Addresses for four fixtures: **1, 7, 13, 19** (left to right).
- Daisy-chain DMX: interface, then Tetra 1 in, Tetra 1 out to Tetra 2 in, and so on. Put a DMX terminator in the last Tetra's output if you have one.
- Bringing a different number of Tetras? Edit your rig in Rig Studio (or `/Users/rossbessinger/LightPilot/shows/my_show.json`): one line per fixture, each address 6 higher than the last.

### 4. Getting the music into LightPilot

Best to worst:

1. **Serato's own virtual audio (no extra hardware).** In Serato: Setup, Audio, check **Make Audio Output Available to Other Applications** and install Serato Virtual Audio when prompted. LightPilot picks it up automatically and prints `Using Serato's audio`. This is the exact master mix, so beat tracking is at its best. Test at home first: some hardware-mixed controllers (for example the XDJ-RX3) cannot use this feature, and some users reported it stopped working after a Serato update.
2. **Booth or second output into a USB audio input.** Run the controller's Booth output into a cheap USB audio interface and start with `--input "USB Audio CODEC"` (`/Users/rossbessinger/LightPilot/.venv/bin/python -m lightpilot --list-inputs` shows names).
3. **Ableton Link from Serato** for exact tempo and beat phase, on top of the audio. In Serato turn on Link; LightPilot shows `BPM 124 L` when connected. *Untested in the build environment.*
4. **The Mac's built-in microphone** picking up the PA. Set **Input gain** low in the phone UI if it's loud.

CDJ gigs: run Deep Symmetry's free Beat Link Trigger on the Mac to bridge the CDJs to Ableton Link, plus audio from the mixer's Booth out.

### 5. At the gig

1. Power the Tetras, plug in the interface, connect DMX.
2. Open **LightPilot** from Launchpad. Scan the QR code on the start page with your phone.
3. Pick the vibe: **wedding** (one flash on drops, short strobe), **club** (2-beat strobe on drops), **rave** (more strobe), **chill** (no strobe).
4. Let it run. Hold **BLINDER** or **STROBE** for moments (or set them to Toggle or Bump under Button settings), **BLACKOUT** for speeches if you want it fully dark (it already dims itself for speech and silence).

**Backup plan:** if anything misbehaves, stop LightPilot (the **Stop LightPilot** button on the start page) and set the Tetras to their built-in sound-active mode from the fixture menu, or plug in your usual controller. Quitting LightPilot sends a blackout, so switch the fixtures first if you want light during the swap.

---

## Rig Studio (Pro preview): design, patch and program in 3D

Open `http://<your Mac's IP>:8080/rig` on a laptop or tablet (works on a phone too).

- **Rig:** every fixture in a 3D stage. Drag fixtures to move them; set height, tilt, direction and beam angle; press **ID** to flash one fixture in the room while you address it.
- **Fixture library:** about 200 real fixtures from American DJ, Chauvet DJ and Chauvet Professional, Martin, Elation, Blizzard, Clay Paky, ETC, Shehds, Venue, Robe, Ayrton, GLP, Eliminator, Betopper, U'King and Rockville (from the Open Fixture Library, MIT license). Filter by type (par, moving wash, moving spot, beam, bar, blinder, strobe, fog/FX) and brand, or search. Spots and washes that use a color wheel instead of RGB follow the palette by picking the closest wheel color. Movers use 16-bit pan/tilt where the fixture has it.
- **Previs knows the fixture type:** washes and pars draw a soft wide beam, spots a harder beam with a gobo pattern on the floor, beam fixtures a narrow bright shaft, LED bars one beam per pixel, blinders a warm glow. The beam angle slider only goes as wide or narrow as that fixture's zoom can.
- **Moving heads:** in the fixture editor, tick **Hung upside down** for truss-mounted movers (the previs flips it and moves it mirrored, like the real thing), and **Reverse pan** / **Reverse tilt** to mirror a pair. **Pan and tilt limits** keep beams out of eyes, off the ceiling and away from walls: autopilot moves inside them, and cues and positions can never go past them. **Show limits on the real light** walks the fixture to each corner so you can check them in the room.
- **Groups:** every fixture has a group (shown as a colored tag). Each group runs its own effect with its own colors, so the rig never does the same thing everywhere. **Auto-group** sorts them for you: moving heads, truss, floor uplights, effects machines, and a front line of 4 or more split into outer and inner pairs. To set your own, select several fixtures and type a group name (for example "left" and "right"). If you never set groups, a plain line of 4+ identical lights is split into outer and inner automatically.
- **Add:** pick a profile from the library (your `profiles` folder: GDTF Share files, Open Fixture Library, JSON), choose mode and quantity, and it auto-addresses into the next free channels. Placement presets: front line, back truss, floor uplights, side stands.
- **Patch:** a 512-channel map per universe with conflicts in red, plus an addressing sheet to set fixtures by.
- **Program:** select fixtures, set color, intensity and (for moving heads) pan and tilt; changes go live instantly. **Store cue** saves the look with a fade time and optional fog burst, haze level, bubbles and cold sparks. **Store position** saves pan/tilt presets for moving heads.
- **Undo / Redo** (top bar, or Cmd+Z and Shift+Cmd+Z) step back through layout and patch edits: moving, adding, duplicating, removing and re-addressing fixtures. A drag or slider move counts as one step. Undo works across saves (you'll see "Unsaved changes" again until you press Save & apply). Cues and positions save the moment you store them, so they aren't part of undo.
- **Save & apply** writes the show file and swaps the rig in live; the previous version is kept as `.bak`.

Cues are made for wedding moments: Grand entrance, First dance, Cake cutting, Open dance floor. They play on top of autopilot for the fixtures they include. GO runs them in order, BACK steps back, RELEASE fades back to autopilot. `shows/wedding_demo.json` is a full example with movers, fog, haze, bubbles and cold sparks.

## Effects machines and safety

Fog (hold or timed burst, optional auto fog on drops at most once a minute), haze (level), bubbles (on/off) and cold sparks.

**Cold sparks:** nothing fires unless the machine is **ARMED** (arming lasts 5 minutes, then disarms itself). FIRE is hold-to-fire or a timed burst of at most 5 seconds. Autopilot never fires sparks. A cue with sparks only fires them if armed at that moment (otherwise it warns). **BLACKOUT** and **STOP ALL EFFECTS** kill sparks immediately. Check your machine's manual: many cold spark units fire only inside a specific DMX range, so set the `on` value in its profile.

## Stream Deck / Bitfocus Companion

Every control is a simple URL (HTTP GET or POST) and an OSC address, so Companion can drive LightPilot with its Generic HTTP or Generic OSC module. A FOH engineer can run Companion on their own laptop (or a Stream Deck through Companion Satellite) on the same network as the LightPilot Mac.

HTTP base: `http://<LightPilot Mac IP>:8080/api/` · OSC: UDP port `9000`, address `/lightpilot/<same path>` with an optional value argument.

| Button | HTTP GET path | OSC |
| --- | --- | --- |
| GO / BACK / RELEASE | `go`, `back`, `release` | `/lightpilot/go` ... |
| Fire a cue by name | `cue/Grand%20entrance` | `/lightpilot/cue "Grand entrance"` |
| Position | `position/Couple%20center`, `position/release` | `/lightpilot/position "Couple center"` |
| Fog | `fog/on`, `fog/off`, `fog/burst/3` | `/lightpilot/fog/burst 3` |
| Haze level | `haze/40` | `/lightpilot/haze 40` |
| Bubbles | `bubbles/toggle` (or `on` / `off`) | `/lightpilot/bubbles/toggle` |
| Cold sparks | `sparks/arm`, `sparks/disarm`, `sparks/fire/3`, `sparks/hold/on` + `sparks/hold/off`, `sparks/height/80` | `/lightpilot/sparks/arm` ... |
| Stop all effects | `stop` | `/lightpilot/stop` |
| Blackout / blinder / strobe, using the button's Flash/Toggle/Bump setting | `blinder/press` on press + `blinder/release` on release (same for `strobe`, `blackout`) | `/lightpilot/blinder/press` |
| Blackout / blinder / strobe, forced | `blackout/toggle`, `blinder/on`, `blinder/off`, `strobe/on`, `strobe/off` | `/lightpilot/blackout/toggle` |
| Vibe | `style/opener` (intro, opener, club, rave, sicko, or auto) | `/lightpilot/style opener` |
| Autopilot | `autopilot/toggle` | `/lightpilot/autopilot/toggle` |
| Master | `master/80` | `/lightpilot/master 80` |
| Status for feedback | `status` (JSON: cue, next_cue, section, bpm, sparks_armed, fog, haze, bubbles...) | |

Tip: in Companion, put `blinder/press` on the button's press action and `blinder/release` on its release action. Then the Stream Deck button behaves exactly like the phone button (hold, toggle or bump, whatever you set in Button settings), and you can change the behavior later without touching Companion. Keep sparks ARM and FIRE on separate buttons, and only give the FOH engineer FIRE if you want them to have it.

## Load-in check (Rig Studio, Patch tab)

- **Patch test:** press **Start patch test**, then **Next** (or **Auto**, 2 s each). The light being checked goes full white and the rest dim right down; the panel shows its name, address and where it should be. If the wrong light comes on, its address is set wrong on the fixture.
- **Channel tester:** pick a fixture to get a slider for every one of its channels, sent straight to DMX, to see what each does. **Release all** (or leaving the page) hands the lights back.

## Serato: knowing the song

LightPilot reads Serato's history log on the same Mac (nothing to set up in Serato). The controller shows the track on air. Each track's BPM keeps the beat lock right (no half-time or double-time mistakes), and with **auto** vibe (by song) on, ballads go calmer and dance tracks go bigger, staying around your starting vibe: a wedding never turns into a rave. Tapping a vibe by hand switches auto off; **auto** turns it back on. Both options are on the Settings page.

## Run of show (weddings)

Every cue can have a **note** (what's happening, who to wait for) and an optional **song**: type a title or artist and that cue fires by itself when Serato plays it (once per play), for example "Perfect" for the first dance. Set them in Rig Studio under each cue. Open **Run of show** (`/show`, also on the start page) on a phone for you or the MC: what's on now, what's next with its note, one big **GO**, **Back**, and **Back to party**.

## Moving heads: zoom, gobos, prism

Movers that have zoom, gobo or prism channels now use them with the music: wide and open in calm parts, gobos in the groove, tightening through a build, tight beams (and sometimes the prism) on drops. Wedding and chill vibes never go fully tight or use the prism. Turn it off per fixture with **Music drives zoom, gobos and prism** in the fixture editor.

## Settings page

Open **Settings** from the controller's top bar (or `http://<your Mac's IP>:8080/settings`). It applies to every show and is saved in `/Users/rossbessinger/LightPilot/settings.json`:

- **Audio:** pick the input (Automatic = Serato's virtual audio when shared, else the Mac's default input; pick your interface for CDJs or a mixer), a live level meter, input gain, and **Room noise** (raise it when a microphone in a loud room keeps the lights from settling during speeches).
- **Strobe:** Full, Gentle (slower, no automatic drop strobes) or Off (no strobing or flashing anywhere, for venues that ban it or guests sensitive to flashing light).
- **Brightness ceiling**, **moving-head movement size** and **starting vibe**.
- **Reconnect DMX** if a cable gets bumped, plus the phone and Stream Deck addresses, auto-update on/off, and the recent song sections.

## Your own fixtures (fixture builder)

Light not in the library? In Rig Studio, **Add** tab, open **Build a fixture**. Type or paste the channel list from the manual, one per line ("CH1 Pan", "CH4 Color wheel", "CH6 Strobe 0-7 open"), then **Read channels**. LightPilot guesses each channel's job and the fixture type; fix any row it got wrong, then **Save**. It goes into the library (saved in `/Users/rossbessinger/LightPilot/profiles/custom/`, which updates never touch) and is selected so you can add it straight away.

## MIDI pads and faders

Plug in any USB MIDI controller (Akai APC/MPD, Novation Launchpad/Launch Control, a DDJ in MIDI mode). On the Settings page, **MIDI controller**: pick the device, then press **Learn** next to an action (blinder, strobe, blackout, fog, next cue, vibes, master fader, and more) and hit the pad or move the fader. Pads follow the same hold/toggle/bump setting as the phone buttons. **Clear** removes a mapping.

## More universes (Art-Net and sACN)

One USB interface drives universe 1. For bigger rigs, Settings, **DMX output**: **Add universe**, choose Art-Net or sACN, and enter the node's IP (leave sACN blank to use multicast). Each universe can go to a different node, and fixtures patched on universe 2 or 3 in Rig Studio go there automatically.

## Venues

Settings, **Show and venue**: load any saved show, or **Save as new** to keep a copy per venue (for example "Ravenswood"). Each show remembers the venue name and notes (shown on the controller), which effects machines are allowed (fog off for smoke detectors, no sparks, and so on), a venue strobe rule and a brightness cap. The stricter of the venue rule and your global setting always wins. The last show you used opens at startup.

## SFX (controller)

- **Fog:** hold, 3-second burst, **Auto fog** on drops, **Fog output** (how hard it pumps), and a **Fog timer** (a burst every 1 to 15 minutes, for 2 to 10 seconds) for a steady light fog all night.
- **Haze** level and **Fan** speed (AUTO runs the hazer's fan with the haze level).
- **Machine settings** (gear): auto fog burst length and the minimum gap between auto bursts.
- Bubbles and cold sparks as before. **STOP ALL EFFECTS** stops everything.
- Stream Deck / Companion: `fan/<0-100>` or `fan/auto`, `foglevel/<0-100>`, `fogtimer/on|off|toggle`.

## Phone controls

| Control | What it does |
| --- | --- |
| BLINDER / STROBE / BLACKOUT | Behave like console flash buttons; the small line under each shows its current mode |
| Button settings (gear) | Per button: **Flash** (on while held), **Toggle** (tap on, tap off), **Bump** (on for 1, 2, 4, 8 or 16 beats, then off by itself) and **Guard** (hold half a second to fire, so a stray tap can't black out a toast). Plus blinder level, strobe rate (free speed, or locked to the beat at 1/4, 1/8, 1/16, 1/32), strobe color (white, current look, manual color) and blackout fade time. Saved in the show file. |
| AUTO | Autopilot on/off (off = manual color) |
| NEXT LOOK | New palette, effects and movement now |
| ALL AUTO | Lets go of every held palette, effect, movement and color category; it lights up when autopilot is fully in charge |
| Vibe | chill, wedding, club, rave: strobe budget, speed, brightness |
| Look library: Colors | 274 palettes in categories (Festival, Neon, Wedding, Warm, Cool, Pastel, Club, Retro, Seasonal, Sports and more) with search. Tapping a category keeps autopilot to those colors; tapping a palette holds it; tap again to release |
| Look library: Effects | 161 chases, waves, sparkles, color rolls and builds, each in several speeds and directions. Tap to hold one on every group |
| Look library: Movement | 133 moving-head movements (circle, figure 8, fan, ballyhoo, crossfire, crowd sweep, sky beams...) in together, rolling and mirrored versions. Only shows when the rig has movers |
| Now playing card | Current palette, what each group is doing, and the mover movement |
| Master | Overall brightness |
| Manual color | Static color, turns autopilot off |
| Input gain | Turn down if the meter is pinned, up if the lamps barely react |

---

## Fixture library: GDTF Share (the format grandMA3 uses)

LightPilot reads three profile formats:

- **GDTF** (`.gdtf`): the open, manufacturer-maintained format grandMA3 reads natively. Get files from GDTF Share with the built-in tool:
  ```
  /Users/rossbessinger/LightPilot/.venv/bin/python -m lightpilot.gdtf_share login       # free account at gdtf-share.com
  /Users/rossbessinger/LightPilot/.venv/bin/python -m lightpilot.gdtf_share update      # downloads the full, current fixture index
  /Users/rossbessinger/LightPilot/.venv/bin/python -m lightpilot.gdtf_share search chauvet intimidator
  /Users/rossbessinger/LightPilot/.venv/bin/python -m lightpilot.gdtf_share get <rid>   # saves to profiles/gdtf and lists its modes
  ```
  Then reference it in a show file: `{"name": "Spot L", "profile": "../profiles/gdtf/<file>.gdtf", "mode": "Standard", "address": 25}`.
  You can also export any fixture from the free grandMA3 onPC software as GDTF and load it the same way (for your own use).
- **Open Fixture Library** JSON (open-fixture-library.org), for generic fixtures.
- **Simple native JSON** (see `profiles/venue_tetra12_6ch.json`) for anything not in a library: list the channels in order with a role: red, green, blue, amber, white, uv, dimmer, strobe, dimmer_strobe, pan, tilt, other.

Multi-cell GDTF fixtures (bars, multi-zone pars) are split into separately controlled cells automatically.

---

## Outputs

`--output usb` (detects ENTTEC Pro type or Open DMX type), `--output enttec` (ENTTEC DMX USB Pro / DMXking), `--output opendmx` (ENTTEC Open DMX, ProX and other FTDI cables),
`--output artnet --artnet-target <node IP>` (any Art-Net node, multiple universes), `--output sim` (no hardware).

## If something goes wrong at the gig

- **Phone shows "DMX disconnected" in red:** the USB interface was unplugged or bumped. Plug it back in; LightPilot reconnects on its own within a second or two.
- **Yellow "No audio detected" banner:** check the audio input and level. On a Mac, LightPilot needs microphone permission (System Settings, Privacy & Security, Microphone). The lights keep running a dim warm look meanwhile.
- **Anything else:** press **Stop LightPilot** on the start page (lights go dark) and use the Tetras' sound-active mode. If an update misbehaves, **Undo last update** on the start page puts the previous version back. The log is at `/Users/rossbessinger/LightPilot/logs/lightpilot.log`.

## Tests

`python3 -m pytest tests` runs about 320 automated checks (fixtures, DMX output, beat tracking, autopilot, cues, effects safety, web and Companion controls, unplug/replug). See TEST_REPORT.md.

## Known limits in 0.2

- Moving heads: autopilot does a gentle beat-locked sweep; positions and cues recall exact pan/tilt. Gobos, prisms and zoom are parked (not driven yet). The Rig Studio previs shows pan/tilt approximately.
- Drop detection is strongest on dance music with a clear kick; very soft sets mostly stay in ambient/groove looks.
- Ableton Link and the GDTF Share download could not be tested from the build environment.
- One USB DMX universe; use Art-Net for more.
- Rig Studio, cues and Companion control are a "Pro preview": all unlocked in this prototype; licensing comes later.

## How it works

- `audio.py`: FFT analysis at about 86 frames per second: auto-gain, kick detection (sub-heavy onsets), tempo by autocorrelation, beat phase locked to kicks (or Ableton Link).
- `engine.py`: section state machine, fixture groups and looks; vibe sets the strobe budget; overrides always win.
- `library.py`: the look library (palettes, effects, movements) and how autopilot picks from it per vibe and song section.
- `fixtures.py`: GDTF / OFL / JSON profiles to channel roles; patch validation.
- `output.py`: RGB to RGBA/RGBW conversion, DMX frames, ENTTEC and Art-Net senders.
- `tests/`: synthetic test track and an offline runner that prints the section timeline.
