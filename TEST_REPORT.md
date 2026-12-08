# LightPilot 0.2.1 test report

Run on December 8, 2026 in a Linux test environment. Real lights, a real USB DMX interface and a real Mac were not available, so hardware is covered by simulations and protocol checks (listed under "Not tested").

## Results

| Area | Checks | Result |
| --- | --- | --- |
| Automated suite (`python3 -m pytest tests`) | 89 | All pass on Python 3.9, 3.11, 3.12 and 3.13 |
| Browser checks (every button on the phone controller, full Rig Studio session, phone and laptop sizes) | 47 | All pass |
| Clean install from a fresh copy (venv + requirements, launcher scripts) | 4 | Pass |
| One-hour soak (music + operator actions) | 1 | Pass: memory flat (294 MB start and end), worst frame 5 ms of a 25 ms budget |
| Simulated blocked microphone | 1 | Pass: warning on the phone, lights fall back to a dim warm look |

## What the automated suite covers

- **Fixtures:** every bundled profile and show loads; Tetra 12 channel map; address overlap, past-512, duplicate-name and missing-profile errors; GDTF modes, 16-bit channels, strobe ranges, virtual channels and multi-cell bars; Open Fixture Library files; library scan.
- **DMX output:** exact values for Tetra 4, 5 and 6-channel modes; RGBA and RGBW color mixing; software strobe; fog, haze and cold spark channels; nothing written outside a fixture's footprint; ENTTEC Pro packet format; Open DMX break/data/flush order; USB interface auto-detection; Art-Net packets.
- **Beat tracking:** tempo within 2% from 80 to 174 BPM; 44.1 and 48 kHz input; any audio block size; beat phase locked to kicks; silence, white noise, DC offset, clipping and corrupt samples; quiet input; tempo changes mid-set; speed headroom.
- **Autopilot:** section timeline on a test track (groove, breakdown, build, drop); every vibe keeps every value in range; chill never strobes; autopilot never fires sparks or fog unasked, even when sparks are armed; auto fog fires once on the drop.
- **Cues and safety:** GO, BACK, RELEASE, wrap-around, fades; positions and the live programmer; sparks refuse to fire unarmed, cap at 5 s, die on blackout and do not resume, disarm after 5 minutes; STOP ALL; identify and overrides; 0, 1, 40 and 240-fixture rigs.
- **Web, Companion and OSC:** pages and 3D files serve, path tricks are blocked; 38 Companion commands work and bad ones return clear errors; OSC strings, ints, floats, true/false and bundles; garbage packets ignored; rig save refuses conflicts and leaves the file untouched; good saves apply live, keep cues and write a backup; storing, re-storing and deleting cues and positions; 12 clients at once.
- **Gig resilience:** a slow interface does not slow the lights (40 frames per second held); a failing interface does not stop the show; unplugging and replugging USB recovers on its own and the phone shows "DMX disconnected" meanwhile.

## Bugs found and fixed by this testing

1. Slow songs (80 BPM) were read as 160 BPM, so lights would have pulsed twice per beat. Fixed by checking where the kick drums actually land.
2. Audio at 48 kHz drifted the tempo by about 9%. Fixed.
3. The "chill" vibe strobed for one beat on drops. Fixed: chill never strobes.
4. Corrupt audio samples could freeze the analysis permanently. Fixed: they are filtered out.
5. The Open DMX (cheap interface) driver could cut each DMX frame short, which shows up as flicker. Fixed: it waits for each frame to finish.
6. A slow USB interface could delay the light timing. Fixed: DMX sending runs on its own thread.
7. Saving the rig could send DMX from two places at once. Fixed.
8. An unplugged USB interface stayed dead until restart. Fixed: automatic reconnect.

## Not tested (needs your hardware)

- Real DMX into the Tetra 12s (channel order assumed from the Tetra 6 manual; check the fixture menu shows 6-channel mode).
- A real ENTTEC, ProX or DMXking interface on macOS (protocols verified against fakes; macOS has the FTDI driver built in).
- Serato Virtual Audio and the Mac microphone (the macOS audio package was confirmed to include its audio library).
- Ableton Link with Serato, and downloads from GDTF Share.
- Real fog, haze, bubble and cold spark machines (check each machine's DMX values in its manual).
