# LightPilot

Music-driven DMX lighting. Your phone is the remote.

## Every day

Open **LightPilot** from your Applications folder (or Spotlight). It runs quietly in the background and opens its start page with a QR code. Scan it with your phone to open the controller.

- **Updates install themselves** when you open LightPilot, if there's internet. They never install mid-show, and with no internet it just starts the version you have.
- The start page shows your version, lists what's new when an update is waiting, and has **Update now**, **Undo last update** and **Stop LightPilot** buttons.
- Your show, rig, cues and settings are never touched by an update.

## Install on another Mac (once)

That Mac needs the GitHub app or `gh` signed in to rbessinger (LightPilot lives in a private repo). Then paste this one line into Terminal:

    gh repo clone rbessinger/lightpilot "/Users/$USER/LightPilot" && bash "/Users/$USER/LightPilot/Install LightPilot.command"

It takes about a minute. After that, it's the same as above: open LightPilot, and it keeps itself up to date.

## At a gig

1. Plug in the USB DMX interface and the lights.
2. Open **LightPilot**. It finds the interface and Serato's audio on its own.
3. Scan the QR code. If the page says **Preview mode**, the interface isn't plugged in.

Want to see it first with no lights? Double-click **Try the Demo**. To run the automated tests, double-click **extras/Run Tests**.

Everything else (Rig Studio, cues, effects machines, Stream Deck, troubleshooting) is in **GUIDE.md**.
