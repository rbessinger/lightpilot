"""Turn cell looks into DMX and send them: ENTTEC DMX USB Pro, ENTTEC Open DMX, Art-Net."""
from __future__ import annotations

import glob
import os
import socket
import struct
import time

from .fixtures import COLOR_ROLES, SFX_ROLES


def rgb_to_channels(rgb, roles):
    """Convert an RGB colour to whatever emitters a fixture has (RGB, RGBA, RGBW, RGBAW...)."""
    r, g, b = rgb
    out = {}
    if "white" in roles:
        w = min(r, g, b)
        out["white"] = w
        r, g, b = r - w, g - w, b - w
    if "amber" in roles:
        # amber is roughly (1.0, 0.65, 0): pull the warm part of red+green into it
        a = max(0.0, min(r, g / 0.65)) * (1 - b)
        out["amber"] = a
        r, g = r - a, max(0.0, g - a * 0.65)
    out.update(red=r, green=g, blue=b, uv=0.0, lime=0.0, cyan=0.0)
    return out


def nearest_preset(rgb, presets):
    """Colour wheels and macros: the slot closest to the colour we want (brightness-normalised)."""
    m = max(rgb) or 1.0
    want = tuple(c / m for c in rgb)
    best, bd = presets[0][0], 9e9
    for val, col in presets:
        cm = max(col) or 1.0
        d = sum((a - b / cm) ** 2 for a, b in zip(want, col))
        if d < bd:
            best, bd = val, d
    return best


def mover_dmx(f, pan, tilt):
    """Logical pan/tilt (0..1) to what the fixture receives: limits first, then inversion."""
    pan = min(f.pan_max, max(f.pan_min, pan))
    tilt = min(f.tilt_max, max(f.tilt_min, tilt))
    if f.invert_pan:
        pan = 1.0 - pan
    if f.invert_tilt:
        tilt = 1.0 - tilt
    return pan, tilt


def rotation_value(ch, spin: float) -> int:
    """Gobo / prism rotation channel: 0 = stop, +-1 = fastest clockwise / anticlockwise."""
    p = {k: v for v, k in ch.presets}
    if abs(spin) < 0.05 or not p:
        return p.get("stop", ch.default)
    d = "cw" if spin > 0 else "ccw"
    if f"{d}_slow" not in p:
        d = "ccw" if d == "cw" else "cw"
        if f"{d}_slow" not in p:
            return p.get("stop", ch.default)
    lo, hi = p[f"{d}_slow"], p.get(f"{d}_fast", p[f"{d}_slow"])
    return max(0, min(255, int(round(lo + (hi - lo) * min(1.0, abs(spin))))))


def zoom_value(f):
    """Zoom channel value that gives the fixture's beam angle (Rig Studio), if the profile says how."""
    zr = f.profile.zoom_range
    if not zr or zr[0] == zr[1]:
        return None
    t = (f.beam - zr[0]) / (zr[1] - zr[0])
    return max(0, min(255, int(round(t * 255))))


