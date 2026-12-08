import os
import socket
import struct

import pytest

from conftest import ROOT
from lightpilot.engine import CellLook
from lightpilot.fixtures import fixtures_from_dict
from lightpilot import output
from lightpilot.output import build_frames, rgb_to_channels

SHOWS = os.path.join(ROOT, "shows")


def rig(*entries):
    return fixtures_from_dict({"fixtures": list(entries)}, SHOWS)


def frame_for(fixtures, looks, sfx=None, clock=0.0):
    cells = [(f, c) for f in fixtures for c in range(f.profile.cells)
             if f.profile.is_light or f.profile.is_mover]
    return build_frames(fixtures, cells, looks, clock, sfx)


def test_rgba_conversion():
    assert rgb_to_channels((1, 0, 0), {"red", "green", "blue", "amber"})["red"] == 1
    orange = rgb_to_channels((1, .65, 0), {"red", "green", "blue", "amber"})
    assert orange["amber"] == pytest.approx(1) and orange["red"] == pytest.approx(0, abs=1e-6)
    w = rgb_to_channels((1, 1, 1), {"red", "green", "blue", "white"})
    assert w["white"] == 1 and w["red"] == 0


def test_tetra_6ch_values():
    fx = rig({"name": "T", "profile": "../profiles/venue_tetra12_6ch.json", "address": 10})
    f = frame_for(fx, [CellLook(rgb=(1, 0, 0), intensity=0.5)])[0]
    assert list(f[9:15]) == [255, 0, 0, 0, 128, 0]          # colour full, dimmer carries intensity
    assert sum(f[:9]) == 0 and sum(f[15:]) == 0              # nothing outside the footprint
    f = frame_for(fx, [CellLook(rgb=(1, 1, 1), intensity=1, strobe=1.0)])[0]
    assert f[14] == 255                                      # strobe channel at fastest


def test_tetra_4ch_scales_colour_by_intensity():
    fx = rig({"name": "T", "profile": "../profiles/venue_tetra12_4ch.json", "address": 1})
    f = frame_for(fx, [CellLook(rgb=(0, 0, 1), intensity=0.5)])[0]
    assert f[2] == 128 and f[0] == 0


def test_tetra_5ch_dimmer_strobe_channel():
    fx = rig({"name": "T", "profile": "../profiles/venue_tetra12_5ch.json", "address": 1})
    assert frame_for(fx, [CellLook(rgb=(1, 0, 0), intensity=0.5)])[0][4] == 63
    assert frame_for(fx, [CellLook(rgb=(1, 0, 0), intensity=1.0)])[0][4] == 255
    v = frame_for(fx, [CellLook(rgb=(1, 0, 0), intensity=1.0, strobe=0.5)])[0][4]
    assert 128 <= v <= 227


def test_software_strobe_for_fixture_without_strobe_channel():
    fx = rig({"name": "T", "profile": "../profiles/venue_tetra12_4ch.json", "address": 1})
    vals = {frame_for(fx, [CellLook(rgb=(1, 0, 0), intensity=1, strobe=1)], clock=t / 100)[0][0] for t in range(100)}
    assert vals == {0, 255}


def test_sfx_channels():
    fx = rig({"name": "F", "profile": "../profiles/generic_fog_1ch.json", "address": 1},
             {"name": "H", "profile": "../profiles/generic_hazer_2ch.json", "address": 2},
             {"name": "S", "profile": "../profiles/generic_cold_spark_2ch.json", "address": 4})
    f = frame_for(fx, [], {"fog": 0, "haze": 0, "sparks": 0, "sparks_height": 0.5})[0]
    assert list(f[:5]) == [0, 0, 0, 128, 0]
    f = frame_for(fx, [], {"fog": 1, "haze": .5, "fan": .5, "sparks": 1, "sparks_height": 1})[0]
    assert list(f[:5]) == [255, 128, 128, 255, 255]


