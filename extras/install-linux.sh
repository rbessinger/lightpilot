#!/bin/bash
# LightPilot on Linux: sets up Python and adds LightPilot to your app menu, so it opens like any
# app. Opening it again while it runs brings the start page back; Stop LightPilot on the start
# page quits it. Safe to run again. Needs Python 3.10+ and PortAudio (sudo apt install libportaudio2).
set -e
DEST="$(cd "$(dirname "$0")/.." && pwd)"
cd "$DEST"
if [ ! -x .venv/bin/python ]; then
  echo "Getting Python ready (first time only, about a minute)"
  python3 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
if ! .venv/bin/pip install --quiet -r requirements.txt; then
  # python-rtmidi builds from source on some distros; LightPilot runs without it (no MIDI controllers)
  grep -v '^python-rtmidi' requirements.txt > .venv/req-no-midi.txt
  .venv/bin/pip install --quiet -r .venv/req-no-midi.txt
  echo "MIDI controllers: skipped. To add them: sudo apt install libasound2-dev build-essential, then run this again."
fi
.venv/bin/pip install --quiet LinkPython-extern 2>/dev/null && echo "Ableton Link: installed" || echo "Ableton Link: skipped (LightPilot uses its own beat tracking)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS" "$DEST/logs"
cat > "$APPS/lightpilot.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=LightPilot
GenericName=Lighting controller
Comment=Music-driven DMX lighting
Exec=sh -c 'cd "$DEST" && exec .venv/bin/python -m lightpilot --open --log logs/lightpilot.log'
Icon=$DEST/docs/brand/icon-512.png
Terminal=false
Categories=AudioVideo;Audio;
StartupNotify=false
DESKTOP
chmod +x "$APPS/lightpilot.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
if ! id -nG | grep -qw dialout; then
  echo "For a USB DMX interface, add yourself to the dialout group: sudo usermod -aG dialout \$USER (then log out and back in)"
fi
echo "LightPilot is in your app menu. Opening it now..."
nohup .venv/bin/python -m lightpilot --open --log logs/lightpilot.log >/dev/null 2>&1 &
