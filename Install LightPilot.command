#!/bin/bash
# LightPilot installer. Run once (needs internet for about a minute). After that,
# LightPilot updates itself when you open it. Safe to run again: your shows are kept.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/LightPilot"
APP="$HOME/Applications/LightPilot.app"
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
  rm -rf "$APP"
  mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
  cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>LightPilot</string>
  <key>CFBundleDisplayName</key><string>LightPilot</string>
  <key>CFBundleIdentifier</key><string>com.rossaaronmusic.lightpilot</string>
  <key>CFBundleExecutable</key><string>LightPilot</string>
  <key>CFBundleIconFile</key><string>LightPilot</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$(.venv/bin/python -c 'import lightpilot; print(lightpilot.__version__)')</string>
  <key>LSUIElement</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>LightPilot listens to the music to run the lights.</string>
</dict></plist>
PLIST
  cat > "$APP/Contents/MacOS/LightPilot" <<SCRIPT
#!/bin/bash
# Runs LightPilot in the background (no Terminal window). Opening it again just shows the start page.
if /usr/bin/curl -s -m 1 http://127.0.0.1:8080/api/status >/dev/null 2>&1; then
  /usr/bin/open "http://127.0.0.1:8080/start"; exit 0
fi
cd "$DEST" || exit 1
mkdir -p logs
LOG="$DEST/logs/lightpilot.log"
[ -f "\$LOG" ] && [ "\$(/usr/bin/stat -f%z "\$LOG")" -gt 5000000 ] && mv "\$LOG" "\$LOG.1"
export PATH="/opt/homebrew/bin:/usr/local/bin:\$HOME/.local/bin:/usr/bin:/bin"
exec "$DEST/.venv/bin/python" -m lightpilot --open >> "\$LOG" 2>&1
SCRIPT
  chmod +x "$APP/Contents/MacOS/LightPilot"
  [ -f "$DEST/extras/LightPilot.icns" ] && cp "$DEST/extras/LightPilot.icns" "$APP/Contents/Resources/"
  touch "$APP"
  echo "LightPilot is in your Applications folder (open it from Launchpad or Spotlight)."
fi

say "Done! Starting LightPilot..."
open "$APP"
echo "LightPilot is running in the background. Its start page opens in your browser."
echo "From now on just open LightPilot from your Applications folder; it updates itself."
