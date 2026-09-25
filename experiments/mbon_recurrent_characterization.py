"""Which recurrent outputs actually spike in the ignited state, and how strong
are their synapses?

`mbon_weight_scale.py` showed the MBON self-reinforcement loop is bistable:
scaling the 38,554 MBON->cb_intrinsic recurrent edges (of 39,279 total MBON
outgoing edges -- the rest leave `cb_intrinsic`) does not move firing
gradually, it flips between an ~230 Hz ignited state and an ~15 Hz baseline
with no threshold between them. This asks what's different about the
recurrent *edges* and *neurons* between the two states, at each scale already
swept there.

MBON cells themselves are tonically active in both states (baseline ~15 Hz,
never silent), so "spiking" is not a useful binary at the MBON end. Kenyon
cells are the clean switch (~0 Hz silenced, ~124 Hz ignited) but receive no
MBON recurrent edges in this census. The real question is on the
`cb_intrinsic` side: of the 10,927 distinct cb_intrinsic cells that receive an
MBON recurrent synapse, which ones actually fire elevated in the ignited
state, and do the edges landing on them carry more weight than the edges
landing on cells that stay at baseline?

"Elevated" is an analysis choice, not a measurement: a target is called
active in a given run when its rate exceeds `--active-mult` times that run's
own cb_intrinsic population mean (default 3x), so the same rule applies
whether the run lands in the ignited or the baseline regime instead of
hard-coding one absolute Hz cutoff for both.

For each scale: reports the full 97-row MBON source-neuron table (own rate,
out-degree onto cb_intrinsic, summed/mean outgoing weight), an edge-level
cross-tab (active-target edges vs baseline-target edges: count, unique
sources/targets, weight mean/median/sum), and the top-K single strongest
recurrent synapses with both endpoints' rates.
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
TOP_K = 15


def _idx_of(brain, body_id):
    return int(np.flatnonzero(brain.ids.astype(str) == str(body_id))[0])


def _weight_stats(w):
    if w.size == 0:
        return {"n": 0, "mean": 0.0, "median": 0.0, "sum": 0.0, "min": 0.0, "max": 0.0}
    return {"n": int(w.size), "mean": round(float(w.mean()), 5),
            "median": round(float(np.median(w)), 5), "sum": round(float(w.sum()), 3),
            "min": round(float(w.min()), 5), "max": round(float(w.max()), 5)}


def _characterize(dataset, scale, active_mult):
    from connectome_sim.native import NativeBrain
    from connectome_sim.physiology.common import annotations

    brain = NativeBrain(str(ROOT / "outputs/connectome_sim" / dataset / "graph.npz"))
    ann = annotations(brain.ids)
    mbon_mask = (ann["class"] == "MBON").to_numpy()
    kc_mask = (ann["class"] == "Kenyon_Cell").to_numpy()
    cb_mask = (ann.superclass == "cb_intrinsic").to_numpy()
    mbon_idx = np.flatnonzero(mbon_mask)

    # Scale only MBON cells' own outgoing edges, as in mbon_weight_scale.py.
    edge_src, edge_tgt = [], []
    n_edges_scaled = 0
    for i in mbon_idx:
        lo, hi = brain.ptr[i], brain.ptr[i + 1]
        brain.weight[lo:hi] *= scale
        n_edges_scaled += hi - lo
        tgt = brain.post[lo:hi]
        keep = cb_mask[tgt]
        edge_src.append(np.full(int(keep.sum()), i, dtype=np.int64))
        edge_tgt.append(tgt[keep])
    edge_src = np.concatenate(edge_src)
    edge_tgt = np.concatenate(edge_tgt)
    # Weight slice re-read after scaling, aligned to (edge_src, edge_tgt) by
    # re-walking ptr -- np.concatenate above already fixed row order per i.
    edge_w = []
    for i in mbon_idx:
        lo, hi = brain.ptr[i], brain.ptr[i + 1]
        tgt = brain.post[lo:hi]
        keep = cb_mask[tgt]
        edge_w.append(brain.weight[lo:hi][keep])
    edge_w = np.concatenate(edge_w)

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
    rate = np.asarray(counts, dtype=np.float64) / (READ_MS / 1000.0)

    cb_pop_mean = float(rate[cb_mask].mean())
    active_cutoff = active_mult * cb_pop_mean
    tgt_active = rate[edge_tgt] > active_cutoff
    unique_targets = np.unique(edge_tgt)
    unique_active_targets = np.unique(edge_tgt[tgt_active])

    mbon_rows = []
    for i in mbon_idx:
        lo, hi = brain.ptr[i], brain.ptr[i + 1]
        tgt = brain.post[lo:hi]
        keep = cb_mask[tgt]
        w = brain.weight[lo:hi][keep]
        mbon_rows.append({
            "body_id": int(brain.ids[i]),
            "rate_hz": round(float(rate[i]), 2),
            "n_recurrent_out": int(keep.sum()),
            "sum_weight_out": round(float(w.sum()), 3),
            "mean_weight_out": round(float(w.mean()) if w.size else 0.0, 5),
        })

    top_idx = np.argsort(edge_w)[::-1][:TOP_K]
    top_synapses = [{
        "source_body_id": int(brain.ids[edge_src[k]]),
        "target_body_id": int(brain.ids[edge_tgt[k]]),
        "weight": round(float(edge_w[k]), 5),
        "source_rate_hz": round(float(rate[edge_src[k]]), 2),
        "target_rate_hz": round(float(rate[edge_tgt[k]]), 2),
        "target_active": bool(tgt_active[k]),
    } for k in top_idx]

    return {
        "scale": scale,
        "n_mbon_outgoing_edges_scaled": int(n_edges_scaled),
        "n_recurrent_edges": int(edge_w.size),
        "MBON_hz": round(float(rate[mbon_mask].mean()), 2),
        "Kenyon_Cell_hz": round(float(rate[kc_mask].mean()), 2),
        "cb_intrinsic_hz": round(cb_pop_mean, 2),
        "active_cutoff_hz": round(active_cutoff, 2),
        "cb_intrinsic_targets": {
            "n_unique_recurrent_targets": int(unique_targets.size),
            "n_active": int(unique_active_targets.size),
            "n_baseline": int(unique_targets.size - unique_active_targets.size),
        },
        "edges_by_target_state": {
            "active_target": _weight_stats(edge_w[tgt_active]),
            "baseline_target": _weight_stats(edge_w[~tgt_active]),
        },
        "mbon_neurons": mbon_rows,
        "top_synapses_by_weight": top_synapses,
    }


def run(*, dataset="malecns_v1", range_start=0, range_stop=101, range_step=25,
        divisor=100.0, scales=None, active_mult=3.0,
        out=ROOT / "outputs/mbon_recurrent_characterization.json") -> dict:
    # A fresh NativeBrain per scale -- state carries across brain.step calls,
    # see REPRODUCIBILITY.md in connectome-lab.
    if scales is None:
        scales = [i / divisor for i in range(range_start, range_stop, range_step)]
    results, started = [], time.time()
    for scale in scales:
        row = _characterize(dataset, scale, active_mult)
        results.append(row)
        t = row["cb_intrinsic_targets"]
        print(f"scale={scale:5.3f}  MBON={row['MBON_hz']:7.2f}Hz  "
              f"KC={row['Kenyon_Cell_hz']:7.2f}Hz  cb={row['cb_intrinsic_hz']:6.2f}Hz  "
              f"active_targets={t['n_active']:5d}/{t['n_unique_recurrent_targets']:5d}  "
              f"active_edge_mean_w={row['edges_by_target_state']['active_target']['mean']:.5f}  "
              f"baseline_edge_mean_w={row['edges_by_target_state']['baseline_target']['mean']:.5f}",
              flush=True)

    report = {"dataset": dataset, "active_mult": active_mult, "scales": scales,
              "results": results, "wall_seconds": round(time.time() - started, 1)}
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
    p.add_argument("--scales", default=None,
                    help="comma-separated explicit scale list, overrides --range-*")
    p.add_argument("--active-mult", type=float, default=3.0,
                    help="a cb_intrinsic target counts as active when its rate "
                         "exceeds this multiple of that run's cb_intrinsic mean")
    p.add_argument("--out", default=str(ROOT / "outputs/mbon_recurrent_characterization.json"))
    a = p.parse_args()
    scales = [float(s) for s in a.scales.split(",")] if a.scales else None
    run(dataset=a.dataset, range_start=a.range_start, range_stop=a.range_stop,
        range_step=a.range_step, divisor=a.divisor, scales=scales,
        active_mult=a.active_mult, out=a.out)
