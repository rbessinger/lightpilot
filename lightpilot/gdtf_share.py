"""Search and download fixture profiles from GDTF Share (gdtf-share.com).

GDTF is the open fixture format grandMA3 reads natively; manufacturers publish and
update their files on GDTF Share. A free account is required.

    python3 -m lightpilot.gdtf_share login          # saves credentials locally
    python3 -m lightpilot.gdtf_share update         # refresh the full fixture list
    python3 -m lightpilot.gdtf_share search chauvet intimidator
    python3 -m lightpilot.gdtf_share get <rid>      # download into ./profiles/gdtf
    python3 -m lightpilot.gdtf_share modes profiles/gdtf/<file>.gdtf

Uses the same public API endpoints as BlenderDMX (apis/public/login.php,
getList.php, downloadFile.php?rid=...).
"""
from __future__ import annotations

import getpass
import http.cookiejar
import json
import os
import sys
import urllib.parse
import urllib.request

BASE = "https://gdtf-share.com/apis/public"
HOME = os.path.join(os.path.expanduser("~"), ".lightpilot")
CRED = os.path.join(HOME, "gdtf_share.json")
LIST = os.path.join(HOME, "gdtf_list.json")
DEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profiles", "gdtf")


def _opener():
    jar = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def _login(op):
    try:
        with open(CRED) as f:
            c = json.load(f)
    except FileNotFoundError:
        sys.exit("Run: python3 -m lightpilot.gdtf_share login")
    data = urllib.parse.urlencode({"user": c["user"], "password": c["password"]}).encode()
    r = op.open(f"{BASE}/login.php", data=data, timeout=30)
    if r.status != 200:
        sys.exit(f"GDTF Share login failed ({r.status})")


def cmd_login():
    os.makedirs(HOME, exist_ok=True)
    user = input("GDTF Share username: ").strip()
    pw = getpass.getpass("GDTF Share password: ")
    with open(CRED, "w") as f:
        json.dump({"user": user, "password": pw}, f)
    os.chmod(CRED, 0o600)
    op = _opener()
    _login(op)
    print("Saved. Now run: python3 -m lightpilot.gdtf_share update")


def cmd_update():
    op = _opener()
    _login(op)
    r = op.open(f"{BASE}/getList.php", timeout=60)
    d = json.loads(r.read())
    items = d.get("list", [])
    os.makedirs(HOME, exist_ok=True)
    with open(LIST, "w") as f:
        json.dump(items, f)
    print(f"{len(items)} fixture files indexed from GDTF Share")


def _load_list():
    try:
        with open(LIST) as f:
            return json.load(f)
    except FileNotFoundError:
        sys.exit("Run: python3 -m lightpilot.gdtf_share update")


def cmd_search(words):
    items = _load_list()
    words = [w.lower() for w in words]
    hits = [i for i in items
            if all(w in f"{i.get('manufacturer', '')} {i.get('fixture', '')}".lower() for w in words)]
    # newest revision first, manufacturer-made files first
    hits.sort(key=lambda i: (str(i.get("uploader", "")).lower() != "manufacturer",
                             -(i.get("lastModified") or 0) if isinstance(i.get("lastModified"), (int, float)) else 0))
    for i in hits[:40]:
        modes = ", ".join(m.get("name", "") + f" ({m.get('dmxfootprint', '?')}ch)" for m in (i.get("modes") or [])[:6])
        print(f"rid {i.get('rid'):>6}  {i.get('manufacturer')} | {i.get('fixture')} | rev {i.get('revision')} | {i.get('uploader', '')}")
        if modes:
            print(f"            modes: {modes}")
    print(f"{len(hits)} match(es)")


def cmd_get(rid):
    items = {str(i.get("rid")): i for i in _load_list()}
    i = items.get(str(rid))
    if not i:
        sys.exit(f"rid {rid} not in list; run update/search")
    op = _opener()
    _login(op)
    safe = lambda s: str(s).replace(" ", "_").replace("/", "_")
    name = f"{safe(i['manufacturer'])}@{safe(i['fixture'])}@{safe(i['revision'])}.gdtf"
    os.makedirs(DEST, exist_ok=True)
    data = op.open(f"{BASE}/downloadFile.php?rid={rid}", timeout=60).read()
    path = os.path.join(DEST, name)
    with open(path, "wb") as f:
        f.write(data)
    print("saved", path)
    cmd_modes(path)


def cmd_modes(path):
    from .fixtures import list_gdtf_modes, load_gdtf_profile
    for m in list_gdtf_modes(path):
        try:
            print("  ", load_gdtf_profile(path, m).describe())
        except Exception as e:
            print("  ", m, "->", e)


def main(argv=None):
    argv = argv or sys.argv[1:]
    if not argv:
        print(__doc__)
        return
    c, rest = argv[0], argv[1:]
    {"login": lambda: cmd_login(), "update": lambda: cmd_update(),
     "search": lambda: cmd_search(rest), "get": lambda: cmd_get(rest[0]),
     "modes": lambda: cmd_modes(rest[0])}.get(c, lambda: print(__doc__))()


if __name__ == "__main__":
    main()
