"""One-click updates from LightPilot's private GitHub repo.

The install folder is a git checkout. Your own files (shows/my_show.json, *.bak, .venv,
logs, profiles you add) are not tracked, so updates never touch them.

check()    -> fetch and report whether a newer version is waiting (and what changed)
apply()    -> fast-forward to it, install any new requirements, self-test, roll back on failure
rollback() -> go back to the version you had before the last update
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREV_FILE = os.path.join(ROOT, ".lightpilot_prev")
_lock = threading.Lock()
_status = {"checked": 0.0, "available": False, "behind": 0, "remote_version": None, "changes": [],
           "error": None, "busy": False}


WIN = os.name == "nt"


def _git_bin():
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    for c in (shutil.which("git"), "/opt/homebrew/bin/git", "/usr/local/bin/git", "/usr/bin/git",
              os.path.join(pf, "Git", "cmd", "git.exe")):
        if c and os.path.exists(c):
            return c
    return None


def _uv_bin():
    home = os.path.expanduser("~")
    for c in (shutil.which("uv"), "/opt/homebrew/bin/uv", f"{home}/.local/bin/uv", "/usr/local/bin/uv",
              os.path.join(home, ".local", "bin", "uv.exe"), os.path.join(home, ".cargo", "bin", "uv.exe")):
        if c and os.path.exists(c):
            return c
    return None


def _env():
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"           # never hang waiting for a password
    if not WIN:
        env["PATH"] = os.pathsep.join(["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", env.get("PATH", "")])
    return env


def _git(*args, timeout=20):
    g = _git_bin()
    if not g:
        raise RuntimeError("git is not installed")
    r = subprocess.run([g, *args], cwd=ROOT, capture_output=True, text=True, timeout=timeout, env=_env())
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "git failed")
    return r.stdout.strip()


def enabled() -> bool:
    return os.path.isdir(os.path.join(ROOT, ".git")) and _git_bin() is not None and \
        not os.environ.get("LIGHTPILOT_NO_UPDATES")


def local_version() -> str:
    from lightpilot import __version__
    return __version__


def status() -> dict:
    s = dict(_status)
    s.update(enabled=enabled(), version=local_version(), can_undo=os.path.exists(PREV_FILE))
    return s


def check(timeout=8) -> dict:
    """Fetch quietly; never raises (no internet at a venue is normal)."""
    if not enabled():
        return status()
    with _lock:
        try:
            _git("fetch", "--quiet", "origin", "main", timeout=timeout)
            behind = int(_git("rev-list", "--count", "HEAD..origin/main") or 0)
            changes = [c for c in _git("log", "--format=%s", "HEAD..origin/main").splitlines() if c][:12]
            m = re.search(r'__version__\s*=\s*"([^"]+)"', _git("show", "origin/main:lightpilot/__init__.py"))
            _status.update(checked=time.time(), available=behind > 0, behind=behind, changes=changes,
                           remote_version=m.group(1) if m else None, error=None)
        except Exception as e:      # offline, GitHub down, signed out...
            _status.update(checked=time.time(), error=str(e)[:200])
    return status()


def _py():
    """The console Python (pythonw on Windows has no output to check)."""
    exe = sys.executable
    if WIN and os.path.basename(exe).lower() == "pythonw.exe":
        alt = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.exists(alt):
            return alt
    return exe


def _install_requirements():
    uv = _uv_bin()
    req = os.path.join(ROOT, "requirements.txt")
    if uv:
        subprocess.run([uv, "pip", "install", "--quiet", "--python", _py(), "-r", req],
                       cwd=ROOT, timeout=300, env=_env(), check=True)


def _self_test():
    r = subprocess.run([_py(), "-c", "import lightpilot.app, lightpilot.library; print('ok')"],
                       cwd=ROOT, capture_output=True, text=True, timeout=60)
    if r.returncode != 0 or "ok" not in r.stdout:
        raise RuntimeError("the new version failed its self-test: " + (r.stderr.strip().splitlines() or ["?"])[-1])


def apply() -> dict:
    """Update to the newest version. Rolls back by itself if the new version doesn't start."""
    if not enabled():
        raise RuntimeError("updates aren't set up in this install")
    with _lock:
        _status["busy"] = True
        before = _git("rev-parse", "HEAD")
        try:
            _git("fetch", "--quiet", "origin", "main", timeout=30)
            if _git("rev-parse", "HEAD") == _git("rev-parse", "origin/main"):
                return {"updated": False, **status()}
            if _git("status", "--porcelain", "--untracked-files=no"):
                _git("stash", "push", "--quiet", "-m", f"lightpilot auto-stash {time.strftime('%Y-%m-%d %H:%M')}")
            _git("merge", "--ff-only", "--quiet", "origin/main", timeout=60)
            try:
                _install_requirements()
                _self_test()
            except Exception:
                _git("reset", "--hard", "--quiet", before)
                raise
            with open(PREV_FILE, "w") as f:
                f.write(before)
            _status.update(available=False, behind=0, changes=[], error=None)
            return {"updated": True, **status()}
        finally:
            _status["busy"] = False


def rollback() -> dict:
    if not os.path.exists(PREV_FILE):
        raise RuntimeError("there's no earlier version to go back to")
    with open(PREV_FILE) as f:
        prev = f.read().strip()
    with _lock:
        _git("reset", "--hard", "--quiet", prev)
        _install_requirements()
        os.remove(PREV_FILE)
    return status()


def restart():
    """Replace this process with a fresh LightPilot (same arguments, minus --open)."""
    args = [a for a in sys.argv[1:] if a != "--open"]
    if WIN:
        # Windows has no real exec: start the new copy (it waits for the port) and leave
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen([sys.executable, "-m", "lightpilot", *args], cwd=ROOT, creationflags=flags, close_fds=True)
        os._exit(0)
    os.execv(sys.executable, [sys.executable, "-m", "lightpilot", *args])
