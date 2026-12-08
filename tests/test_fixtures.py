import glob
import json
import os

import pytest

from conftest import ROOT
from lightpilot.fixtures import (fixtures_from_dict, list_gdtf_modes, load_gdtf_profile, load_patch,
                                 load_profile, scan_library)

PROFILES = os.path.join(ROOT, "profiles")
SHOWS = os.path.join(ROOT, "shows")


@pytest.mark.parametrize("path", sorted(glob.glob(os.path.join(PROFILES, "*.json"))))
def test_every_bundled_profile_loads(path):
    p = load_profile(path)
    assert p.footprint > 0
    assert all(c.role for c in p.channels)


@pytest.mark.parametrize("path", sorted(glob.glob(os.path.join(SHOWS, "*.json"))))
def test_every_bundled_show_loads(path):
    fx = load_patch(path)
    assert fx
    doc = json.load(open(path))
    names = {f.name for f in fx}
    for cue in doc.get("scenes", []):
        for n in list(cue.get("looks", {})) + list(cue.get("positions", {})):
            assert n in names, f"cue {cue['name']} references unknown fixture {n}"
    for pos in doc.get("positions", []):
        for n in pos["pan_tilt"]:
            assert n in names


def test_tetra_6ch_channel_map():
    p = load_profile(os.path.join(PROFILES, "venue_tetra12_6ch.json"))
    assert [c.role for c in p.channels] == ["red", "green", "blue", "amber", "dimmer", "strobe"]
    assert p.is_light and not p.is_mover and p.cells == 1


def _doc(*fixtures):
    return {"fixtures": [dict(f) for f in fixtures]}


TETRA = {"profile": "../profiles/venue_tetra12_6ch.json", "universe": 0}


def test_patch_rejects_overlap():
    with pytest.raises(ValueError, match="overlaps"):
        fixtures_from_dict(_doc({**TETRA, "name": "A", "address": 1}, {**TETRA, "name": "B", "address": 6}), SHOWS)


def test_patch_allows_adjacent_and_other_universe():
    fx = fixtures_from_dict(_doc({**TETRA, "name": "A", "address": 1}, {**TETRA, "name": "B", "address": 7},
                                 {**TETRA, "name": "C", "address": 1, "universe": 1}), SHOWS)
    assert len(fx) == 3


def test_patch_rejects_past_512_and_zero_and_dupes():
    with pytest.raises(ValueError, match="512"):
        fixtures_from_dict(_doc({**TETRA, "name": "A", "address": 508}), SHOWS)
    with pytest.raises(ValueError, match="1 or higher"):
        fixtures_from_dict(_doc({**TETRA, "name": "A", "address": 0}), SHOWS)
    with pytest.raises(ValueError, match="unique"):
        fixtures_from_dict(_doc({**TETRA, "name": "A", "address": 1}, {**TETRA, "name": "A", "address": 20}), SHOWS)


def test_patch_last_valid_address():
    fx = fixtures_from_dict(_doc({**TETRA, "name": "A", "address": 507}), SHOWS)
    assert fx[0].address == 507


def test_missing_profile_is_a_clear_error():
    with pytest.raises(FileNotFoundError):
        fixtures_from_dict(_doc({"profile": "../profiles/nope.json", "name": "A", "address": 1}), SHOWS)


def test_gdtf_par_modes_roles_strobe_and_16bit(gdtf_files):
    par, _ = gdtf_files
    assert list_gdtf_modes(par) == ["8ch", "3ch"]
    p = load_gdtf_profile(par, "8ch")
    assert p.manufacturer == "Acme" and p.name == "Test Par"
    assert [c.role for c in p.channels] == ["dimmer", "red", "green", "blue", "white", "strobe", "pan", "pan_fine"]
    strobe = p.channels[5]
    assert strobe.off == 0 and strobe.strobe_range[0] == 16
    assert p.channels[7].fine_of == 6
    assert p.is_mover
    assert load_gdtf_profile(par, "3ch").footprint == 3
    with pytest.raises(ValueError):
        load_gdtf_profile(par, "99ch")


def test_gdtf_multicell_bar_and_virtual_channel(gdtf_files):
    _, bar = gdtf_files
    p = load_gdtf_profile(bar)
    assert p.footprint == 10          # the virtual channel (no offset) takes no DMX
    assert p.cells == 3
    assert [c.cell for c in p.channels if c.role == "red"] == [0, 1, 2]


def test_real_gdtf_files_if_available():
    files = glob.glob("/tmp/bdmx/assets/profiles/*.gdtf")
    if not files:
        pytest.skip("no sample GDTF files on this machine")
    ok = 0
    for f in files:
        for m in list_gdtf_modes(f):
            load_gdtf_profile(f, m)
            ok += 1
    assert ok > 5


def test_ofl_profile(tmp_path):
    d = {"name": "OFL Par", "manufacturerKey": "acme",
         "availableChannels": {"Dimmer": {"capability": {"type": "Intensity"}},
                               "Red": {"capability": {"type": "ColorIntensity", "color": "Red"}},
                               "Strobe": {"capabilities": [{"type": "ShutterStrobe"}]}},
         "modes": [{"name": "3ch", "channels": ["Dimmer", "Red", "Strobe"]}]}
    path = tmp_path / "ofl.json"
    path.write_text(json.dumps(d))
    p = load_profile(str(path))
    assert [c.role for c in p.channels] == ["dimmer", "red", "strobe"]


def test_library_scan_has_no_errors(gdtf_files, tmp_path):
    items = scan_library(PROFILES)
    assert not [i for i in items if "error" in i]
    items = scan_library(str(tmp_path))     # the synthetic GDTFs
    assert {i["name"] for i in items} == {"Test Par", "Pixel Bar 3"}


def test_library_scan_reports_broken_file(tmp_path):
    (tmp_path / "broken.gdtf").write_text("not a zip")
    items = scan_library(str(tmp_path))
    assert items and "error" in items[0]


def test_library_says_what_each_profile_is():
    from lightpilot.fixtures import scan_library
    lib = {x["path"]: x for x in scan_library(os.path.join(ROOT, "profiles"))}
    fog = lib["generic_fog_1ch.json"]["modes"][0]
    assert fog["light"] is False and fog["mover"] is False and fog["sfx"] == ["fog"]
    tetra = lib["venue_tetra12_6ch.json"]["modes"][0]
    assert tetra["light"] is True and tetra["sfx"] == []
