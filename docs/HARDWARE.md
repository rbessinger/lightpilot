# Hardware

LightPilot sends standard DMX512. You need one thing between the computer and the lights: a **USB DMX interface** for one universe, or an **Art-Net or sACN node** on the network for more. With nothing plugged in, it runs in preview mode, and the 3D previs in Rig Studio shows everything.

> **Beta note:** every protocol below is implemented and covered by automated tests, but most of these interfaces haven't been tried with real hardware yet. If yours works (or doesn't), please [say so in an issue](https://github.com/rbessinger/lightpilot/issues/new/choose) so this table can be marked as confirmed.

## USB DMX interfaces

**Settings > DMX output > USB interface type** is **Automatic** by default. It finds the interface on macOS (`/dev/cu.usbserial…`), Windows (COM ports) and Linux (`/dev/ttyUSB…`). It also tells the two main kinds apart:

- **Pro type:** the interface has its own processor, so the DMX timing never depends on the computer. These are the most reliable.
- **Open type:** a plain FTDI chip, and the computer does the timing. These are cheap and fine for small rigs. If you ever see flicker, a Pro type fixes it.

If you plug the interface in after LightPilot has started, press **Reconnect DMX** on the Settings page.

| Interface | Type | Status | Notes |
| --- | --- | --- | --- |
| ENTTEC DMX USB Pro (70304) | Pro | Supported | The reference design. 5-pin output. |
| ENTTEC DMX USB Pro Mk2 (70314) | Pro | Supported (output 1) | The second output needs ENTTEC's private API and isn't used. |
| ENTTEC DMXIS | Pro | Should work | Uses the Pro protocol. Report your results. |
| DMXking ultraDMX Micro | Pro | Supported | 3-pin or 5-pin depending on version. |
| DMXking ultraDMX Pro / RDM Pro | Pro | Supported (port A) | |
| Eurolite USB-DMX512 PRO (cable or box) | Pro | Supported | If Automatic picks the wrong type, set the type to **Pro**. |
| ENTTEC Open DMX USB (70303) | Open | Supported | 5-pin output. |
| ProX X-DMX2USB | Open | Supported | Cheap, 3-pin. |
| Generic "USB to DMX" FTDI cables (Amazon, eBay) | Open | Supported | Most are FTDI clones of the Open DMX. Pick **Open** if Automatic guesses wrong. |
| uDMX (Anyma) and uDMX clones | uDMX | Supported | Uses libusb (installed with LightPilot). On Windows, install the WinUSB driver for it once with [Zadig](https://zadig.akeo.ie). On Linux, add a udev rule or run as a user with USB access. |
| Arduino or Teensy running [DMXUSB](https://github.com/DaAwesomeP/dmxusb) | Pro | Should work | Emulates the ENTTEC Pro. |

### Not supported (closed protocols)

These only talk to their maker's own software, so LightPilot can't drive them:

- SoundSwitch Micro DMX Interface;
- Chauvet DJ Xpress and ShowXpress USB interfaces;
- ADJ myDMX dongles;
- Sunlite, Daslight and other Nicolaudie boxes;
- DMX4ALL USB-DMX;
- Velleman K8062.

If one of these has an Art-Net or sACN mode, use that instead.

### Wireless DMX

Wireless DMX transmitters (Chauvet D-Fi, ADJ WiFLY, W-DMX and others) are just a cable replacement. Plug the transmitter into your interface's DMX output, and LightPilot doesn't need to know about it.

## Network: Art-Net and sACN (more universes)

In **Settings > DMX output > Universes**, press **+ Universe** and choose **Art-Net** or **sACN (E1.31)** for each universe:

- Enter the node's IP address, or leave it blank to broadcast (Art-Net) or multicast (sACN).
- **Node universe** is the number the node expects on its side.
- Universe 1 can stay on the USB interface while universes 2 and 3 go out over the network.
- Fixtures patched on a universe in Rig Studio go to that universe's output automatically.

This works with any Art-Net (I to 4) or sACN node or device. Examples:

- ENTTEC ODE, Storm and DIN Ethergate;
- DMXking eDMX1, eDMX2 and eDMX4;
- Eurolite Art-Net nodes;
- fixtures and LED controllers that take Art-Net or sACN directly;
- consoles and media servers that accept Art-Net or sACN input.

Keep lighting networks off busy venue Wi-Fi where you can: a small switch or a dedicated router is best.

## Getting the music in

Use the **Settings > Audio** input list. **Automatic** picks Serato's virtual audio when it's shared, and the computer's default input otherwise.

| Source | How | Quality |
| --- | --- | --- |
| **Serato's virtual audio** | In Serato, open Setup, then Audio, then check **Make Audio Output Available to Other Applications**. | Best. It's the exact master mix. Some hardware-mixed controllers can't share it, so test yours. |
| **Booth or second output into an audio interface** | Run the mixer's booth or record out into any USB audio interface, then pick that interface. | Excellent. Works with CDJs, any DJ software and live bands. |
| **Computer microphone** | Pick the built-in mic. | Works. Auto-gain brings a distant mic up. Raise **Room noise** in a loud room so speeches still read as quiet. |
| **Ableton Link** | Optional (`pip install LinkPython-extern`). Turn Link on in your DJ software. | Exact tempo and beat phase on top of the audio. |

**Serato song info** (title, BPM and genre for auto vibe and song-triggered cues) is read from Serato's history files on the same computer. It works with Serato DJ Pro's history format. Other DJ apps still work through the audio, just without song names.

## MIDI controllers

LightPilot works with any class-compliant USB MIDI controller (pads, keys, knobs and faders): Akai APC and MPD, Novation Launchpad and Launch Control, Korg nanoKONTROL, and DJ controllers in MIDI mode. Map them with MIDI learn. See [Controllers](CONTROLLERS.md).

## Fixtures

LightPilot ships with about 200 profiles from the Open Fixture Library. It also reads GDTF files and simple JSON profiles, and Rig Studio's **Build a fixture** reads the channel list from a manual. Any fixture with a DMX channel chart works. RGB, RGBW, RGBA and RGBWAUV pars and bars, color-wheel spots and washes, moving heads (8 or 16-bit pan and tilt, zoom, focus, gobos, gobo rotation, prism), strobes, blinders, fog, haze, fans, bubbles, cold sparks and CO2 are all understood.

Missing a fixture? Open a [fixture request](https://github.com/rbessinger/lightpilot/issues/new?template=fixture_request.yml) with a link to the manual.