def build_frames(fixtures, cells, looks, soft_strobe_clock: float, sfx: dict | None = None) -> dict[int, bytearray]:
    sfx = sfx or {}
    frames: dict[int, bytearray] = {}
    look_of = {(id(f), c): L for (f, c), L in zip(cells, looks)}
    for f in fixtures:
        frame = frames.setdefault(f.universe, bytearray(512))
        prof = f.profile
        roles_by_cell = {}
        for ch in prof.channels:
            roles_by_cell.setdefault(ch.cell, set()).add(ch.role)
        has_dimmer = prof.has("dimmer") or prof.has("dimmer_strobe")
        has_strobe = prof.has("strobe") or prof.has("dimmer_strobe")
        cell_vals = {}
        for cell, roles in roles_by_cell.items():
            L = look_of.get((id(f), cell)) or look_of.get((id(f), 0))
            if L is None:
                continue
            inten = L.intensity
            if L.strobe > 0 and not has_strobe:
                # software strobe for fixtures without a strobe channel
                hz = 4 + 10 * L.strobe
                inten *= 1.0 if (soft_strobe_clock * hz) % 1 < 0.35 else 0.0
            col = rgb_to_channels(L.rgb, roles)
            if not has_dimmer:
                col = {k: v * inten for k, v in col.items()}
            cell_vals[cell] = (L, inten, col)
        for i, ch in enumerate(prof.channels):
            addr = f.address - 1 + i
            if addr >= 512:
                break
            if ch.role in SFX_ROLES:
                lvl = float(sfx.get(ch.role, 0.0))
                if ch.role in ("bubbles", "sparks", "co2"):
                    frame[addr] = ch.on_value if lvl > 0 else ch.off
                elif ch.role == "fog":   # proportional output, never below the machine's "on" point
                    frame[addr] = max(ch.off + 1, min(255, int(round(lvl * ch.on_value)))) if lvl > 0 else ch.off
                else:   # haze, fan, sparks_height: proportional
                    frame[addr] = max(0, min(255, int(round(lvl * ch.on_value))))
                continue
            entry = cell_vals.get(ch.cell) or cell_vals.get(0)
            if ch.role == "zoom":
                L0 = entry[0] if entry else None
                if L0 is not None and L0.zoom is not None and prof.zoom_dir:
                    t = L0.zoom if prof.zoom_dir > 0 else 1.0 - L0.zoom
                    frame[addr] = max(0, min(255, int(round(t * 255))))
                else:
                    z = zoom_value(f)
                    frame[addr] = ch.default if z is None else z
                continue
            if entry is None:
                frame[addr] = ch.default
                continue
            L, inten, col = entry
            role = ch.role
            if role == "gobo":
                gobos = [v for v, k in ch.presets if k == "gobo"]
                shakes = [v for v, k in ch.presets if k == "shake"]
                if L.gobo >= 0 and L.gobo_shake and shakes:
                    frame[addr] = shakes[L.gobo % len(shakes)]
                else:
                    frame[addr] = gobos[L.gobo % len(gobos)] if (L.gobo >= 0 and gobos) else ch.default
                continue
            if role in ("gobo_rot", "prism_rot"):
                frame[addr] = rotation_value(ch, L.gobo_spin if role == "gobo_rot" else L.prism_spin)
                continue
            if role == "focus":
                frame[addr] = ch.default if L.focus is None else max(0, min(255, int(round(L.focus * 255))))
                continue
            if role == "prism":
                frame[addr] = ch.on_value if L.prism else ch.off
                continue
            if role in COLOR_ROLES:
                v = col.get(role, 0.0)
            elif role == "dimmer":
                v = inten
            elif role == "strobe":
                if L.strobe > 0:
                    lo, hi = ch.strobe_range
                    frame[addr] = int(lo + (hi - lo) * L.strobe)
                else:
                    frame[addr] = ch.off
                continue
            elif role == "dimmer_strobe":
                if L.strobe > 0:
                    lo, hi = ch.strobe_range
                    frame[addr] = int(lo + (hi - lo) * L.strobe)
                elif inten >= 0.999:
                    frame[addr] = ch.open_value
                else:
                    lo, hi = ch.dim_range
                    frame[addr] = int(lo + (hi - lo) * inten)
                continue
            elif role in ("pan", "tilt", "pan_fine", "tilt_fine"):
                pan, tilt = mover_dmx(f, L.pan, L.tilt)
                v = pan if role.startswith("pan") else tilt
                if role.endswith("_fine"):    # 16-bit movement: the remainder below one coarse step
                    frame[addr] = max(0, min(255, int(round((v * 255 - int(v * 255)) * 255))))
                    continue
                frame[addr] = max(0, min(255, int(v * 255)))
                continue
            elif role == "color_wheel":
                frame[addr] = nearest_preset(L.rgb, ch.presets) if ch.presets else ch.default
                continue
            elif role.endswith("_fine"):
                frame[addr] = 0
                continue
            else:
                frame[addr] = ch.default
                continue
            frame[addr] = max(0, min(255, int(round(v * 255))))
    return frames


# ---------------------------------------------------------------- outputs
class NullOutput:
    name = "simulator"

    def send(self, universe: int, data: bytes):
        pass

    def close(self):
        pass


