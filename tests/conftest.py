import io
import os
import sys
import zipfile

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import make_test_track as mk  # noqa: E402

SR = 44100


@pytest.fixture(scope="session")
def track():
    audio, parts = mk.build_track()
    return audio.astype(np.float32), parts


def groove_audio(bpm, seconds=25, amp=0.7, sr=SR):
    a = mk.groove(seconds, bpm=bpm)
    a = a / np.abs(a).max() * amp
    if sr != SR:  # simple resample by interpolation
        n = int(len(a) * sr / SR)
        a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a)
    return a.astype(np.float32)


def make_gdtf(path, xml: str):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("description.xml", xml)
    return path


GDTF_PAR = """<?xml version="1.0" encoding="UTF-8"?>
<GDTF DataVersion="1.2"><FixtureType Name="Test Par" Manufacturer="Acme" FixtureTypeID="X">
<DMXModes>
 <DMXMode Name="8ch" Geometry="Base"><DMXChannels>
  <DMXChannel Offset="1" Geometry="Base" Default="255/1"><LogicalChannel Attribute="Dimmer"><ChannelFunction Attribute="Dimmer" DMXFrom="0/1" Default="255/1"/></LogicalChannel></DMXChannel>
  <DMXChannel Offset="2" Geometry="Base"><LogicalChannel Attribute="ColorAdd_R"><ChannelFunction Attribute="ColorAdd_R" DMXFrom="0/1"/></LogicalChannel></DMXChannel>
  <DMXChannel Offset="3" Geometry="Base"><LogicalChannel Attribute="ColorAdd_G"><ChannelFunction Attribute="ColorAdd_G" DMXFrom="0/1"/></LogicalChannel></DMXChannel>
  <DMXChannel Offset="4" Geometry="Base"><LogicalChannel Attribute="ColorAdd_B"><ChannelFunction Attribute="ColorAdd_B" DMXFrom="0/1"/></LogicalChannel></DMXChannel>
  <DMXChannel Offset="5" Geometry="Base"><LogicalChannel Attribute="ColorAdd_W"><ChannelFunction Attribute="ColorAdd_W" DMXFrom="0/1"/></LogicalChannel></DMXChannel>
  <DMXChannel Offset="6" Geometry="Base"><LogicalChannel Attribute="Shutter1">
    <ChannelFunction Name="Open" Attribute="Shutter1" DMXFrom="0/1"/>
    <ChannelFunction Name="Strobe" Attribute="Shutter1Strobe" DMXFrom="16/1"/>
  </LogicalChannel></DMXChannel>
  <DMXChannel Offset="7,8" Geometry="Base"><LogicalChannel Attribute="Pan"><ChannelFunction Attribute="Pan" DMXFrom="0/2"/></LogicalChannel></DMXChannel>
 </DMXChannels></DMXMode>
 <DMXMode Name="3ch" Geometry="Base"><DMXChannels>
  <DMXChannel Offset="1" Geometry="Base"><LogicalChannel Attribute="ColorAdd_R"/></DMXChannel>
  <DMXChannel Offset="2" Geometry="Base"><LogicalChannel Attribute="ColorAdd_G"/></DMXChannel>
  <DMXChannel Offset="3" Geometry="Base"><LogicalChannel Attribute="ColorAdd_B"/></DMXChannel>
 </DMXChannels></DMXMode>
</DMXModes></FixtureType></GDTF>"""

GDTF_BAR = """<?xml version="1.0" encoding="UTF-8"?>
<GDTF DataVersion="1.2"><FixtureType Name="Pixel Bar 3" Manufacturer="Acme" FixtureTypeID="Y">
<DMXModes><DMXMode Name="10ch" Geometry="Bar"><DMXChannels>
  <DMXChannel Offset="1" Geometry="Bar"><LogicalChannel Attribute="Dimmer"/></DMXChannel>
  <DMXChannel Offset="2" Geometry="Cell1"><LogicalChannel Attribute="ColorAdd_R"/></DMXChannel>
  <DMXChannel Offset="3" Geometry="Cell1"><LogicalChannel Attribute="ColorAdd_G"/></DMXChannel>
  <DMXChannel Offset="4" Geometry="Cell1"><LogicalChannel Attribute="ColorAdd_B"/></DMXChannel>
  <DMXChannel Offset="5" Geometry="Cell2"><LogicalChannel Attribute="ColorAdd_R"/></DMXChannel>
  <DMXChannel Offset="6" Geometry="Cell2"><LogicalChannel Attribute="ColorAdd_G"/></DMXChannel>
  <DMXChannel Offset="7" Geometry="Cell2"><LogicalChannel Attribute="ColorAdd_B"/></DMXChannel>
  <DMXChannel Offset="8" Geometry="Cell3"><LogicalChannel Attribute="ColorAdd_R"/></DMXChannel>
  <DMXChannel Offset="9" Geometry="Cell3"><LogicalChannel Attribute="ColorAdd_G"/></DMXChannel>
  <DMXChannel Offset="10" Geometry="Cell3"><LogicalChannel Attribute="ColorAdd_B"/></DMXChannel>
  <DMXChannel Offset="" Geometry="Bar"><LogicalChannel Attribute="ColorAdd_W"/></DMXChannel>
</DMXChannels></DMXMode></DMXModes></FixtureType></GDTF>"""


@pytest.fixture
def gdtf_files(tmp_path):
    return (make_gdtf(str(tmp_path / "par.gdtf"), GDTF_PAR), make_gdtf(str(tmp_path / "bar.gdtf"), GDTF_BAR))


SNAP = dict(t=10.0, level=.5, e_short=.4, e_long=.35, high_short=.1, high_long=.1, low_short=.2,
            low_long=.2, silent_for=0, kick_present=True, since_kick=.2, bpm=124, bpm_conf=.7,
            beat=40.2, rms_db=-20, link=False)


@pytest.fixture
def snap():
    return dict(SNAP)


@pytest.fixture(autouse=True)
def _private_settings(tmp_path, monkeypatch):
    """Tests never touch the real settings.json."""
    from lightpilot import settings as settings_mod
    monkeypatch.setattr(settings_mod, "PATH", str(tmp_path / "settings.json"))
