import json
import os
import shutil
import socket
import struct
import threading
import time
import urllib.error
import urllib.request

import pytest

from conftest import ROOT, groove_audio
from lightpilot.app import Show, serve, osc_server
from lightpilot.fixtures import load_patch
from lightpilot.output import NullOutput


def free_port(kind=socket.SOCK_STREAM):
    s = socket.socket(socket.AF_INET, kind)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def server(tmp_path):
    shutil.copytree(os.path.join(ROOT, "shows"), tmp_path / "shows")
    shutil.copytree(os.path.join(ROOT, "profiles"), tmp_path / "profiles")
    path = str(tmp_path / "shows" / "wedding_demo.json")
    show = Show(load_patch(path), NullOutput(), "wedding", show_path=path)
    show.analyzer.feed(groove_audio(124, seconds=6))
    srv = serve(show, 0)
    port = srv.server_address[1]
    osc = free_port(socket.SOCK_DGRAM)
    osc_server(show, osc)
    th = threading.Thread(target=show.loop, daemon=True)
    th.start()
    time.sleep(0.2)
    yield show, f"http://127.0.0.1:{port}", osc, path
    show.running = False
    srv.shutdown()


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read()


def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_pages_and_static(server):
    _, base, _, _ = server
    for path, ctype in [("/", "text/html"), ("/rig", "text/html"),
                        ("/static/vendor/three.module.min.js", "text/javascript"),
                        ("/static/vendor/OrbitControls.js", "text/javascript")]:
        code, ct, body = get(base + path)
        assert code == 200 and ct.startswith(ctype) and len(body) > 1000, path
    assert get(base + "/static/../app.py")[0] == 404
    assert get(base + "/static/%2e%2e/app.py")[0] == 404
    assert get(base + "/static/nope.js")[0] == 404


def test_state_shape(server):
    _, base, _, _ = server
    s = json.loads(get(base + "/state")[2])
    for k in ("cells", "fixtures", "pan_tilt", "scenes", "positions", "sfx", "section", "bpm", "ov", "palette_colors", "groups"):
        assert k in s
    assert len(s["cells"]) == 6 and s["sfx"]["machines"]
    assert s["scenes"][0] == "Grand entrance"


COMPANION_OK = ["go", "go", "back", "release", "cue/First%20dance", "cue/Cake%20cutting", "position/Couple%20center",
                "position/release", "fog/on", "fog/off", "fog/burst/2", "haze/40", "haze/0", "bubbles/toggle",
                "bubbles/off", "autofog/toggle", "sparks/arm", "sparks/fire/1", "sparks/hold/on", "sparks/hold/off",
                "sparks/height/70", "sparks/disarm", "stop", "blackout/toggle", "blackout/off", "blinder/on",
                "blinder/off", "strobe/on", "strobe/off", "style/club", "vibe/wedding", "autopilot/toggle",
                "autopilot/on", "master/80", "palette/ocean", "effect/chase", "next", "status"]
COMPANION_BAD = ["nonsense", "cue/Nope", "sparks/fire/2", "sparks/whatever", "haze/abc"]


def test_companion_http_commands(server):
    show, base, _, _ = server
    for path in COMPANION_OK:
        code, _, body = get(base + "/api/" + path)
        assert code == 200, (path, body)
    for path in COMPANION_BAD:          # sparks/fire after stop: disarmed
        code, _, body = get(base + "/api/" + path)
        assert code == 400 and b"error" in body, path
    st = json.loads(get(base + "/api/status")[2])
    assert st["style"] == "opener" and st["autopilot"] is True and st["sparks_armed"] is False


def test_companion_post_works_too(server):
    _, base, _, _ = server
    code, j = post(base + "/api/cue/First%20dance", {})
    assert code == 200 and j["cue"] == "First dance"


def test_osc(server):
    show, base, osc, _ = server
    def s(x):
        b = x.encode() + b"\0"
        return b + b"\0" * ((4 - len(b) % 4) % 4)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send = lambda m: sock.sendto(m, ("127.0.0.1", osc))
    send(s("/lightpilot/cue") + s(",s") + s("Cake cutting"))
    send(s("/lightpilot/master") + s(",f") + struct.pack(">f", 60.0))
    send(s("/lightpilot/haze") + s(",i") + struct.pack(">i", 30))
    send(s("/lightpilot/bubbles") + s(",T"))
    inner = s("/lightpilot/position") + s(",s") + s("Home")
    send(s("#bundle") + b"\0" * 8 + struct.pack(">i", len(inner)) + inner)
    send(b"garbage that is not osc")           # must not kill the listener
    send(s("/lightpilot/go"))
    time.sleep(0.3)
    st = json.loads(get(base + "/api/status")[2])
    assert st["cue"] == "Open dance floor"     # Cake cutting, then GO
    assert st["haze"] == 25 and st["bubbles"] is False  # the Open dance floor cue sets haze 25%, bubbles off
    assert st["position"] == "Home"
    assert show.engine.ov["master"] == pytest.approx(0.6)