class EnttecPro:
    """ENTTEC DMX USB Pro (and compatibles such as DMXking ultraDMX Micro)."""
    name = "ENTTEC DMX USB Pro"

    def __init__(self, port: str | None = None):
        import serial
        port = port or find_usb_serial()
        if not port:
            raise RuntimeError("No USB DMX interface found")
        self.port = port
        self.ser = serial.Serial(port, 57600, timeout=0.1)

    def reopen(self):
        """Called after a USB error (cable bumped, interface replugged)."""
        import serial
        try:
            self.ser.close()
        except Exception:
            pass
        port = find_usb_serial() or self.port
        self.ser = serial.Serial(port, 57600, timeout=0.1)
        self.port = port

    def send(self, universe: int, data: bytes):
        if universe != 0:
            return
        payload = b"\x00" + bytes(data[:512])
        n = len(payload)
        self.ser.write(bytes([0x7E, 6, n & 0xFF, n >> 8]) + payload + b"\xE7")

    def close(self):
        self.ser.close()


class OpenDMX:
    """ENTTEC Open DMX USB and FTDI clones (ProX X-DMX2USB and similar): no onboard processor,
    so the computer generates the DMX break and data itself."""
    name = "Open DMX USB (FTDI)"

    def __init__(self, port: str | None = None, ser=None):
        import serial
        if ser is None:
            port = port or find_usb_serial()
            if not port:
                raise RuntimeError("No USB DMX interface found")
            ser = serial.Serial(port, 250000, bytesize=8, stopbits=2, parity="N", write_timeout=1)
        self.port = port
        self.ser = ser

    def reopen(self):
        import serial
        try:
            self.ser.close()
        except Exception:
            pass
        port = find_usb_serial() or self.port
        self.ser = serial.Serial(port, 250000, bytesize=8, stopbits=2, parity="N", write_timeout=1)
        self.port = port

    def send(self, universe: int, data: bytes):
        if universe != 0:
            return
        # break (>= 88 us) + mark after break (>= 8 us), then start code + 512 slots
        self.ser.break_condition = True
        time.sleep(0.0002)
        self.ser.break_condition = False
        time.sleep(0.00002)
        self.ser.write(b"\x00" + bytes(data[:512]).ljust(512, b"\x00"))
        # wait until the frame has left the chip, or the next break would cut it short
        self.ser.flush()

    def close(self):
        self.ser.close()


def detect_usb_interface(port: str | None = None):
    """Tell an ENTTEC USB Pro style interface (answers a parameter request) from an
    Open DMX style one (no processor, never answers)."""
    import serial
    port = port or find_usb_serial()
    if not port:
        raise RuntimeError("No USB DMX interface found (plug it in, then start LightPilot)")
    ser = serial.Serial(port, 57600, timeout=0.25)
    try:
        ser.reset_input_buffer()
        ser.write(bytes([0x7E, 3, 2, 0, 0, 0, 0xE7]))     # label 3: get widget parameters
        reply = ser.read(5)
    finally:
        ser.close()
    if reply[:1] == b"\x7e" and len(reply) >= 2 and reply[1] == 3:
        return EnttecPro(port)
    hint = next((h for h in list_usb_serial() if h["port"] == port), None)
    if hint and hint["pro_hint"]:
        return EnttecPro(port)        # Eurolite PRO style: Pro protocol, but doesn't answer the parameter request
    return OpenDMX(port)


class ArtNet:
    """Art-Net 4 ArtDMX to a node (unicast) or the local broadcast address."""
    name = "Art-Net"

    def __init__(self, target: str = "2.255.255.255", universe_offset: int = 0, port: int = 6454):
        self.target = target
        self.port = port
        self.offset = universe_offset
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.seq = 0

    def send(self, universe: int, data: bytes):
        self.seq = (self.seq % 255) + 1
        u = universe + self.offset
        pkt = (b"Art-Net\x00" + struct.pack("<H", 0x5000) + struct.pack(">H", 14)
               + bytes([self.seq, 0]) + struct.pack("<H", u) + struct.pack(">H", 512)
               + bytes(data[:512]).ljust(512, b"\x00"))
        try:
            self.sock.sendto(pkt, (self.target, self.port))
        except OSError:
            pass

    def close(self):
        self.sock.close()


