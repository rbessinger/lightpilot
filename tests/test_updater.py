"""Self-updater: check, apply, keep the user's files, roll back. Uses a local bare repo as 'GitHub'."""
import os
import subprocess

import pytest

from lightpilot import updater

pytestmark = pytest.mark.skipif(updater._git_bin() is None, reason="git not installed")


def sh(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t"})


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


@pytest.fixture
def repos(tmp_path, monkeypatch):
    remote, dev, inst = tmp_path / "remote.git", tmp_path / "dev", tmp_path / "install"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(remote)], check=True, capture_output=True)
    sh(tmp_path, "clone", str(remote), str(dev))
    write(dev / "lightpilot" / "__init__.py", '__version__ = "1.0.0"\n')
    write(dev / "requirements.txt", "")
    write(dev / ".gitignore", "shows/my_show.json\n")
    sh(dev, "add", "-A"); sh(dev, "commit", "-m", "first"); sh(dev, "push", "-q", "origin", "HEAD:main")
    sh(tmp_path, "clone", "-q", str(remote), str(inst))
    write(inst / "shows" / "my_show.json", '{"mine": true}')          # the user's own show
    monkeypatch.setattr(updater, "ROOT", str(inst))
    monkeypatch.setattr(updater, "PREV_FILE", str(inst / ".lightpilot_prev"))
    monkeypatch.setattr(updater, "local_version",
                        lambda: open(inst / "lightpilot" / "__init__.py").read().split('"')[1])
    monkeypatch.setattr(updater, "_install_requirements", lambda: None)
    monkeypatch.setattr(updater, "_self_test", lambda: None)
    return dev, inst


def release(dev, version, msg):
    write(dev / "lightpilot" / "__init__.py", f'__version__ = "{version}"\n')
    sh(dev, "commit", "-qam", msg); sh(dev, "push", "-q", "origin", "HEAD:main")


def test_up_to_date(repos):
    st = updater.check()
    assert st["enabled"] and not st["available"] and st["error"] is None


def test_finds_and_applies_update_keeping_user_files(repos):
    dev, inst = repos
    release(dev, "1.1.0", "New festival palettes")
    st = updater.check()
    assert st["available"] and st["remote_version"] == "1.1.0" and st["changes"] == ["New festival palettes"]
    res = updater.apply()
    assert res["updated"] and res["version"] == "1.1.0" and res["can_undo"]
    assert open(inst / "shows" / "my_show.json").read() == '{"mine": true}'


def test_undo_goes_back(repos):
    dev, inst = repos
    release(dev, "1.1.0", "x")
    updater.apply()
    st = updater.rollback()
    assert st["version"] == "1.0.0" and not st["can_undo"]


def test_failed_self_test_rolls_back_by_itself(repos, monkeypatch):
    dev, inst = repos
    release(dev, "2.0.0", "broken")

    def boom():
        raise RuntimeError("new version won't start")
    monkeypatch.setattr(updater, "_self_test", boom)
    with pytest.raises(RuntimeError):
        updater.apply()
    assert updater.local_version() == "1.0.0"


def test_offline_is_harmless(repos):
    dev, inst = repos
    sh(inst, "remote", "set-url", "origin", "/nonexistent/repo.git")
    st = updater.check(timeout=5)
    assert st["error"] and not st["available"]


def test_local_edits_to_program_files_are_stashed_not_lost(repos):
    dev, inst = repos
    write(inst / "requirements.txt", "my local tweak\n")
    release(dev, "1.2.0", "y")
    assert updater.apply()["updated"]
    stash = subprocess.run(["git", "stash", "list"], cwd=inst, capture_output=True, text=True).stdout
    assert "lightpilot auto-stash" in stash
