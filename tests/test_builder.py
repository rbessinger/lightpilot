"""Custom fixture builder: reading a manual's DMX chart and saving a profile LightPilot can patch."""
import json
import os

import pytest

from lightpilot import builder
from lightpilot.fixtures import load_profile, scan_library
from test_server import server, post  # noqa: F401

MANUAL = """DMX Channel Chart (11CH)
CH1  Pan 0-255
CH2  Pan fine
CH3  Tilt
CH4: Tilt Fine
CH5 - Pan/Tilt speed
CH6 Color wheel
CH7 Gobo
CH8 Strobe 0-10 off, 11-255 slow to fast
CH9 Master dimmer
CH10 Auto / sound mode
CH11 Reset"""


def test_reads_a_manual_chart():
    rows = builder.parse_channel_list(MANUAL)
    assert [r["role"] for r in rows] == ["pan", "pan_fine", "tilt", "tilt_fine", "other", "other", "other",
                                         "strobe", "dimmer", "other", "other"]
    assert rows[7]["label"] == "Strobe"


def test_plain_list_and_gaps():
    assert [r["role"] for r in builder.parse_channel_list("Red\nGreen\nBlue\nWhite")] == ["red", "green", "blue", "white"]
    rows = builder.parse_channel_list("1 Dimmer\n3 Strobe")
    assert [r["role"] for r in rows] == ["dimmer", "other", "strobe"], "missing ch2 keeps the footprint right"


def test_saved_profile_loads_with_pixels(tmp_path):
    chans = [{"role": r} for r in ["dimmer", "red", "green", "blue", "red", "green", "blue", "strobe"]]
    path = builder.save_profile({"manufacturer": "Acme", "name": "Bar 2", "kind": "bar", "channels": chans},
                                str(tmp_path))
    pr = load_profile(path)
    assert pr.kind == "bar" and pr.cells == 2 and pr.footprint == 8 and pr.manufacturer == "Acme"
    with pytest.raises(ValueError):
        builder.build_profile({"name": "", "channels": chans})


def test_builder_api_adds_to_library(server):  # noqa: F811
    show, base, _osc, _path = server
    from lightpilot import app
    old = app.PROFILES
    try:
        code, j = post(base + "/api/profile/parse", {"text": "1 Fog output\n2 Fan"})
        assert code == 200 and [c["role"] for c in j["channels"]] == ["fog", "fan"]
        code, j = post(base + "/api/profile/save", {"manufacturer": "Test", "name": "Fogger Z", "kind": "sfx",
                                                     "channels": j["channels"]})
        assert code == 200 and j["path"].startswith("custom")
        lib = scan_library(app.PROFILES)
        item = next(x for x in lib if x["path"] == j["path"])
        assert item["kind"] == "sfx" and item["modes"][0]["sfx"] == ["fan", "fog"]
    finally:
        full = os.path.join(old, j["path"])
        if os.path.exists(full):
            os.remove(full)


def test_co2_channel_is_recognised():
    from lightpilot.builder import guess_role
    assert guess_role("CH1 CO2 jet") == "co2" and guess_role("Cryo blast") == "co2"
