#!/bin/bash
# LightPilot installer. Run once (needs internet for about a minute). After that,
# LightPilot updates itself when you open it. Safe to run again: your shows are kept.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/LightPilot"
say() { printf "\n\033[1m%s\033[0m\n" "$1"; }

say "Installing LightPilot into $DEST"
mkdir -p "$DEST/shows"
if [ "$SRC" != "$DEST" ]; then
  # program files: always replaced; shows: only added, never overwritten
  (cd "$SRC" && tar cf - --exclude ./.venv --exclude ./shows .) | (cd "$DEST" && tar xf -)
  for f in "$SRC"/shows/*.json; do [ -e "$DEST/shows/$(basename "$f")" ] || cp "$f" "$DEST/shows/"; done
fi
command -v xattr >/dev/null && xattr -dr com.apple.quarantine "$DEST" "$SRC" 2>/dev/null || true
cd "$DEST"

say "Getting Python ready (first time only, about a minute)"
UV="$(command -v uv || true)"
[ -z "$UV" ] && [ -x "$HOME/.local/bin/uv" ] && UV="$HOME/.local/bin/uv"
if [ -z "$UV" ]; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh >/dev/null
  UV="$HOME/.local/bin/uv"
fi
rm -rf .venv
"$UV" venv --quiet --python 3.12 .venv
"$UV" pip install --quiet --python .venv/bin/python -r requirements.txt
if [ -z "$LIGHTPILOT_SKIP_LINK" ] && "$UV" pip install --quiet --python .venv/bin/python LinkPython-extern 2>/dev/null; then
  echo "Ableton Link (Serato tempo sync): installed"
else
  echo "Ableton Link: skipped (LightPilot uses its own beat tracking)"
fi

say "Checking the install"
.venv/bin/python - <<'PY'
import numpy, serial, lightpilot
from lightpilot.fixtures import load_patch
load_patch("shows/tetra12_x4.json")
try:
    import sounddevice
    print("Audio input: ready")
except Exception as e:
    print("Audio input: NOT ready (" + str(e) + ")")
print("LightPilot", lightpilot.__version__, "is ready")
PY
chmod +x "$DEST"/*.command "$DEST"/extras/*.command 2>/dev/null || true

if [ "$(uname)" = "Darwin" ]; then
  say "Adding LightPilot to your Applications folder"
  APP="$(bash "$DEST/extras/make-mac-app.sh")"
  echo "LightPilot is in your Applications folder (open it from Launchpad or Spotlight)."
fi

say "Done! Starting LightPilot..."
[ -n "$APP" ] && open "$APP"
echo "LightPilot is running in the background. Its start page opens in your browser."
echo "From now on open LightPilot from your Applications folder like any app. It sits in the Dock"
echo "while it runs: click the icon for the start page, Cmd+Q to stop. It updates itself."
