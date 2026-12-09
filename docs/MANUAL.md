# LightPilot user manual

This covers every page and button. For installing, see the [README](../README.md). For MIDI, Stream Deck and OSC, see [Controllers](CONTROLLERS.md). For DMX interfaces and audio, see [Hardware](HARDWARE.md).

**Contents**

1. [How LightPilot thinks](#1-how-lightpilot-thinks)
2. [Starting, stopping and updating](#2-starting-stopping-and-updating)
3. [Views, themes and multiple devices](#3-views-themes-and-multiple-devices)
4. [The controller](#4-the-controller)
5. [Rig Studio](#5-rig-studio)
6. [Moving heads](#6-moving-heads)
7. [Effects machines and safety](#7-effects-machines-and-safety)
8. [Cues, positions and the run of show](#8-cues-positions-and-the-run-of-show)
9. [Shows and venues](#9-shows-and-venues)
10. [Settings](#10-settings)
11. [Music in: audio, Serato and auto vibe](#11-music-in-audio-serato-and-auto-vibe)
12. [Remote access](#12-remote-access)
13. [Files and folders](#13-files-and-folders)
14. [Troubleshooting](#14-troubleshooting)
15. [Known limits in the beta](#15-known-limits-in-the-beta)

---

## 1. How LightPilot thinks

LightPilot listens to the music about 86 times a second. It tracks the **kick drum** to lock to the beat, and it watches loudness, bass and brightness to decide which **section** the song is in:

| Section | What it sounds like | What the lights do |
| --- | --- | --- |
| Silence / speech | No music, or someone talking | A dim, warm, still look |
| Ambient / intro | Music with no kick | Slow, soft colors, wide beams |
| Groove | A steady kick | The main show: effects per group, movement on the beat |
| Breakdown | The kick drops out | Calmer, softer, focus pulled soft |
| Build | Energy rising toward a drop | Chases speed up, accent lights brighten, beams tighten |
| Drop | The big hit | An accent hit or strobe, then hard, saturated looks |

**Autopilot** picks a palette, effects and a movement to suit the section and the **vibe**, and paces the changes the way a lighting designer busks a show:

- **Intensity moves with the beat; the look doesn't.** Pulses, chases and flashes follow the kick, but the colors, pattern and positions hold for a whole musical phrase.
- **One thing at a time.** After a look has held (32 beats for Intro and Opener, 16 for Club and Rave, 8 for Sicko, twice as long in quiet parts), autopilot changes one layer on the next phrase line: the pattern, the movement or the beam, and less often the colors.
- **Big changes are earned.** Everything changes at once only on a drop or a new song. A breakdown keeps the colors and calms the pattern. Coming out of a drop keeps the drop's colors with a calmer pattern, a breather before the next peak.
- **Save the tricks.** Prisms and gobo shake are kept for drops, and the prism only joins from the second drop in a set, so the night builds instead of showing everything in the first ten minutes.

You can set how long looks hold in Settings, **Lighting and safety** (by vibe, or 8, 16, 32 or 64 beats).

**Groups** keep the rig from doing the same thing everywhere. Each group of fixtures runs its own effect, with colors that go together (opposites, neighbors, a triad). Only one **accent** group, or every other light in a single line, goes white on hits and builds. The whole rig is never plain white unless you ask for it.

**Your controls always win.** The order, from strongest down:

1. Blackout.
2. The blinder and strobe buttons.
3. Cues and the programmer.
4. Autopilot.

Venue rules and the global safety limits sit on top of everything.

---

## 2. Starting, stopping and updating

- **Mac:** open LightPilot from Applications (or Spotlight, Launchpad or the Dock), like any app. While it runs it's in the Dock: click the icon for the start page, and Cmd+Q or Quit from the Dock stops it (the lights black out first).
- **Windows:** use the Start menu or the desktop shortcut. While it runs, its icon is in the notification area by the clock: click it for the start page, right-click and choose Stop LightPilot to quit.
- **Linux:** open LightPilot from your app menu (added by `extras/install-linux.sh`), or run `.venv/bin/python -m lightpilot --open`.

Either way, the **start page** opens with a QR code. Scan it on a phone or tablet on the same Wi-Fi. Opening LightPilot again while it's running just brings the start page back.

The start page also has:

- buttons for every view;
- how many other devices are connected;
- **Updates**: your version, what's new when an update is waiting, **Update now**, **Check for updates**, and **Undo last update** (puts the previous version back);
- **Stop LightPilot**: blacks the lights out and quits.

**Automatic updates** install when LightPilot opens, if there's internet. They never install in the middle of a show. If a new version fails its self-check, LightPilot rolls itself back. You can turn automatic updates off in Settings. Your shows, settings and custom fixtures are never touched by an update.

---

## 3. Views, themes and multiple devices

The **view menu** at the top right of every page switches between:

| View | For |
| --- | --- |
| Rig + Controller | A laptop or large tablet: the controller and Rig Studio side by side |
| Rig Studio | Building and patching the rig, programming cues |
| Controller | Running the show (phone, tablet or laptop) |
| Previs only | The 3D stage full screen, for a second screen or a client |
| Run of show (MC) | A simple GO / Back page for an MC or planner |
| Plot and patch (PDF) | Printable light plot, patch list, DIP switches, address maps and channel charts |
| MIDI and Stream Deck | Map a MIDI controller, lay out a Stream Deck, and download the Companion module ([Controllers](CONTROLLERS.md)) |
| Settings | Global settings |
| Start page | QR code, updates, stop |

The button next to the menu switches **Dark / Light / Auto** (Auto follows the device's setting). Dark is the default because it's kinder in a dark room. Each device remembers its own choice.

**Any number of devices** can be connected at once: phones, iPads, Android tablets and laptops. They all stay in sync, so a press on one shows on the others within a fraction of a second. The controller lays itself out in one column on a phone, two on a tablet in portrait, and three on a laptop or a tablet in landscape.

**PIN lock** (Settings, Phones and tablets):

- **Control PIN:** every other device must enter it once before it can open the controller, Rig Studio or Settings. Use it on venue Wi-Fi. The computer running LightPilot never asks.
- **MC PIN:** opens only the run-of-show page. Give it to an MC or planner.
- Settings lists the **connected devices** (type, address, and the page they're on).

---

## 4. The controller

From top to bottom on a phone:

**Panels fold.** Tap any panel's heading to fold it away or open it again. Each device remembers its own layout, so the iPad at the booth and the laptop can be set up differently. **Fold panels** in the top bar folds everything except the live view, performance buttons and cues in one tap (and **Open panels** brings them back). The Look library and Manual color start folded. In **Rig + Controller**, the top bar can hide the controller or the rig, or make the controller wider.

**Top bar.** The view menu, theme, settings, and the **output** pill: the DMX interface name, `simulator` (no interface, preview mode), or red `DMX disconnected`.

**Stage strip.** One dot per light, in its live color. Below it:

- the **section**;
- the **BPM**, with a green dot when it's locked to the kick and amber while it's finding the beat;
- the current **effect** and the **beat** count;
- the input level meter.

**Performance.** **BLINDER**, **STROBE** and **BLACKOUT** work like console flash buttons. The small line under each shows its mode. Under **Button settings** you can set, per button:

- **Flash** (on while held), **Toggle** (tap on, tap off) or **Bump** (on for 1, 2, 4, 8 or 16 beats, then off by itself);
- **Guard:** hold half a second to fire, so a stray tap can't black out a toast;
- **Blinder:** level and color (white, warm, the current look, the manual color, or any color);
- **Strobe:** pattern, rate (free speed, or locked to the beat at 1/4 to 1/32) and color. The patterns, also on the chips right under the buttons so you can switch mid-song:
  - **All:** every light together, the classic strobe;
  - **Chase:** one light at a time, sweeping left to right across the rig (by stage position);
  - **Alternate:** the left half, then the right half;
  - **Random:** about a third of the lights at a time, scattered.

  Patterns step on the beat at the chosen rate (Free steps in 1/16s). Each light's strobe rule and each group's setting still apply. Stream Deck, MIDI and Companion also get a hold button for each pattern;
- **Blackout:** fade time;
- **What each group does** while blinder or strobe is on: **Blind/Strobe** (joins in), **Dark** (goes out) or **Keep** (keeps its current look). For example, strobe the truss while the floor goes dark, or blind the audience with the front wash while the movers keep moving.

**Cues.** **GO**, **BACK**, **RELEASE** (back to autopilot), plus a button per cue showing which one is next. **Run of show** opens the MC page.

**Positions.** Saved moving-head positions (for example "Couple center"). Tap one to send the movers there, and tap again to release.

**SFX.** Only the machines in your rig appear, and only the ones the venue allows:

- **Fog:** **FOG (hold)**, **FOG 3s**, **AUTO FOG** (a burst on drops), **Fog blast thickness** (how hard the machine pumps), and the **Fog timer** (a burst every 1 to 15 minutes, for 2 to 10 seconds, all night). **Machine settings** sets the auto burst length and the minimum gap between bursts.
- **Haze thickness** and **Fan speed** are separate sliders. Fan **AUTO** runs the hazer's fan with the haze level.
- **BUBBLES** on/off.
- **CO2:** **CO2 (hold)** cuts out after 5 seconds, **CO2 BLAST** fires the blast length, and **AUTO CO2** blasts on drops, at most every 45 seconds. Set the **Blast length** from 0.2 to 3 seconds.
- **Cold sparks:** **ARM SPARKS** (lasts 5 minutes), then **FIRE (hold)** or **FIRE 3s**, plus **Height**.
- **STOP ALL EFFECTS** stops everything and disarms the sparks.

**Autopilot.** **AUTO** turns autopilot on or off (off = manual color). **NEXT LOOK** picks a new palette, effects and movement now. **ALL AUTO** lets go of everything you're holding (palette, effect, movement, color category, harmony). It lights up when autopilot is fully in charge.

**Vibe.** **auto** (by music) follows the music's energy. The vibes set the strobe budget, speed and brightness:

| Vibe | Character |
| --- | --- |
| Intro | Doors open, dinner, cocktail hour. Slow and soft, never strobes. |
| Opener | Warm-up sets and weddings. One flash on a drop, a short strobe at most, no prism, never fully tight beams. |
| Club | The main room. Two beats of strobe on drops, strobe in builds. |
| Rave | Faster, more strobe, more movement. |
| Sicko Mode | Everything up: fastest effects, longest drop strobes, gobo shake. It also strobes on its own: a quick strobe fill on the last beat of every 4-bar line and the last two beats of every 8-bar line, cycling through Random, Chase, Alternate and All, and each drop's strobe uses a different pattern. The strobe limit in Settings still applies (Gentle slows the fills, Off removes them). |

Tapping a vibe turns auto off. Tap **auto** to hand it back.

**Look library.** The card at the top shows the current palette, what each group is doing, and the mover movement.

- **Colors:** 274 palettes in categories (Festival, Neon, Wedding, Warm, Cool, Pastel, Club, Retro, Seasonal, Sports and more), with search. Tap a category to keep autopilot to those colors. Tap a palette to hold it, and tap again to release. **How groups' colors relate:** Auto, Same, Neighbors, Opposites, Split or Triad.
- **Effects:** 161 chases, waves, sparkles, color rolls and builds. Tap one to hold it on every group.
- **Movement:** 133 moving-head movements (circle, figure 8, fan, ballyhoo, crossfire, crowd sweep, sky beams…) in together, rolling and mirrored versions. Only shown when the rig has movers.

**Master.** Overall brightness, under the brightness ceiling.

**Manual color.** Pick **Whole rig** or a single group, then tap a color, drag along the **rainbow bar** for any hue, or use **Pick** for an exact color. Manual color turns autopilot off. **Back to autopilot** turns it on again.

---

## 5. Rig Studio

Rig Studio is where you build the rig, address it, and program cues and positions. It works on a laptop or tablet, and on a phone in a pinch. Changes stay local to your screen until you press **Save & apply**, which writes the show file (keeping a `.bak` of the previous one) and swaps the new rig in live. **Undo** and **Redo** (Cmd/Ctrl+Z, Shift+Cmd/Ctrl+Z) step through layout and patch edits, even across saves.

### The 3D view

- **Orbit:** drag. **Zoom:** scroll or pinch. **Front / Top / 3D** jump to a camera angle.
- **Select:** tap a fixture. Tap more to add them, Cmd/Ctrl+A selects everything, and tapping empty space clears the selection.
- **Move:** drag a fixture across the floor. With several selected, they move together. Hold **Shift** while dragging to raise or lower them, and **Alt** for fine steps. A readout shows X, Z and height while you drag, and selected fixtures get a dashed line down to a marker on the floor, so you can see exactly where they stand.
- **Snap** (top right): 0.5 m, 0.25 m or off.
- **Arrow keys** nudge the selection (left/right, back/front), **Shift+↑/↓** or Page Up/Down change height, and **Alt** gives 10 cm steps.
- **Floor / Stand / High stand / Truss** buttons in the editor set height in one tap (truss-height movers are hung automatically).
- **Top** view is the easiest way to lay out a rig.
- The previs shows each fixture by type:
  - pars and washes: soft wide beams;
  - spots: a hard beam with a gobo on the floor (rotating or shaking when the music does it; blurred when the focus is soft);
  - beams: narrow shafts;
  - prisms: split beams;
  - LED bars: one beam per pixel;
  - blinders: a warm glow;
  - strobes: real-rate flashes.
- **Atmosphere:** fog rolls out of the fog machine and thicker blasts make more of it. Haze fills the room and makes the beams show up more, and fog lingers as haze. CO2 jets fire white columns, bubbles drift, and cold sparks fountain at their set height.

### Rig tab

The fixture list shows each fixture's live color, its **group** tag, its profile and its address. **ID** flashes that fixture white in the room. **Auto-group** sorts fixtures into groups: moving heads, truss, floor uplights, effects machines, and a front line of 4 or more split into outer and inner.

**Edit one fixture:** name, group, universe, address, position (X left/right, height, Z front/back), tilt, direction and beam angle (limited to what that fixture's zoom can do). Moving heads have extra settings ([section 6](#6-moving-heads)). You can also **Duplicate** or **Remove** it.

**When the buttons fire:** each fixture can override what its group does.

- **Blinder:** blinds (default), ignores it, goes dark, or strobes instead.
- **Strobe:** strobes (default), ignores it, goes dark, or stays full on.
- **Blackout:** goes dark (default), or stays on. Use this for a house light, aisle light or emergency-path light that must never go out. Blackout still stops cold sparks and CO2.

The same three settings are in the bulk editor.

**Edit many fixtures at once** (select two or more):

- **Select all / Same group / Same type / Clear.**
- **Set group** for all of them. **Rename 1, 2, 3…** renames left to right, for example "Spot 1, Spot 2…".
- **Position:**
  - type an X, Height or Z to set it on all of them (empty boxes are left alone);
  - **Nudge** them in 10 cm steps;
  - **Align:** left, center, right, same height, front line or back line;
  - **Arrange:** across the stage, an even gap (you set the meters), an arc, a circle, front to back, or mirror left/right.
- **Aim:** tilt, direction and beam angle for all of them, plus **Point at center**, **Fan out** and **Straight ahead**.
- **Patch:** a universe plus **Address in order** gives them consecutive addresses, left to right, from the address you type, with no gaps or overlaps.
- **Moving heads:** hung, reverse pan, reverse tilt and music-driven beam for all of them. **Mirror pairs** reverses pan on the right side. **Copy limits from first.**
- **Duplicate all** and **Remove.**

### Add tab

- **Library:** about 200 real fixtures. Filter by type (par, moving wash, moving spot, beam, bar, blinder, strobe, fog/FX) and brand, or search. Pick a **mode** and a **quantity**, plus a placement (front line, back truss, floor uplights, side stands, or **Tap the stage to place each one**), and **Add**. They're addressed into the next free channels. With tap to place, the view switches to Top, and each tap on the stage drops the next new fixture there, at the height you pick in the bar (floor, stand, high stand, truss).
- **Build a fixture:** for anything not in the library.
  1. Paste the channel list from its manual, one channel per line (`CH1 Pan`, `CH4 Color wheel`, `CH6 Strobe 0-7 open`).
  2. Press **Read channels**. LightPilot guesses each channel's job (color, dimmer, strobe, pan/tilt with fine, zoom, focus, gobo, gobo rotation, prism, prism rotation, fog, haze, fan, bubbles, sparks, CO2) and the fixture type.
  3. Fix any row it got wrong.
  4. Press **Save**.

  The fixture goes into your library (`profiles/custom/`, never touched by updates).

### Patch tab

- A 512-channel map per universe. Conflicts show in red. There's also an **addressing sheet** to set the fixtures by.
- **Load-in check:**
  - **Patch test** lights one fixture at a time, full white, with its name, address and where it should be. Step with **Next**, or let **Auto** step every 2 seconds. If the wrong light comes on, its address is wrong on the fixture.
  - **Channel tester:** pick a fixture to get a slider for every channel, sent straight to DMX. **Release all** (or leaving the page) hands the lights back.

### Plot and patch (print or PDF)

**Plot and patch** prints the paperwork for load-in and for addressing the fixtures in the room. Open it from the Patch tab, or from **Plot and patch (PDF)** in the view menu. It includes:

- **Light plot:** a top view of the stage, with every fixture drawn by type (par, moving head, bar, effects machine) in its group color. Each fixture is labeled with its name, start address and height, plus an arrow for which way it faces and **H** for hung. The audience side, center line and a 1 m scale are marked.
- **Patch list:** universe, start and end address, optional **DIP switch** pattern (switches 1 to 9, for fixtures set by DIP switches), fixture, make and model, mode, channel count, group, position (X, Z, height), mounting (hung, reverse pan or tilt) and the setup note from the fixture profile. You can sort it by address, name, group, or front to back and left to right.
- **DMX address maps:** each universe's 512 channels, colored by fixture, with any overlaps in red.
- **Channel charts:** one per fixture model and mode, listing what every channel does, for checking fixtures or programming them by hand.
- **Cues and positions:** each cue's fade, effects and MC notes.

Tick the sections you want and pick Letter or A4 (landscape or portrait). Then press **Save as PDF / Print**, and choose **Save as PDF** in the print dialog (on a Mac it's the PDF button at the bottom left). It also works from an iPad.

### Program tab

- Select fixtures, then set color, intensity and (for movers) pan and tilt. It goes live instantly.
- **Store cue:** saves the look with a fade time and optional effects: a fog burst, haze level, bubbles, cold sparks (only if armed) and a CO2 blast. Each cue can have a **note** and a **song** ([section 8](#8-cues-positions-and-the-run-of-show)).
- **Store position:** saves pan/tilt for the selected movers.

---

## 6. Moving heads

- **Hung upside down:** for truss-mounted movers. The previs flips them and they move mirrored, like the real thing.
- **Reverse pan / Reverse tilt:** to mirror a pair, or to fix a fixture mounted backwards.
- **Pan and tilt limits:** keep beams out of eyes, off the ceiling and away from walls. Autopilot moves inside the limits, and cues and positions can never go past them. **Show limits on the real light** walks the fixture to each corner so you can check them in the room. **Full range** resets them.
- **Music drives zoom, focus, gobos and prism** (on by default):
  - calm parts: wide, open, soft focus;
  - groove: gobos, which change every 16 beats, rotate, and sometimes shake; beam size breathes in and out over 8 beats, neighboring movers out of step; focus sharp or slowly breathing;
  - builds: beams tighten;
  - drops: tight beams, spinning gobos, and sometimes the prism (spinning).

  Intro and Opener never go fully tight, never shake and never use the prism. Turn this off per fixture to keep a fixed beam.
- **Movement size** (Settings) scales how far autopilot moves them.

---

## 7. Effects machines and safety

| Machine | Controls | Safety |
| --- | --- | --- |
| Fog | Hold, 3 s burst, auto on drops (at most once per gap you set), timer, blast thickness | Auto fog never runs unless you turn it on |
| Haze | Thickness, separate fan speed or auto | |
| Bubbles | On/off | |
| CO2 jet | Hold, blast (0.2 to 3 s), auto on drops | Held CO2 cuts out after 5 s; auto at most every 45 s; blackout and STOP stop it |
| Cold sparks | ARM, then fire (hold or up to 5 s), height | Never fires unless armed; arming lasts 5 minutes; autopilot never fires sparks; a cue with sparks only fires them if armed (otherwise it warns); blackout and STOP kill them |

Add the machine in Rig Studio like any fixture (library type **Fog / FX**, the generic profiles, or the builder). Check your machine's manual: many cold spark and CO2 units only fire inside a specific DMX range. Set the `on` value in the profile if needed.

**Global safety** (Settings, Lighting and safety):

- **Strobe:** Full, Gentle (slower, no automatic drop strobes) or Off (no strobing or flashing anywhere).
- **Brightness ceiling.**

**Venue rules** ([section 9](#9-shows-and-venues)) can block any machine and tighten these further. The stricter rule always wins.

---

## 8. Cues, positions and the run of show

Cues are moments: Grand entrance, First dance, Cake cutting, Open dance floor, a band's walk-on. A cue plays on top of autopilot for the fixtures it includes, with its own fade time and effects.

- **GO** runs the cues in order, **BACK** steps back, and **RELEASE** fades back to autopilot.
- **Edit** (on the Cues and Positions headers) lets you rename, recolor the button, set the fade time, move up or down, copy or delete each one, right from the controller. **Change** loads a cue or position into Rig Studio's programmer: adjust it there and record it again under the same name.
- With no cues or positions yet, those panels fold away with a short how-to.
- **Note:** what's happening and who to wait for. It's shown on the run-of-show page.

The **Run of show** page (`/show`) is made for an MC or planner on a phone. It shows what's on now, what's next with its note, one big **GO**, **Back**, and **Back to party**. With an MC PIN set, that's all they can reach.

---

## 9. Shows and venues

A **show** is one file: the rig, the patch, cues, positions, button settings, effects-machine settings and the venue. Settings, **Show and venue**:

- **Load** any saved show. **+ New show** starts one from an empty stage, a copy of this show, or a copy of any other show. **+ New venue** keeps your rig, cues and button settings and starts fresh venue info under the new name. **Save as new** keeps a copy under another name. The last show used opens at startup.
- **Delete** removes a show and the venue saved in it (never the open one: load another first). Your own shows go to `shows/.trash` and can be brought back under **Deleted shows**. The two example shows that come with LightPilot are hidden instead, and can be restored the same way.
- **Venue name and notes** (load-in door, power, house lights, contact, curfew) appear on the controller.
- **Allowed machines:** untick fog, haze, cold sparks, bubbles or CO2 for venues that don't allow them, for example because of smoke detectors. Blocked machines never get a signal, and their controls are hidden with a note.
- **Venue strobe rule** and **brightness cap:** the stricter of these and the global settings wins.

---

## 10. Settings

Settings apply to every show and are saved on the computer running LightPilot.

- **Show and venue:** see [section 9](#9-shows-and-venues).
- **Audio:**
  - input (Automatic, or pick a device) and a live meter;
  - the auto-gain, kick lock and energy readout;
  - **Auto-gain:** brings quiet inputs up and never boosts silence;
  - **Input gain**;
  - **Room noise:** sound below this counts as silence; raise it with a mic in a loud room.
- **Auto vibe:** let the music's energy move the vibe.
- **Lighting and safety:** strobe limit, brightness ceiling, moving-head movement size, starting vibe.
- **MIDI controller:** device and MIDI learn ([Controllers](CONTROLLERS.md)).
- **DMX output:**
  - the interface in use and **Reconnect DMX**;
  - **USB interface type:** Automatic / Pro / Open / uDMX, with what's plugged in now;
  - per-universe routes (USB, Art-Net or sACN), see [Hardware](HARDWARE.md).
- **Phones, tablets and other people:** the address to open, connected devices, the control PIN and MC PIN, and the Companion/OSC addresses. For a Stream Deck, the easiest route is the **Companion module** (see the [README](../README.md#stream-deck-in-two-minutes-companion-module) or [Controllers](CONTROLLERS.md)).
- **Software:** your version, and automatic updates on/off.
- **Recent sections:** the last song sections detected, useful for checking it hears your music right.

---

## 11. Music in: audio, Serato and auto vibe

See [Hardware](HARDWARE.md#getting-the-music-in) for audio sources. A few things to know:

- **Auto-gain** is on by default. With a mic across the room or a low line level, it raises the level (up to about +24 dB) so the kick is found the same way everywhere. It only adjusts while music is playing.
- **Kick lock:** the green dot next to BPM means the beat grid is locked to the kick drum. Music without a steady kick (ballads, live jazz) runs on softer, slower looks, and that's expected.
- **Serato:** share its audio (Setup, Audio, "Make Audio Output Available to Other Applications") and pick Automatic or Serato as the input. Reading Serato's song history is switched off in this beta: it was too heavy on some DJ laptops during a set.
- **Predict drops (beta, off by default):** dance music is built in 4, 8 and 16-bar phrases, and drops land on the first beat of a phrase. With this on, LightPilot counts bars from where the kick dropped out, works out which phrase line the build is heading for, and switches to the drop look on that beat instead of waiting to hear the kick come back (about a second later). The controller shows "drop in N" beats during a build. Optionally add a half-beat blackout or white lift just before it. If the build doesn't drop, it falls back within two beats. Builds over a running kick are still handled the reactive way. It's a few comparisons per beat, so it costs essentially nothing on a DJ laptop.
- **Auto vibe** moves around your **starting vibe** and never far from it, going by the music's energy (kick density, tempo, brightness), and only after the mood has held for about 16 seconds. An Opener set never turns into a Rave.

---

## 12. Remote access

Everything works on the local network with nothing to set up. To reach LightPilot from somewhere else, for example a second operator at FOH on another network or checking a rig from home, use [Tailscale](https://tailscale.com) (free for personal use):

1. Install Tailscale on the LightPilot computer and on your phone or laptop, signed in to the same account.
2. Open `http://<the computer's Tailscale name or 100.x address>:8080` on the remote device.
3. Set a **control PIN** first.

Don't forward port 8080 on a router to the open internet. LightPilot is built for trusted networks.

---

## 13. Files and folders

Everything lives in the LightPilot folder (`~/LightPilot` on Mac and Linux, `%USERPROFILE%\LightPilot` on Windows):

| Path | What |
| --- | --- |
| `shows/` | Your shows (`my_show.json` is the default; copies per venue). Back these up. |
| `settings.json` | Global settings |
| `profiles/custom/` | Fixtures you built |
| `profiles/ofl/`, `profiles/gdtf/` | Library fixtures and any GDTF files you add |
| `logs/lightpilot.log` | The log. Attach it to bug reports. |

**GDTF files:** put `.gdtf` files in `profiles/gdtf/`, or download them from GDTF Share with `python -m lightpilot.gdtf_share login`, then `search <name>`, then `get <id>`. Fixtures you export from grandMA3 onPC as GDTF work too.

**Command line options** (`python -m lightpilot --help`):

- `--patch <show>`
- `--output auto|usb|enttec|opendmx|udmx|artnet|sim`
- `--input <audio device>`, `--list-inputs`
- `--web-port 8080`, `--osc-port 9000`
- `--wav <file>` (play a file instead of listening)
- `--open`, `--log <file>`

---

## 14. Troubleshooting

| Problem | Fix |
| --- | --- |
| Output says `simulator` | No DMX interface was found. Plug it in and press **Reconnect DMX** (Settings). Check the [hardware list](HARDWARE.md) and the USB interface type. |
| Red `DMX disconnected` | The interface was unplugged or bumped. Plug it back in; it reconnects within a second or two. |
| Lights flicker | With an "Open" type interface, try another USB port or a Pro type interface. Check the DMX cable and add a terminator at the end of the chain. |
| Wrong light responds | Run the **Patch test** (Rig Studio, Patch). Check each fixture's address and DMX mode against the patch. |
| Colors are wrong on one fixture | Its DMX mode on the fixture doesn't match the mode in the show. Check with the **Channel tester**. |
| Yellow "No audio detected" | Check the input and level in Settings. On a Mac, allow the microphone (System Settings, Privacy & Security, Microphone, LightPilot). The lights keep running a dim warm look meanwhile. |
| BPM wrong or never locks | Use a cleaner source (Serato's virtual audio or a line input). Raise **Room noise** if it's a mic in a loud room. |
| Phone can't connect | Use the same Wi-Fi as the computer. Some venue networks block devices from seeing each other: use a travel router or the computer's hotspot. On Windows, allow Python on Private networks in the firewall. |
| "Enter the PIN" on your phone | A control PIN is set. Enter it once per device, or clear it in Settings on the computer. |
| Mac: "The application LightPilot is not open anymore", or LightPilot isn't in /Applications | An older copy is still running from before the update that made LightPilot a normal app, so it never restarted to update itself. Restart the Mac (or click **Stop LightPilot** on the start page), then open LightPilot once: it updates and puts the new app in /Applications within about a minute. To do it in one step instead, open Terminal and run the command below this table. |
| Mac: asked for the microphone again after an update | The rebuilt app counts as a new app to macOS. Click **Allow**, or turn LightPilot on in System Settings, Privacy & Security, Microphone. |
| Opening LightPilot does nothing | It may already be running in the background. Go to `http://127.0.0.1:8080/start` in a browser on that computer. |
| LightPilot won't stop | Mac: Cmd+Q its Dock icon, or run `pkill -f "python -m lightpilot"` in Terminal. Windows: right-click its icon by the clock and choose **Stop LightPilot**, or end `pythonw.exe` in Task Manager. Linux: `pkill -f "python -m lightpilot"`. |
| Windows: no LightPilot icon by the clock | Click the ^ arrow by the clock; it may be in there (you can drag it out). If it's missing after an update, run **Install LightPilot (Windows).bat** again: your shows and settings are kept. |
| An update misbehaves | **Undo last update** on the start page. |
| Anything at a gig | **Stop LightPilot** blacks out and quits. Switch fixtures to their own sound-active mode, or plug in your usual controller, then send the log with a bug report afterwards. |

**Mac: stop the old copy, update and rebuild the app in one step.** Open Terminal (Cmd+Space, type Terminal), paste this, and press Return. It stops any LightPilot that's running, pulls the latest version, builds the app into /Applications (or your own Applications folder if you can't write to the main one) and opens it:

```
curl -s -X POST -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8080/api/quit; sleep 2; pkill -f "python -m lightpilot"; cd "$HOME/LightPilot" && git pull --ff-only && bash extras/make-mac-app.sh && open -a LightPilot
```

If you installed LightPilot somewhere other than the LightPilot folder in your home folder, change `$HOME/LightPilot` to that folder.

---

## 15. Known limits in the beta

- Most USB interfaces and Art-Net/sACN nodes are implemented to their published protocols, but haven't been confirmed on real hardware yet.
- Drop detection is strongest on dance music with a clear kick. Very soft sets mostly stay in ambient and groove looks.
- Song names from Serato are switched off for now; everything runs from the audio.
- One MIDI device at a time.
- Ableton Link, the GDTF Share download and Windows-specific paths have had less real-world testing than the Mac.
