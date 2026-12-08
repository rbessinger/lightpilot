# LightPilot installer for Windows 10 and 11.
# Run it with "Install LightPilot (Windows).bat" (double-click). Needs internet for a few minutes.
# Safe to run again: your shows and settings are kept.
$ErrorActionPreference = "Stop"
$Repo = if ($env:LIGHTPILOT_SOURCE) { $env:LIGHTPILOT_SOURCE } else { "https://github.com/rbessinger/lightpilot.git" }
$Dest = Join-Path $env:USERPROFILE "LightPilot"
$Src = Split-Path -Parent $PSScriptRoot
function Say($m) { Write-Host ""; Write-Host $m -ForegroundColor Cyan }

Say "Installing LightPilot into $Dest"

# 1. git (so LightPilot can update itself)
$git = (Get-Command git -ErrorAction SilentlyContinue).Source
if (-not $git -and (Test-Path "$env:ProgramFiles\Git\cmd\git.exe")) { $git = "$env:ProgramFiles\Git\cmd\git.exe" }
if (-not $git -and (Get-Command winget -ErrorAction SilentlyContinue)) {
  Say "Installing Git (used for automatic updates)"
  winget install --id Git.Git -e --silent --accept-package-agreements --accept-source-agreements | Out-Null
  if (Test-Path "$env:ProgramFiles\Git\cmd\git.exe") { $git = "$env:ProgramFiles\Git\cmd\git.exe" }
}

# 2. the program files
if (Test-Path (Join-Path $Dest ".git")) {
  if ($git) { Say "Updating the existing copy"; & $git -C $Dest pull --ff-only --quiet }
} elseif ($git) {
  if (Test-Path $Dest) {
    # an old copy without git: keep its shows and settings, then clone fresh
    $keep = Join-Path $env:TEMP "lightpilot-keep"
    Remove-Item $keep -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory $keep | Out-Null
    foreach ($p in "shows", "settings.json", "profiles\custom") { if (Test-Path (Join-Path $Dest $p)) { Copy-Item (Join-Path $Dest $p) (Join-Path $keep $p) -Recurse -Force } }
    Remove-Item $Dest -Recurse -Force
  }
  Say "Downloading LightPilot"
  & $git clone --quiet $Repo $Dest
  if ($keep -and (Test-Path $keep)) { Copy-Item (Join-Path $keep "*") $Dest -Recurse -Force }
} elseif ($Src -ne $Dest) {
  Say "Git isn't available, copying the files (automatic updates will be off)"
  New-Item -ItemType Directory -Force $Dest | Out-Null
  Copy-Item (Join-Path $Src "*") $Dest -Recurse -Force -Exclude ".venv"
}
Set-Location $Dest

# 3. Python, via uv
Say "Getting Python ready (first time only, a minute or two)"
$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = Join-Path $env:USERPROFILE ".local\bin\uv.exe" }
if (-not (Test-Path $uv)) {
  $env:UV_NO_MODIFY_PATH = "1"
  Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
  $uv = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
}
if (Test-Path ".venv") { Remove-Item ".venv" -Recurse -Force }
& $uv venv --quiet --python 3.12 .venv
& $uv pip install --quiet --python .venv\Scripts\python.exe -r requirements.txt

Say "Checking the install"
& .venv\Scripts\python.exe -c "import numpy, serial, lightpilot; from lightpilot.fixtures import load_patch; load_patch('shows/tetra12_x4.json'); print('LightPilot', lightpilot.__version__, 'is ready')"

# 4. shortcuts (Start menu and desktop): run in the background, no console window
Say "Adding LightPilot to the Start menu and desktop"
$shell = New-Object -ComObject WScript.Shell
$targets = @((Join-Path ([Environment]::GetFolderPath("Programs")) "LightPilot.lnk"), (Join-Path ([Environment]::GetFolderPath("Desktop")) "LightPilot.lnk"))
foreach ($t in $targets) {
  $s = $shell.CreateShortcut($t)
  $s.TargetPath = Join-Path $Dest ".venv\Scripts\pythonw.exe"
  $s.Arguments = "-m lightpilot --open --log logs\lightpilot.log"
  $s.WorkingDirectory = $Dest
  $s.IconLocation = Join-Path $Dest "extras\LightPilot.ico"
  $s.Description = "LightPilot: music-driven DMX lighting"
  $s.Save()
}

if ($env:LIGHTPILOT_CI) { Say "Installed (CI run, not starting)"; exit 0 }
Say "Done. Starting LightPilot..."
Write-Host "If Windows asks whether Python may use the network, allow Private networks so phones and tablets can connect."
Start-Process -FilePath (Join-Path $Dest ".venv\Scripts\pythonw.exe") -ArgumentList "-m lightpilot --open --log logs\lightpilot.log" -WorkingDirectory $Dest
Start-Sleep -Seconds 2