class SACN:
    """sACN / E1.31 (streaming ACN) to multicast (239.255.x.y) or a unicast node. Universes are 1-based on the wire."""
    name = "sACN"

    def __init__(self, target: str | None = None, universe_offset: int = 1, port: int = 5568, priority: int = 100):
        import uuid
        self.target, self.port, self.offset, self.priority = target, port, universe_offset, priority
        self.cid = uuid.uuid4().bytes
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 8)
        self.seq = {}

    def packet(self, universe: int, data: bytes) -> bytes:
        u = universe + self.offset
        seq = self.seq[u] = (self.seq.get(u, 0) + 1) % 256
        dmx = bytes([0]) + bytes(data[:512]).ljust(512, b"\x00")            # start code + 512 slots
        dmp = (struct.pack(">H", 0x7000 | (10 + len(dmx))) + bytes([0x02, 0xA1]) + struct.pack(">HHH", 0, 1, len(dmx))
               + dmx)
        name = b"LightPilot".ljust(64, b"\x00")
        framing = (struct.pack(">H", 0x7000 | (77 + len(dmp))) + struct.pack(">I", 0x00000002) + name
                   + bytes([self.priority]) + struct.pack(">H", 0) + bytes([seq, 0]) + struct.pack(">H", u) + dmp)
        root = (struct.pack(">HH", 0x0010, 0x0000) + b"ASC-E1.17\x00\x00\x00"
                + struct.pack(">H", 0x7000 | (22 + len(framing))) + struct.pack(">I", 0x00000004) + self.cid + framing)
        return root

    def dest(self, universe: int) -> str:
        u = universe + self.offset
        return self.target or f"239.255.{(u >> 8) & 0xFF}.{u & 0xFF}"

    def send(self, universe: int, data: bytes):
        try:
            self.sock.sendto(self.packet(universe, data), (self.dest(universe), self.port))
        except OSError:
            pass

    def close(self):
        self.sock.close()


class Router:
    """Sends each universe to its own output (USB interface, Art-Net node, sACN), from Settings.
    routes: {universe (0-based): {"type": "usb"|"artnet"|"sacn"|"off", "target": ip, "net": network universe}}"""

    def __init__(self, routes: dict, usb=None):
        self.routes, self.outs, self.usb = {}, {}, usb
        for u, r in routes.items():
            u = int(u)
            t = r.get("type", "usb")
            if t == "usb":
                self.outs[u] = (usb or NullOutput(), 0)
            elif t == "artnet":
                o = ArtNet(r.get("target") or "2.255.255.255", universe_offset=0)
                self.outs[u] = (o, int(r.get("net", u)))
            elif t == "sacn":
                o = SACN(r.get("target") or None, universe_offset=0)
                self.outs[u] = (o, int(r.get("net", u + 1)))
            self.routes[u] = r
        self.name = ", ".join(f"U{u + 1} {self._label(u)}" for u in sorted(self.outs)) or "no outputs"

    def _label(self, u):
        o, net = self.outs[u]
        if isinstance(o, ArtNet):
            return f"Art-Net {o.target} #{net}"
        if isinstance(o, SACN):
            return f"sACN #{net}" + (f" {o.target}" if o.target else "")
        return getattr(o, "name", "USB")

    def send(self, universe: int, data: bytes):
        hit = self.outs.get(universe)
        if hit is None:
            return
        o, net = hit
        o.send(net if not isinstance(o, (NullOutput, EnttecPro, OpenDMX, UDMX)) else 0, data)

    def reopen(self):
        if self.usb is not None and hasattr(self.usb, "reopen"):
            self.usb.reopen()

    def close(self):
        """Closes the network senders. The USB interface stays open (it belongs to the Show)."""
        seen = {id(self.usb)}
        for o, _n in self.outs.values():
            if id(o) not in seen:
                seen.add(id(o))
                try:
                    o.close()
                except Exception:
                    pass


# USB IDs of serial-type DMX interfaces. Anything FTDI (0403) is a likely candidate too.
PRO_IDS = {(0x04D8, 0xFA63)}          # Eurolite USB-DMX512 PRO (newer, CDC): speaks the ENTTEC Pro protocol
DMX_WORDS = ("dmx", "enttec", "dmxking", "ultradmx", "eurolite", "widget", "ft232", "usb serial", "usb <-> serial",
             "uart", "rs485", "rs-485")
SKIP_WORDS = ("bluetooth", "debug", "wlan", "modem-", "iphone", "airpods")


