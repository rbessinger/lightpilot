## LightPilot

Controls [LightPilot](https://github.com/rbessinger/lightpilot), the free, music-driven DMX lighting software. It covers cues, Blinder, Strobe and Blackout, vibes, fog, haze, CO2, cold sparks, master and colors, with live button feedback.

**Setup**

1. Run LightPilot. Its start page shows the computer's address, for example `http://192.168.1.20:8080`.
2. Add this connection, then enter that IP and port 8080. Use `127.0.0.1` if Companion runs on the same computer.
3. If you set a control PIN in LightPilot, enter it here.
4. Drag buttons from **Presets**. **Cues (this show)** and **Positions (this show)** fill in from your show automatically.

**Tips**

- The Blinder, Strobe and Blackout presets send **Press** on button down and **Release** on button up. They follow the Flash / Toggle / Bump setting you chose in LightPilot's Button settings.
- The GO preset shows the next cue's name.
- Cold sparks only fire when armed (arming lasts 5 minutes). Keep ARM and FIRE on different buttons.
- Variables: `$(lightpilot:section)`, `bpm`, `vibe`, `cue`, `next_cue`, `position`, `autopilot`, `blackout`, `blinder`, `strobe`, `fog`, `haze`, `bubbles`, `co2`, `sparks_armed`, `sparks_armed_left`, `warning`. If you renamed the connection, use that name instead of `lightpilot`.
- **Custom command** sends any LightPilot command path. See the [controllers guide](https://github.com/rbessinger/lightpilot/blob/main/docs/CONTROLLERS.md).