def test_rig_save_conflict_is_rejected_and_nothing_changes(server):
    show, base, _, path = server
    before = open(path).read()
    rig = json.loads(get(base + "/api/rig")[2])
    rig["fixtures"][1]["address"] = 3            # overlaps Tetra L2 (1-6)
    code, j = post(base + "/api/rig", rig)
    assert code == 400 and "overlaps" in j["error"]
    assert open(path).read() == before
    assert len(show.fixtures) == 13


def test_rig_save_applies_live_and_keeps_backup(server):
    show, base, _, path = server
    rig = json.loads(get(base + "/api/rig")[2])
    rig["fixtures"].append({"name": "New Par", "profile": "../profiles/venue_tetra12_6ch.json",
                            "universe": 1, "address": 1, "x": 0, "y": 3, "z": 0})
    rig["fixtures"][0]["x"] = -4.5
    code, j = post(base + "/api/rig", rig)
    assert code == 200
    assert os.path.exists(path + ".bak")
    saved = json.load(open(path))
    assert any(f["name"] == "New Par" for f in saved["fixtures"])
    assert saved["fixtures"][0]["x"] == -4.5
    assert saved["scenes"] and saved["positions"]           # cues survive a rig save
    time.sleep(0.1)
    st = json.loads(get(base + "/state")[2])
    assert "New Par" in st["fixtures"] and 1 in show.frames  # universe 2 is now output
    # the saved file reloads cleanly
    assert len(load_patch(path)) == 14


def test_store_and_delete_cue_and_position(server):
    show, base, _, path = server
    assert post(base + "/api/scene", {"name": "Empty"})[0] == 400
    post(base + "/cmd", {"action": "programmer", "value": {"Tetra L1": {"color": "#ff0000", "intensity": 0.7},
                                                           "Mover L": {"pan": 0.2, "tilt": 0.8}}})
    code, j = post(base + "/api/scene", {"name": "Toasts", "fade": 2, "sfx": {"haze": 0.2}})
    assert code == 200
    cue = [c for c in j["scenes"] if c["name"] == "Toasts"][0]
    assert cue["looks"]["Tetra L1"]["color"] == "#ff0000" and cue["positions"]["Mover L"]["pan"] == 0.2
    assert cue["fade"] == 2 and cue["sfx"] == {"haze": 0.2}
    code, j = post(base + "/api/position", {"name": "Toast spot"})
    assert code == 200 and j["positions"][-1]["pan_tilt"] == {"Mover L": {"pan": 0.2, "tilt": 0.8}}
    saved = json.load(open(path))
    assert any(c["name"] == "Toasts" for c in saved["scenes"])
    # re-storing keeps its place in the list
    order = [c["name"] for c in saved["scenes"]]
    post(base + "/api/scene", {"name": "First dance"})
    assert [c["name"] for c in json.load(open(path))["scenes"]] == order
    post(base + "/api/scene", {"name": "Toasts", "delete": True})
    post(base + "/api/position", {"name": "Toast spot", "delete": True})
    saved = json.load(open(path))
    assert not any(c["name"] == "Toasts" for c in saved["scenes"])
    assert not any(p["name"] == "Toast spot" for p in saved["positions"])


def test_bad_json_and_unknown_actions(server):
    _, base, _, _ = server
    req = urllib.request.Request(base + "/cmd", data=b"{not json", headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=5)
    assert e.value.code == 400
    assert post(base + "/cmd", {"action": "does-not-exist"})[0] == 200   # ignored, not a crash