def list_usb_serial() -> list[dict]:
    """Serial ports that look like a DMX interface, best guess first. Works on macOS, Windows (COM ports) and Linux."""
    found = []
    try:
        from serial.tools import list_ports
        for p in list_ports.comports():
            text = " ".join(str(x or "") for x in (p.description, p.manufacturer, p.product, p.interface)).lower()
            if any(w in text for w in SKIP_WORDS):
                continue
            score = 0
            if p.vid == 0x0403:
                score += 5                                    # FTDI: ENTTEC, DMXking, Eurolite, most clones
            if (p.vid, p.pid) in PRO_IDS:
                score += 6
            if any(w in text for w in DMX_WORDS):
                score += 3
            if p.vid is None and score == 0:
                continue                                      # built-in ports with no USB IDs
            dev = p.device
            if dev.startswith("/dev/tty.") and dev.replace("/dev/tty.", "/dev/cu.") != dev:
                dev = dev.replace("/dev/tty.", "/dev/cu.")     # macOS: the cu. node doesn't wait for carrier
            found.append({"port": dev, "score": score, "name": (p.description or p.product or dev),
                          "vid": p.vid, "pid": p.pid, "pro_hint": (p.vid, p.pid) in PRO_IDS or "eurolite" in text})
    except Exception:
        pass
    if not found:
        for pat in ("/dev/cu.usbserial*", "/dev/ttyUSB*", "/dev/cu.usbmodem*", "/dev/ttyACM*"):
            for h in sorted(glob.glob(pat)):
                found.append({"port": h, "score": 1, "name": os.path.basename(h), "vid": None, "pid": None,
                              "pro_hint": False})
    uniq = {}
    for f in found:
        if f["port"] not in uniq or f["score"] > uniq[f["port"]]["score"]:
            uniq[f["port"]] = f
    return sorted(uniq.values(), key=lambda f: (-f["score"], f["port"]))


def find_usb_serial() -> str | None:
    hits = list_usb_serial()
    return hits[0]["port"] if hits else None


class UDMX:
    """Anyma uDMX and its many low-cost clones (USB ID 16c0:05dc). Not a serial port: it takes
    USB control transfers, so it needs pyusb plus a libusb library (libusb-package ships one)."""
    name = "uDMX"
    VID, PID = 0x16C0, 0x05DC

    def __init__(self):
        self.dev = self._open()
        self.last = None

    @classmethod
    def _backend(cls):
        try:
            import libusb_package
            return libusb_package.get_libusb1_backend()
        except Exception:
            return None

    @classmethod
    def present(cls) -> bool:
        try:
            import usb.core
            return usb.core.find(idVendor=cls.VID, idProduct=cls.PID, backend=cls._backend()) is not None
        except Exception:
            return False

    def _open(self):
        try:
            import usb.core
        except ImportError as e:
            raise RuntimeError("uDMX needs pyusb: pip install pyusb libusb-package") from e
        dev = usb.core.find(idVendor=self.VID, idProduct=self.PID, backend=self._backend())
        if dev is None:
            raise RuntimeError("No uDMX interface found")
        return dev

    def reopen(self):
        self.dev = self._open()

    def send(self, universe: int, data: bytes):
        if universe != 0:
            return
        frame = bytes(data[:512]).ljust(512, b"\x00")
        # request 2 = set channel range: wValue = number of channels, wIndex = first channel
        self.dev.ctrl_transfer(0x40, 2, 512, 0, frame, 1000)

    def close(self):
        try:
            import usb.util
            usb.util.dispose_resources(self.dev)
        except Exception:
            pass


def make_output(kind: str, **kw):
    kind = (kind or "sim").lower()
    if kind in ("udmx", "anyma"):
        return UDMX()
    if kind == "usb":
        if not kw.get("port") and not find_usb_serial() and UDMX.present():
            return UDMX()
        return detect_usb_interface(kw.get("port"))
    if kind == "auto":
        # use the USB interface if one is plugged in, otherwise preview mode (no lights)
        if kw.get("port") or find_usb_serial():
            return detect_usb_interface(kw.get("port"))
        if UDMX.present():
            return UDMX()
        return NullOutput()
    if kind in ("enttec", "pro", "usbpro"):
        return EnttecPro(kw.get("port"))
    if kind in ("opendmx", "open"):
        return OpenDMX(kw.get("port"))
    if kind == "artnet":
        return ArtNet(kw.get("target", "2.255.255.255"))
    return NullOutput()
