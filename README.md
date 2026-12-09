<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/wordmark.svg">
    <img src="docs/brand/wordmark-on-light.svg" alt="LightPilot" width="420">
  </picture>
</p>

<p align="center"><b>Music-driven DMX lighting that runs itself. Your phone is the remote.</b><br>
Free and open source · macOS, Windows and Linux · <b>public beta</b></p>

<p align="center"><img src="docs/img/rig-and-controller.png" alt="LightPilot controller and Rig Studio" width="900"></p>

LightPilot listens to the music. It finds the beat and the song sections: intro, groove, breakdown, build and drop, plus speeches and silence. Then it runs your lights to match. It is built for mobile DJs, small venues, bands and anyone who wants a good-looking show without programming a console. It starts with 4 lights on one USB dongle and grows to several universes over Art-Net or sACN.

> **Beta software.** It works and is tested, but it hasn't seen many real rigs yet. Try it at home before a gig, keep a backup plan (most fixtures have a sound-active mode), and please [report what you find](#feedback-and-bugs).

## What it does

- **Autopilot that follows the music.** Kick-drum beat tracking, input auto-gain, and section detection. A library of 274 palettes, 161 effects and 133 moving-head movements, chosen to fit the song. Groups get colors that go together, and white is saved for accents.
- **Five vibes:** Intro, Opener, Club, Rave and Sicko Mode. They set the strobe budget, speed and brightness. **Auto vibe** follows the music's own energy.
- **Phone, tablet and laptop control** on the same Wi-Fi, for as many devices as you like. Includes a light and dark theme, an optional PIN, and an MC-only run-of-show page.
- **Console-style buttons:** blinder, strobe and blackout, each set to flash, toggle or bump. You choose what each fixture group does while they're on.
- **Rig Studio:** a 3D previs that shows fog, haze, CO2, bubbles and sparks. It also covers patching, bulk fixture editing, cues and positions, and load-in checks.
- **Plot and patch PDF:** a printable light plot, patch list (with DIP switches), address maps and per-fixture channel charts for load-in.
- **About 200 real fixtures** from the Open Fixture Library, plus GDTF files and a builder that reads a fixture manual's channel list.
- **Moving heads:** pan/tilt limits, hung and reversed mounting, and zoom that breathes with the phrase. Focus, gobos (rotating and shaking) and prism all follow the music.
- **Effects machines:** fog (blast thickness, timer, auto on drops), haze and fan, bubbles, armed cold sparks, and CO2 (with a hold cutoff). Per-venue rules can block any of them.
- **Control from anything:** MIDI pads and faders (with MIDI learn), Stream Deck through our **Bitfocus Companion module** (ready-made buttons with live feedback), OSC, and plain HTTP.
- **Works with Serato's audio out**, an audio interface, or the computer's microphone.
- **Updates itself** at launch, with one-click undo.

<p align="center">
  <img src="docs/img/controller-phone.png" alt="Phone controller" width="230">&nbsp;
  <img src="docs/img/previs-effects.png" alt="Previs with CO2 and fog" width="560">
</p>

## What you need

- A Mac (macOS 12 or later), a Windows 10 or 11 PC, or a Linux machine.
- A way to get DMX out: a **USB DMX interface** (ENTTEC, DMXking, Eurolite, uDMX and most FTDI "Open DMX" cables), or an **Art-Net or sACN node**. See the [hardware list](docs/HARDWARE.md). With no interface, LightPilot runs in preview mode so you can try everything in the 3D previs.
- Music going in: Serato's virtual audio, an audio interface, or just the computer's microphone.

## Install

**Mac:** paste this into Terminal. It takes a couple of minutes, and you need internet the first time.

```
git clone https://github.com/rbessinger/lightpilot.git ~/LightPilot && bash ~/LightPilot/"Install LightPilot.command"
```

LightPilot appears in your Applications folder as a normal Mac app. Open it and a start page with a QR code appears; scan the code with your phone. While it runs it sits in the Dock: click the icon to bring the start page back, and Cmd+Q (or Quit from the Dock) blacks the lights out and stops it.