def test_concurrent_clients(server):
    show, base, _, _ = server
    errors = []

    def hammer(i):
        for k in range(40):
            try:
                if k % 3 == 0:
                    get(base + "/state")
                elif k % 3 == 1:
                    get(base + ["/api/go", "/api/haze/20", "/api/blinder/on", "/api/blinder/off"][k % 4])
                else:
                    post(base + "/cmd", {"action": "master", "value": (k % 10) / 10})
            except Exception as ex:
                errors.append(ex)

    threads = [threading.Thread(target=hammer, args=(i,)) for i in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert show.running and get(base + "/state")[0] == 200


def test_slow_interface_does_not_slow_rendering(tmp_path):
    class SlowOut:
        name = "slow"
        def __init__(self): self.sent = 0
        def send(self, u, d):
            time.sleep(0.024)              # like an Open DMX frame at 250 kbit/s
            self.sent += 1
        def close(self): pass
    path = os.path.join(ROOT, "shows", "tetra12_x4.json")
    out = SlowOut()
    show = Show(load_patch(path), out, "club")
    renders = []
    orig = show.engine.render
    show.engine.render = lambda a: (renders.append(time.monotonic()), orig(a))[1]
    th = threading.Thread(target=show.loop, daemon=True)
    th.start()
    time.sleep(3)
    show.running = False
    fps = (len(renders) - 1) / (renders[-1] - renders[0])
    assert 37 <= fps <= 41, fps
    # frames keep reaching the interface (about 40/s on a normal computer; shared CI machines
    # oversleep a lot, so only check that output keeps flowing, not the exact rate)
    assert out.sent > 20


def test_failing_interface_does_not_stop_the_show(tmp_path):
    class BrokenOut:
        name = "broken"
        def send(self, u, d): raise OSError("device unplugged")
        def close(self): pass
    show = Show(load_patch(os.path.join(ROOT, "shows", "tetra12_x4.json")), BrokenOut(), "club")
    th = threading.Thread(target=show.loop, daemon=True)
    th.start()
    time.sleep(1)
    assert th.is_alive() and show.looks
    show.running = False


def test_interface_unplug_and_replug_recovers():
    class FlakyOut:
        name = "flaky"
        def __init__(self): self.plugged, self.sent, self.reopens = True, 0, 0
        def send(self, u, d):
            if not self.plugged:
                raise OSError("device not configured")
            self.sent += 1
        def reopen(self):
            self.reopens += 1
            if not self.plugged:
                raise OSError("still unplugged")
        def close(self): pass
    out = FlakyOut()
    show = Show(load_patch(os.path.join(ROOT, "shows", "tetra12_x4.json")), out, "club")
    threading.Thread(target=show.loop, daemon=True).start()
    time.sleep(0.5)
    out.plugged = False
    time.sleep(1.5)
    assert show.state()["output"] == "DMX disconnected" and out.reopens >= 1
    before = out.sent
    out.plugged = True
    time.sleep(1.5)
    assert out.sent > before + 5 and show.state()["output"] == "flaky"
    show.running = False


def test_pin_locks_other_devices_and_mc_pin_opens_only_run_of_show(server):
    show, base, _osc, _path = server
    show.trust_local = False                 # pretend this test is another phone on the Wi-Fi
    assert get(base + "/state")[0] == 200, "no PIN: open"
    show.apply_settings({**show.settings, "pin": "2468", "mc_pin": "1357"})
    assert get(base + "/state")[0] == 401
    code, _ct, _b = get(base + "/settings")
    assert code == 200                       # urllib follows the redirect to the login page
    assert b"Enter the PIN" in _b or b"PIN" in _b
    assert get(base + "/api/go?pin=2468")[0] == 200, "Companion can pass the PIN"
    assert get(base + "/api/blackout/toggle?pin=1357")[0] == 401, "MC PIN can't reach the rig controls"
    assert get(base + "/api/go?pin=1357")[0] == 200 and get(base + "/show?pin=1357")[0] == 200
    code, j = post(base + "/api/login", {"pin": "0000"})
    assert code == 401
    req = urllib.request.Request(base + "/api/login", data=json.dumps({"pin": "2468"}).encode())
    with urllib.request.urlopen(req, timeout=5) as r:
        cookie = r.headers.get("Set-Cookie").split(";")[0]
    req = urllib.request.Request(base + "/state", headers={"Cookie": cookie})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.status == 200
    clients = json.loads(get(base + "/api/clients?pin=2468")[2])["clients"]
    assert clients and clients[0]["ip"] == "127.0.0.1"
    assert "auth_secret" not in json.loads(get(base + "/api/settings?pin=2468")[2])["settings"]
    show.trust_local = True
