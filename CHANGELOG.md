# Changelog

## 0.7 (public beta)

- **Plot and patch (print / PDF):** light plot from above, patch list with optional DIP switch patterns, DMX address maps, channel charts per fixture model, and cues. It's in the Patch tab and the view menu.
- **Bitfocus Companion module:** import `lightpilot-companion.tgz` (Modules, Import module package) for ready-made Stream Deck buttons with live feedback, a button per cue and position, and variables. The source is in `companion-module/`.
- **Serato history following switched off** (it slowed some DJ laptops during a set). LightPilot runs from Serato's audio out, and auto vibe goes by the music's energy.
- **Lighter on the computer:** the live state is built once for all open pages, pages poll less in the background, and the 3D previs renders lighter.
- **+ New show** (empty stage, a copy of this show, or a copy of another) and **+ New venue** (same rig, fresh venue info) in Settings.
- **Easier 3D placement:** tap the stage to place new fixtures, snap to 0.5 m or 0.25 m, a position readout while dragging, drop lines to the floor, arrow-key nudging, and one-tap Floor / Stand / Truss heights.
- **Mapping page** for MIDI (tap an action, press a pad; live green highlight) and Stream Deck (visual layout for every model, starter layouts, copy-ready addresses, Try it). Cues and positions can be mapped by name.
- **Per-fixture button rules:** each fixture can ignore, go dark, or swap behavior on Blinder, Strobe and Blackout, and house or aisle lights can stay on through Blackout.
- **Open source** under the MIT license. New README, user manual, controllers guide and hardware list, plus issue forms.
- **Windows support:** installer, Start menu and desktop shortcuts, background running, self-update. CI runs the tests on macOS, Windows and Linux.
- **Universal USB DMX:** finds interfaces on every OS. Adds uDMX dongles. Reconnect picks up an interface plugged in after launch. USB type can be set by hand.
- **View menu** on every page (Rig + Controller, Rig Studio, Controller, Previs only, Run of show, Settings, Start page) and a **dark / light** toggle (dark by default).
- **Tablet layout** for the controller (2 or 3 columns). Easier **manual color** (per group, rainbow bar, color picker).
- **PIN lock** for other devices, plus an **MC PIN** that opens only the run of show. The connected devices are listed.
- **Bulk fixture editing:** position, align, arrange (gap, arc, circle, mirror), aim, sequential addressing, renaming, mover settings. Drag several fixtures at once, and hold Shift to change height.
- **Groups get harmonious palettes** (opposites, split, triad, neighbors). White only goes to an accent group, never the whole rig.
- **Movers:** size breathes with the phrase, auto focus, rotating and shaking gobos, prism rotation.
- **CO2 jets** (hold with cutoff, blast, auto on drops). Separate fog blast thickness, haze thickness and fan speed.
- **Previs atmosphere:** fog, haze (beams show more), CO2, bubbles, sparks.
- **Per-group blinder and strobe behavior:** each group joins in, goes dark, or keeps its look.
- **Audio:** input auto-gain, kick-lock indicator, and the music's energy moves the vibe when there's no song info.
- **New vibes:** Intro, Opener, Club, Rave, Sicko Mode. Older shows map automatically.

## 0.6

Fixture builder, MIDI learn, Art-Net and sACN universes, venue presets.

## 0.5

Serato song awareness, load-in check, music-driven zoom, gobos and prism, run of show.

## 0.4

Settings page, about 200 Open Fixture Library fixtures with type-aware previs, mover mounting and limits, SFX controls.
