#!/bin/bash
# Demo with no lights needed: plays a built-in test track so you can see how it reacts.
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Double-click 'Install LightPilot' first."; read -p "Press Enter to close."; exit 1; }
[ -f /tmp/lightpilot_test.wav ] || .venv/bin/python tests/make_test_track.py /tmp/lightpilot_test.wav >/dev/null
.venv/bin/python -m lightpilot --patch shows/wedding_demo.json --output sim --wav /tmp/lightpilot_test.wav --open
read -p "Demo finished. Press Enter to close."
