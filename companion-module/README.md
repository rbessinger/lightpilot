# LightPilot module for Bitfocus Companion

Buttons, feedback and variables for [LightPilot](https://github.com/rbessinger/lightpilot) in [Bitfocus Companion](https://bitfocus.io/companion) (4.x, and 3.5 and later).

## Install (no building needed)

1. Download **lightpilot-companion.tgz**. It's in this repo at `lightpilot/static/companion/`, and any running LightPilot also serves it at `http://<LightPilot computer>:8080/static/companion/lightpilot-companion.tgz`. The Mapping page has a download button.
2. In Companion, open **Modules**, choose **Import module package**, and pick the file.
3. Open **Connections**, add **LightPilot**, and enter the LightPilot computer's IP (or `127.0.0.1` on the same computer), port 8080, and your PIN if you set one.
4. Drag buttons from **Presets**.

## Build from source

```
cd companion-module
npm install
npx companion-module-build      # makes pkg.tgz
```

The module talks to LightPilot's HTTP API (`/api/...`, see `docs/CONTROLLERS.md`) and polls `/api/status` for feedback.
