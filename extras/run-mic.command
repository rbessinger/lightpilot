#!/bin/bash
# Double-click to run with no lights, listening to the Mac's microphone (play music nearby).
cd "$(dirname "$0")/.."
.venv/bin/python -m lightpilot --output sim --open
read -p "LightPilot stopped. Press Enter to close."
