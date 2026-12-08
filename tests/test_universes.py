"""Multi-universe output: sACN packets and per-universe routing."""
import json
import socket
import struct
import time

from lightpilot.output import SACN, Router, ArtNet, NullOutput
from lightpilot import settings as settings_mod
from test_server import server, post  # noqa: F401


def test_sacn_packet_layout():
    s = SACN(universe_offset=1)
    data = bytes(range(256)) * 2
    p = s.packet(0, data)
    assert len(p) == 638
    assert p[4:16] == b"ASC-E1.17\x00\x00\x00"
    assert struct.unpack(">H", p[113:115])[0] == 1          # universe 1 on the wire
    assert p[125] == 0 and p[126:126 + 512] == data          # start code, then the 512 slots
    assert p[108] == 100                                      # priority
    assert s.dest(0) == "239.255.0.1" and s.dest(255) == "239.255.1.0"
    assert s.packet(0, data)[111] == 2, "sequence counts up"


def test_router_sends_each_universe_to_its_output():
    sent = []

    class Fake(NullOutput):
        name = "Fake USB"

        def send(self, u, d):
            sent.append(("usb", u))
    usb = Fake()
    r = Router({0: {"type": "usb"}, 1: {"type": "artnet", "target": "127.0.0.1", "net": 7},
                2: {"type": "off"}}, usb=usb)
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind(("127.0.0.1", 0))
    art = r.outs[1][0]
    art.port = rx.getsockname()[1]
    r.send(0, bytes(512)); r.send(1, bytes([9]) * 512); r.send(2, bytes(512))
    assert sent == [("usb", 0)]
    pkt, _ = rx.recvfrom(1024)
    assert pkt[:8] == b"Art-Net\x00" and struct.unpack("<H", pkt[14:16])[0] == 7 and pkt[18] == 9
    assert "U2 Art-Net 127.0.0.1 #7" in r.name
    r.close()
    assert not getattr(usb, "closed", False)


def test_routes_validate():
    s = settings_mod.validate({"routes": {"0": {"type": "usb"}, "1": {"type": "sacn", "net": ""},
                                          "x": {"type": "usb"}, "2": {"type": "laser"}}})
    assert s["routes"] == {"0": {"type": "usb", "target": "", "net": 1}, "1": {"type": "sacn", "target": "", "net": 2}}


def test_routes_apply_live(server, tmp_path):  # noqa: F811
    show, base, _osc, _path = server
    show.settings_path = str(tmp_path / "settings.json")
    usb = show.output
    code, j = post(base + "/api/settings", {"routes": {"0": {"type": "usb"}, "1": {"type": "sacn"}}})
    assert code == 200 and isinstance(show.output, Router) and show.output.usb is usb
    assert "U2 sACN" in j["output"]
    post(base + "/api/settings", {"routes": {}})
    assert show.output is usb
