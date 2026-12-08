#!/bin/bash
# One-time setup on a Mac. Run:  bash setup.sh
set -e
cd "$(dirname "$0")/.."
if ! command -v python3 >/dev/null; then
  echo "Python 3 is not installed. Install it from https://www.python.org/downloads/ and run this again."
  exit 1
fi
python3 -m venv .venv
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt
# Optional: Ableton Link sync with Serato (skips quietly if it can't install)
.venv/bin/pip install LinkPython-extern >/dev/null 2>&1 && echo "Ableton Link support installed" || echo "Ableton Link support skipped (audio beat tracking will be used)"
chmod +x run-*.command
echo
echo "Done. Double-click 'run-test.command' to try it with the built-in test track (no lights needed)."