**Windows:** install [Git for Windows](https://git-scm.com/download/win) (or let the installer do it), then in PowerShell:

```
git clone https://github.com/rbessinger/lightpilot.git $HOME\LightPilot; & "$HOME\LightPilot\Install LightPilot (Windows).bat"
```

You can also download the ZIP from the green **Code** button and double-click **Install LightPilot (Windows).bat**. Without Git, automatic updates are off. LightPilot shows up in the Start menu and on the desktop. While it runs, its icon sits in the notification area by the clock (it may be under the ^ arrow): click it for the start page, right-click to stop. When Windows asks whether Python may use the network, allow **Private networks** so phones can connect.

**Linux:** use Python 3.10 or later and PortAudio (`sudo apt install libportaudio2`).

```
git clone https://github.com/rbessinger/lightpilot.git ~/LightPilot && bash ~/LightPilot/extras/install-linux.sh
```

LightPilot is then in your app menu. Opening it again while it runs brings the start page back.

For USB DMX on Linux, add yourself to the `dialout` group. **Try it with no lights:** on a Mac, double-click **Try the Demo**. Anywhere else, run `python -m lightpilot --output sim --open`.

## Quick start

1. Plug in the USB DMX interface and your lights, and set each light's DMX address and mode.
2. Open LightPilot, then scan the QR code on the start page with a phone or tablet.
3. Open **Rig Studio** (the view menu, top right). Use **Add** to put your fixtures in, **Patch** to check addresses, then **Save & apply**.
4. Play music and pick a vibe. Autopilot does the rest. Your performance buttons and cues are always on top.

## Stream Deck in two minutes (Companion module)

LightPilot comes with its own module for [Bitfocus Companion](https://bitfocus.io/companion) (free), so a Stream Deck gets ready-made buttons that light up with what's happening. There are no addresses to type.

1. **Get the module.** In LightPilot, open the view menu and choose **MIDI and Stream Deck**. On the **Stream Deck** tab, click **Download the LightPilot module** (`lightpilot-companion.tgz`). It's also in this repo at [`lightpilot/static/companion/`](lightpilot/static/companion/).
2. **Import it.** In Companion 4.x (3.5 and later also work), open **Modules**, choose **Import module package**, and pick the file.
3. **Connect it.** Open **Connections**, add **LightPilot**, and enter:
   - the LightPilot computer's IP, or `127.0.0.1` if Companion runs on the same computer;
   - port `8080`;
   - your control PIN, if you set one.
4. **Add buttons.** Open **Presets**, then **LightPilot**, and drag buttons onto your Stream Deck pages:

| Category | Buttons |
| --- | --- |
| Show | GO (shows the next cue's name), Back, Back to party, Next look, Autopilot, Stop FX, a section and BPM display |
| Performance | Blinder, Strobe, Blackout. Press and release are already set up, so they follow the Flash / Toggle / Bump setting from the controller's Button settings. |
| Vibe | Intro, Opener, Club, Rave, Sicko Mode, Auto. The active vibe lights up. |
| Effects | Fog 3 s, fog hold, auto fog, haze 0 / 40 / 80 %, bubbles, CO2 blast, CO2 hold |
| Cold sparks | Arm (shows the countdown), Disarm, Fire hold, Fire 3 s |
| Master | 100 %, 50 %, 0 % |
| Cues and positions | One button per cue and per mover position in the loaded show. The playing cue is green and the next one is highlighted. |

The module also has actions for everything else, including cue by name, manual color, color harmony, fan speed, sparks height, and a custom command. You can put variables in any button's text: `$(lightpilot:next_cue)`, `$(lightpilot:bpm)`, `$(lightpilot:section)`, `$(lightpilot:vibe)`, `$(lightpilot:sparks_armed_left)` and more.

No Companion? The same page lays out a Stream Deck and gives you each key's address for the Stream Deck app's own **Website** action. Details and the full command list are in **[Controllers](docs/CONTROLLERS.md)**. The module's source is in [`companion-module/`](companion-module/).

## More

The full walkthrough is in the **[user manual](docs/MANUAL.md)**. MIDI, Stream Deck, OSC and other controllers are in **[Controllers](docs/CONTROLLERS.md)**.

## Documentation

| | |
| --- | --- |
| [User manual](docs/MANUAL.md) | Every page and button, rigs, cues, venues, effects safety, multiple devices, troubleshooting |
| [Controllers](docs/CONTROLLERS.md) | MIDI learn, the Stream Deck / Companion module, OSC, TouchOSC, QLab, the HTTP command list |
| [Hardware](docs/HARDWARE.md) | Which DMX interfaces, nodes and audio sources work |
| [Changelog](CHANGELOG.md) | What changed in each version |
| [Contributing](CONTRIBUTING.md) | Running the tests, project layout, sending changes |

## Feedback and bugs

Beta testers, thank you. Please use [GitHub Issues](https://github.com/rbessinger/lightpilot/issues/new/choose). There are forms for bugs, feature ideas and fixture requests. The most useful details are:

- your computer and LightPilot version (bottom of the Settings page);
- your DMX interface and fixtures;
- what you expected and what happened;
- the log: `logs/lightpilot.log` in the LightPilot folder.

## License and credits

LightPilot is released under the [MIT License](LICENSE). LightPilot™ and the logo are trademarks of Ross Bessinger: forks are welcome under a different name (see [TRADEMARK.md](TRADEMARK.md)). Contributions are accepted under the terms in [CONTRIBUTING.md](CONTRIBUTING.md#contributions-and-licensing). Bundled fixture profiles come from the [Open Fixture Library](https://open-fixture-library.org) (MIT, see `profiles/ofl/LICENSE-OFL.txt`). The 3D previs uses [three.js](https://threejs.org) (MIT). The Serato history field IDs follow the open source [SSL Scrobbler](https://github.com/ben-xo/sslscrobbler) project. Not affiliated with Serato, ENTTEC, Chauvet, ADJ or any other brand named here.
