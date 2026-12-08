#!/bin/bash
# Starts LightPilot. A start page opens with a QR code for your phone.
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "LightPilot isn't installed yet: double-click 'Install LightPilot' first."
  read -p "Press Enter to close."
  exit 1
fi
# Already running? Just bring up the start page instead of starting a second copy.
if curl -s -m 2 http://127.0.0.1:8080/api/status >/dev/null 2>&1; then
  echo "LightPilot is already running: opening its start page."
  open "http://127.0.0.1:8080/start" 2>/dev/null || xdg-open "http://127.0.0.1:8080/start" 2>/dev/null
  sleep 2
  osascript -e 'tell application "Terminal" to close (every window whose name contains "LightPilot.command" and busy is false)' >/dev/null 2>&1 &
  exit 0
fi
.venv/bin/python -m lightpilot --open "$@"
echo
read -p "LightPilot stopped. Press Enter to close this window."
