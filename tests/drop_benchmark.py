"""How early or late the lights hit the drop, reactive vs predicted.

    python tests/drop_benchmark.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import drop_tracks  # noqa: E402
from lightpilot.audio import Analyzer  # noqa: E402
from lightpilot.engine import Engine  # noqa: E402
from lightpilot.fixtures import load_patch  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = drop_tracks.SR


def run(audio, predict, fps=40):
    fx = load_patch(os.path.join(ROOT, "shows", "tetra12_x4.json"))
    e = Engine(fx, "club")
    e.predict_drops = predict
    an = Analyzer(SR)
    step = SR // fps
    drops, prev = [], None
    for i in range(0, len(audio), step):
        an.feed(audio[i:i + step])
        snap = an.snapshot()
        e.render(snap)
        if e.section == "drop" and prev != "drop":
            drops.append(snap["t"])
        prev = e.section
    return drops


def score(found, truth, window=(-2.0, 4.0)):
    errs, used = [], set()
    for t in truth:
        hits = [f for f in found if window[0] <= f - t <= window[1] and f not in used]
        if hits:
            used.add(hits[0])
            errs.append(hits[0] - t)
        else:
            errs.append(None)
    false = [f for f in found if f not in used]
    return errs, false


def benchmark(bpms=(124, 128, 140), predict=True):
    rows = []
    for name, layout in drop_tracks.LAYOUTS.items():
        for bpm in bpms:
            audio, truth = drop_tracks.make(layout, bpm)
            errs, false = score(run(audio, predict), truth)
            rows.append((name, bpm, errs, false))
    return rows


def summary(rows):
    errs = [e for _n, _b, es, _f in rows for e in es]
    hit = [e for e in errs if e is not None]
    return {"drops": len(errs), "found": len(hit), "false": sum(len(f) for *_, f in rows),
            "median_ms": round(1000 * float(np.median(hit))) if hit else None,
            "worst_ms": round(1000 * max(hit, key=abs)) if hit else None,
            "on_time": sum(1 for e in hit if abs(e) <= 0.06)}


if __name__ == "__main__":
    for mode in (False, True):
        rows = benchmark(predict=mode)
        print(("PREDICTED" if mode else "REACTIVE (today)").ljust(18), summary(rows))
        for name, bpm, errs, false in rows:
            print(f"   {name:28s} {bpm:3d} BPM  " + "  ".join("miss" if e is None else f"{e * 1000:+5.0f} ms" for e in errs)
                  + (f"   false drops at {[round(f, 1) for f in false]}" if false else ""))