def test_no_sfx_dict_means_everything_safe():
    fx = rig({"name": "S", "profile": "../profiles/generic_cold_spark_2ch.json", "address": 1})
    assert list(frame_for(fx, [], None)[0][:2]) == [0, 0]


def test_values_always_in_range():
    fx = rig({"name": "T", "profile": "../profiles/venue_tetra12_6ch.json", "address": 1})
    for look in (CellLook(rgb=(2, -1, 5), intensity=3), CellLook(rgb=(0, 0, 0), intensity=-1)):
        f = frame_for(fx, [look])[0]
        assert all(0 <= v <= 255 for v in f)


def test_enttec_pro_packet(monkeypatch):
    class FakeSer:
        def __init__(self, *a, **k): self.buf = b""
        def write(self, b): self.buf += b
        def close(self): pass
    import serial
    monkeypatch.setattr(serial, "Serial", FakeSer)
    e = output.EnttecPro(port="/dev/fake")
    e.send(0, bytes(range(1, 25)) + bytes(488))
    b = e.ser.buf
    assert len(b) == 518 and b[0] == 0x7E and b[1] == 6 and (b[2] | b[3] << 8) == 513
    assert b[4] == 0 and b[5] == 1 and b[-1] == 0xE7
    e.send(1, bytes(512))                     # second universe is not sent over USB
    assert len(e.ser.buf) == 518


def test_enttec_without_interface_gives_clear_error(monkeypatch):
    monkeypatch.setattr(output, "find_usb_serial", lambda: None)
    with pytest.raises(RuntimeError, match="No USB DMX interface"):
        output.EnttecPro()


def test_artnet_packet():
    r = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    r.bind(("127.0.0.1", 0))
    r.settimeout(2)
    a = output.ArtNet("127.0.0.1", port=r.getsockname()[1])
    a.send(3, bytes([255, 10, 20]) + bytes(509))
    p = r.recv(1000)
    assert p[:8] == b"Art-Net\x00" and len(p) == 530
    assert struct.unpack("<H", p[8:10])[0] == 0x5000
    assert struct.unpack("<H", p[14:16])[0] == 3
    assert struct.unpack(">H", p[16:18])[0] == 512
    assert list(p[18:21]) == [255, 10, 20]


class RecordingSerial:
    def __init__(self, replies=b""):
        self.events, self.replies = [], replies
        self._brk = False

    @property
    def break_condition(self):
        return self._brk

    @break_condition.setter
    def break_condition(self, v):
        self._brk = v
        self.events.append(("break", v))

    def write(self, b): self.events.append(("write", len(b), b[:3]))
    def flush(self): self.events.append(("flush",))
    def read(self, n): return self.replies[:n]
    def reset_input_buffer(self): pass
    def close(self): self.events.append(("close",))


def test_open_dmx_frame_order():
    ser = RecordingSerial()
    o = output.OpenDMX(ser=ser)
    o.send(0, bytes([10, 20, 30]))
    assert [e[0] for e in ser.events] == ["break", "break", "write", "flush"]
    assert ser.events[0] == ("break", True) and ser.events[1] == ("break", False)
    assert ser.events[2] == ("write", 513, b"\x00\x0a\x14")   # start code + full 512 slots


def test_usb_autodetect(monkeypatch):
    import serial
    made = []

    def fake_serial(port, baud, **kw):
        s = RecordingSerial(replies=fake_serial.reply)
        made.append((baud, s))
        return s
    monkeypatch.setattr(serial, "Serial", fake_serial)
    monkeypatch.setattr(output, "find_usb_serial", lambda: "/dev/cu.usbserial-TEST")
    fake_serial.reply = bytes([0x7E, 3, 5, 0, 1])
    assert isinstance(output.make_output("usb"), output.EnttecPro)
    fake_serial.reply = b""
    assert isinstance(output.make_output("usb"), output.OpenDMX)
    assert made[-1][0] == 250000
    monkeypatch.setattr(output, "find_usb_serial", lambda: None)
    with pytest.raises(RuntimeError, match="plug it in"):
        output.make_output("usb")
