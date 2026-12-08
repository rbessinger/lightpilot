"""Run the full pipeline offline on a WAV and print what the engine decides each second."""
import sys, wave
import numpy as np
sys.path.insert(0, ".")
from lightpilot.audio import Analyzer
from lightpilot.engine import Engine
from lightpilot.fixtures import load_patch
from lightpilot.output import build_frames

fx = load_patch(sys.argv[2] if len(sys.argv) > 2 else "shows/tetra12_x4.json")
with wave.open(sys.argv[1]) as w:
    sr = w.getframerate(); data = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
an = Analyzer(sr); eng = Engine(fx, "club")
step = int(sr / 40)  # 40 renders per second
last_sec = -1; sections = []
for i in range(0, len(data), step):
    an.feed(data[i:i + step])
    snap = an.snapshot(); looks = eng.render(snap)
    frames = build_frames(fx, eng.cells, looks, i / sr)
    sec = int(i / sr)
    if sec != last_sec:
        last_sec = sec
        f0 = list(frames[0][:24])
        print(f"{sec:3d}s {eng.section:9s} {eng.effect:10s} bpm={snap['bpm']:6.1f} conf={snap['bpm_conf']:.2f} kick={int(snap['kick_present'])} lvl={snap['e_short']:.2f}/{snap['e_long']:.2f} dmx={f0[:6]}")
print("history:", eng.history)
