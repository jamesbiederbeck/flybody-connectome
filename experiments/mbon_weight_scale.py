"""Scaling MBON self-reinforcement: is the latch's ~230 Hz state a ramp or a switch?

`findings/09-the-latch-is-the-mushroom-body.md` (connectome-lab) identified
that 98.2% of MBON cells' own outgoing weight is recurrent self-reinforcement
back into `cb_intrinsic`. This scales only those edges -- the ones whose
*source* is an MBON cell -- and leaves every other edge in the graph
untouched, then drives the two `sensilla appressum` body IDs and reads off
steady-state firing.

Prior run (5 hand-picked points: 1.0, 0.5, 0.25, 0.1, 0.0) found the network
does not ramp down smoothly with scale -- it is bistable. 1.0, 0.25, and 0.1
all land in the same ~230 Hz ignited state; 0.5 and 0.0 both collapse to near
silence. That result does not depend on the specific 5 points chosen, so the
sweep here is a `range()`, not a fixed list -- pass different start/stop/step
to sample it more finely, e.g. `--range-step 5` to check the 0.0-0.5 gap
where the flip must sit.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SETTLE_MS = 500.0
STIM_MS = 500.0
POST_MS = 400.0
READ_MS = 100.0
STIM_MV = 30.0
SAPP_IDS = (101048, 136883)


def _idx_of(brain, body_id):
    return int(np.flatnonzero(brain.ids.astype(str) == str(body_id))[0])


def _run_one(dataset, scale):
    from connectome_sim.native import NativeBrain
    from connectome_sim.physiology.common import annotations

    brain = NativeBrain(str(ROOT / "outputs/connectome_sim" / dataset / "graph.npz"))
    ann = annotations(brain.ids)
    mbon_mask = (ann["class"] == "MBON").to_numpy()
    kc_mask = (ann["class"] == "Kenyon_Cell").to_numpy()
    cb_mask = (ann.superclass == "cb_intrinsic").to_numpy()
    mbon_idx = np.flatnonzero(mbon_mask)

    n_edges_scaled = 0
    for i in mbon_idx:
        lo, hi = brain.ptr[i], brain.ptr[i + 1]
        brain.weight[lo:hi] *= scale
        n_edges_scaled += hi - lo

    sapp_idx = [_idx_of(brain, b) for b in SAPP_IDS]
    dark = np.zeros(len(brain.retina), dtype=np.float32)

    def dark_step(duration_ms, stimulation=None):
        return brain.step(dark, duration_ms, stimulation=stimulation)

    dark_step(SETTLE_MS)
    stim = (np.asarray(sapp_idx, dtype=np.int64),
            np.full(len(sapp_idx), STIM_MV, dtype=np.float32))
    dark_step(STIM_MS, stimulation=stim)
    dark_step(POST_MS)
    counts, _ = dark_step(READ_MS)
    counts = np.asarray(counts)

    return {
        "scale": scale,
        "n_mbon_outgoing_edges_scaled": int(n_edges_scaled),
        "MBON_hz": round(float(counts[mbon_mask].mean()) / (READ_MS / 1000.0), 2),
        "Kenyon_Cell_hz": round(float(counts[kc_mask].mean()) / (READ_MS / 1000.0), 2),
        "cb_intrinsic_hz": round(float(counts[cb_mask].mean()) / (READ_MS / 1000.0), 2),
        "TOTAL_hz": round(float(counts.mean()) / (READ_MS / 1000.0), 2),
    }


def run(*, dataset="malecns_v1", range_start=0, range_stop=101, range_step=25,
        divisor=100.0, out=ROOT / "outputs/mbon_weight_scale.json") -> dict:
    # A fresh NativeBrain per scale -- state carries across brain.step calls,
    # see REPRODUCIBILITY.md in connectome-lab.
    scales = [i / divisor for i in range(range_start, range_stop, range_step)]
    results, started = [], time.time()
    for scale in scales:
        row = _run_one(dataset, scale)
        results.append(row)
        print(f"scale={scale:5.3f}  MBON={row['MBON_hz']:7.2f}Hz  "
              f"KC={row['Kenyon_Cell_hz']:7.2f}Hz  "
              f"cb_intrinsic={row['cb_intrinsic_hz']:6.2f}Hz  "
              f"TOTAL={row['TOTAL_hz']:5.2f}Hz", flush=True)

    report = {"dataset": dataset,
              "range": {"start": range_start, "stop": range_stop,
                        "step": range_step, "divisor": divisor},
              "results": results,
              "wall_seconds": round(time.time() - started, 1)}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", default="malecns_v1")
    p.add_argument("--range-start", type=int, default=0,
                    help="range() start, in units of 1/--divisor")
    p.add_argument("--range-stop", type=int, default=101,
                    help="range() stop, in units of 1/--divisor")
    p.add_argument("--range-step", type=int, default=25,
                    help="range() step, in units of 1/--divisor")
    p.add_argument("--divisor", type=float, default=100.0,
                    help="each range() value is divided by this to get the scale")
    p.add_argument("--out", default=str(ROOT / "outputs/mbon_weight_scale.json"))
    a = p.parse_args()
    run(dataset=a.dataset, range_start=a.range_start, range_stop=a.range_stop,
        range_step=a.range_step, divisor=a.divisor, out=a.out)
