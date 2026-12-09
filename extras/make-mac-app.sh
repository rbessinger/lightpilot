#!/bin/bash
# Builds LightPilot.app: a normal Mac app in the Applications folder. It sits in the Dock while
# LightPilot runs, clicking its Dock icon brings the start page back, and Cmd+Q (or Quit from the
# Dock) blacks the lights out and stops LightPilot. The installer runs this, and LightPilot runs
# it again by itself when the app needs rebuilding after an update.
set -e
DEST="${LIGHTPILOT_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
APP_VERSION=3          # bump when the app itself changes, so installed copies rebuild
PORT=8080

if [ -w /Applications ]; then TARGET="/Applications/LightPilot.app"
else mkdir -p "$HOME/Applications"; TARGET="$HOME/Applications/LightPilot.app"; fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cat > "$WORK/LightPilot.applescript" <<APPLESCRIPT
property root : "$DEST"
property port : "$PORT"
property misses : 0

on run
	startServer()
end run

on reopen
	startServer()
end reopen

on startServer()
	set misses to 0
	if serverUp() then
		open location "http://127.0.0.1:" & port & "/start"
	else
		-- only the server goes in the background, with nothing left attached to this script's
		-- output, so the app is free to answer the Dock and Quit straight away
		do shell script "cd " & quoted form of root & " || exit 1; mkdir -p logs; export PATH=/opt/homebrew/bin:/usr/local/bin:\$HOME/.local/bin:/usr/bin:/bin; nohup ./.venv/bin/python -m lightpilot --open --log logs/lightpilot.log > /dev/null 2>&1 < /dev/null &"
	end if
end startServer

on serverUp()
	try
		do shell script "/usr/bin/curl -s -m 1 -o /dev/null http://127.0.0.1:" & port & "/api/status"
		return true
	on error
		return false
	end try
end serverUp

on idle
	-- Stopped from the start page: leave the Dock too. Updates restart LightPilot within a few
	-- seconds, so only quit after about 40 seconds without it.
	if serverUp() then
		set misses to 0
	else
		set misses to misses + 1
		if misses is greater than or equal to 8 then quit
	end if
	return 5
end idle

on quit
	try
		do shell script "/usr/bin/curl -s -m 3 -o /dev/null -X POST -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:" & port & "/api/quit"
		delay 1.5
	end try
	try
		-- if it didn't stop (for example a PIN is required on this computer), stop it directly
		do shell script "pids=\$(/usr/sbin/lsof -ti tcp:" & port & " -sTCP:LISTEN); [ -n \"\$pids\" ] && kill \$pids; true"
	end try
	continue quit
end quit
APPLESCRIPT

/usr/bin/osacompile -s -o "$WORK/LightPilot.app" "$WORK/LightPilot.applescript"
P="$WORK/LightPilot.app/Contents/Info.plist"
VER="$("$DEST/.venv/bin/python" -c 'import lightpilot; print(lightpilot.__version__)' 2>/dev/null || echo 0)"
/usr/bin/plutil -replace CFBundleIdentifier -string org.lightpilot.app "$P"
/usr/bin/plutil -replace CFBundleName -string LightPilot "$P"
/usr/bin/plutil -replace CFBundleDisplayName -string LightPilot "$P"
/usr/bin/plutil -replace CFBundleShortVersionString -string "$VER" "$P"
/usr/bin/plutil -replace NSMicrophoneUsageDescription -string "LightPilot listens to the music to run the lights." "$P"
/usr/bin/plutil -replace NSAppleEventsUsageDescription -string "LightPilot opens its start page in your browser." "$P"
if [ -f "$DEST/extras/LightPilot.icns" ]; then
  cp "$DEST/extras/LightPilot.icns" "$WORK/LightPilot.app/Contents/Resources/applet.icns"
fi
echo "$APP_VERSION" > "$WORK/LightPilot.app/Contents/Resources/lightpilot-app-version"
echo "$DEST" > "$WORK/LightPilot.app/Contents/Resources/lightpilot-root"
/usr/bin/xattr -cr "$WORK/LightPilot.app" 2>/dev/null || true
/usr/bin/codesign --force --deep --sign - "$WORK/LightPilot.app" >/dev/null 2>&1 || true

rm -rf "$TARGET"
mv "$WORK/LightPilot.app" "$TARGET"
# the older installer put the app in your own Applications folder: one copy is enough
if [ "$TARGET" = "/Applications/LightPilot.app" ] && [ -d "$HOME/Applications/LightPilot.app" ]; then
  rm -rf "$HOME/Applications/LightPilot.app"
fi
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$TARGET" >/dev/null 2>&1 || true
touch "$TARGET"
echo "$TARGET"
