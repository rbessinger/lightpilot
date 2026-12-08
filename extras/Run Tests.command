#!/bin/bash
# Double-click to run LightPilot's automated tests. Installs the test tool the first time.
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then echo "LightPilot isn't installed yet: double-click 'Install LightPilot' first."; read -p "Press Enter to close."; exit 1; fi
if ! .venv/bin/python -c "import pytest" 2>/dev/null; then
  echo "Installing the test tool (one time)..."
  UV=$(command -v uv || ls "$HOME/.local/bin/uv" /opt/homebrew/bin/uv 2>/dev/null | head -1)
  "$UV" pip install --python .venv/bin/python pytest -q
fi
echo "Running tests (about 40 seconds)..."
.venv/bin/python -m pytest -q -p no:cacheprovider tests
echo; read -p "Done. Press Enter to close this window."
