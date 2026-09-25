# flybody-connectome constraints

- Read `../connectome-lab/REPRODUCIBILITY.md` before touching `connectome_sim`,
  seeding, or anything cross-episode: infrastructure-level reproducibility
  rules (submodule/symlink handling, GPU/render backend determinism,
  third-party env reseeding) live there, not duplicated per-repo.
- Vision does not reach the wing motor neurons in MaleCNS v1.0. Measured: all
  708 VNC motor neurons are silent under retinal drive while DNp20 and DNpe017
  fire. Do not "fix" this by wiring a shortcut and presenting it as connectome
  wiring. If a bridge from descending activity to the motor pool is added, it is
  an engineered bridge and must be labelled as one everywhere it appears.
- The haltere drive is host-side current injection before the audited kernel
  runs -- an engineered joystick, not modeled campaniform transduction. Same
  constraint as `flappy-haltere`. Its response is non-monotonic in current, so
  never assume more current means more flight, and always measure with a fresh
  brain per condition: reusing one across amplitudes carries state and produced
  a wrong answer once already.
- "It flapped" is not evidence of anything. The wingbeat pattern generator keeps
  the wings beating with the connectome disconnected. Every claim that vision
  reaches the wings must be backed by the `--frozen-vision` control, and the
  metric is steering asymmetry, not time aloft.
- Preserve negative results. The frozen-vision control currently matches the live
  run exactly because the arena is empty; that belongs in the README, not in a
  commit that quietly adds a scene and reports success.
- The ommatidia registration is a fit between a male connectome and a female
  micro-CT eye. Keep the residual and unmatched counts in the run report. If they
  get worse, that is a finding about the data, not a number to tune away.
- The connectome's eyes are lopsided (1,107 mapped receptors left, 2,228 right).
  Any left-minus-right signal inherits that bias. Do not attribute an asymmetric
  response to vision without ruling it out.
- Decoder gains in `controls.py` are engineering choices, not measurements. Say
  so wherever they are documented, and question them first when behaviour is odd.
- Do not modify `connectome_sim/`; it is a separate repository with its own
  constraints. Bump the submodule pointer instead.
- FlyGym's FlyBody support is experimental upstream. Pin the version, and treat
  `tests/test_fly_body.py` as the tripwire: it asserts nu/nq, the wing actuators,
  the eye cameras, the restored wing fluid geoms and the ommatidia shape.
- The fly does not fly. Measured net lift is −0.02 body weights with the bare
  sine stroke, and no wing-geometry variant changes that; the stroke pattern is
  the cause. Do not report flight without the `--hover` lift number, and do not
  infer lift from a trajectory: a falling body sees an upward drag that
  `qfrc_passive` cannot be distinguished from lift.
- FlyGym ships the fluid medium in centimetre units while the model is in
  millimetres (density 1000x, viscosity 10x too high). `fly/body.py` corrects it
  by default; `medium="flygym"` reproduces the shipped values. In the shipped
  medium the fly nearly hovers on a symmetric sine, which is drag in a
  water-dense fluid, not lift. If a FlyGym bump fixes this upstream,
  `test_flygym_medium_option_keeps_the_shipped_values` fails -- that is the
  signal to drop the correction, not to change the expected value.
- The vendored WPG advances one 2e-4 s control timestep per call. Step it once
  per *two* 1e-4 s physics steps. Stepping it per physics step flaps at 436 Hz;
  the commanded trajectory looks unchanged and only the achieved wing amplitude
  reveals it.
- Getting "off the WPG" means replacing kinematic replay with a thorax resonance
  model, not driving wing position from per-spike DLM activity. *Drosophila* is
  an asynchronous flier; per-beat neural patterning would be less faithful, not
  more.

## Session note, 2026-09-24

Not a constraint, a status marker so the next session doesn't re-derive this.

- `experiments/mbon_weight_scale.py` and `experiments/mbon_recurrent_characterization.py`
  (new, this repo): the MBON self-reinforcement loop is bistable across the
  full 0.0-1.0 scale range, and the recurrent MBON->cb_intrinsic edges read as
  net *inhibitory*, not excitatory -- see `experiments/LOG.md`'s 2026-09-24
  entry before calling that loop "self-reinforcement" again; the phrase
  describes topology (98.2% of MBON output returns to cb_intrinsic), not
  polarity. `outputs/mbon_recurrent_characterization.json` has the full
  per-scale edge/neuron data.
- `../flappy-haltere/flappy/agent.py` (new, sibling repo, not this one): a
  `ConnectomeAgent` base class generalizing that harness's hardcoded
  y_velocity->haltere->DLM path into arbitrary game-state-feature ->
  neuron-population wirings (haltere, antenna/JO-*, any named type, always-on
  bias currents) and arbitrary output readouts. Verified against a live
  `malecns_v1` graph; `default_agent()` reproduces `play.py`'s existing
  numbers for regression parity. Same "engineered joystick, not biology"
  honesty stance as everything else injected as current in that repo -- this
  file doesn't relax it, it just makes new wirings cheap to try.
- **Do not use `LoVP92` as a "visual neuron" example again.** Its own
  `synonyms` annotation cites Cachero 2010 / Yu 2010, both fruitless/doublesex
  courtship-circuit papers identifying pIP-b/pIP8 -- a male P1-cluster
  interneuron, not vision. Its `visual_projection` superclass label in this
  graph is misleading and was trusted without checking, which produced a
  wrong first version of the visual-sweep script below. `LPLC4` (already used
  correctly in `flappy-haltere/flappy/run_vpn.py`) carries standard fly
  visual-system nomenclature and no such contradicting cross-reference --
  check a candidate population's `synonyms`/literature cross-references
  before trusting `superclass` alone to mean "this cell sees."
- `../flappy-haltere/flappy/run_agent_scoreboard.py` (new, sibling repo):
  plays `agent.py`'s configurations through real episodes and appends to
  `flappy_fly_scores.md`. Found and fixed a real undercount in
  `run_decode.py`'s own score reporting: `Game.new_episode()` resets
  `pipes_cleared`/`pipe_strikes`/`score` every episode, but `arm()` reads
  those fields once, after the whole tick loop, so it only ever reports the
  *last* (often still in-progress) episode's count. Accumulating properly
  across episode boundaries, the README's "best known agent" (T=560
  integrating decoder) actually cleared 13 and 6 pipes across two 2000-tick
  seeded runs, not the "0 pipes cleared" record README.md currently states.
  README.md was not edited -- that's an editorial call on the published
  record, flagged here and in the scoreboard script's own docstring, not made
  unilaterally.
- `../flappy-haltere/flappy/run_visual_sweep.py` (new, sibling repo, rebuilt
  once already): characterizes three distinct game-to-connectome visual
  *projection schemes* (real photoreceptor vision with `lamina_bias` swept,
  direct lamina current injection bypassing the photoreceptor transfer
  function, and current injected into a named VPN gated by a depth-derived
  proximity term) against the same synthetic looming picture, rather than an
  E-VPN-style current ladder on one hardcoded population. Only the
  photoreceptor scheme showed genuine picture-dependence at the currents
  tested (`lamina_direct` never reached DLM threshold at 2-8 mV; the VPN
  scheme's dependence is circular by construction, gated by depth on
  purpose). `sensory_probe.observe()` gained an additive `lamina_bias`
  parameter (default matches `NativeBrain.step`'s own default, so existing
  callers are unaffected) to support this.
- Next steps, not started: (1) widen `run_visual_sweep.py`'s
  `--lamina-currents` range so `lamina_direct` is actually comparable to the
  other two schemes instead of silent throughout; (2) a longer run of all
  three schemes past the current `--ticks 15` screening size, which is a
  screen and not a characterization; (3) a `dlm_pair_sweep.py`-style
  characterization script built on `ConnectomeAgent` wirings generally, to
  screen which feature->neuron combinations produce graded (not bang-bang)
  flap behavior; (4) a Flappy Bird run on `GPUMemoryBrain`
  (`connectome_sim/physiology/gpu_brain.py` in the sibling `connectome-sim`
  checkout) using the agent framework -- not attempted yet, and its
  determinism caveats (`connectome-lab/CAVEATS.md`) apply; (5)
  `flappy-haltere` has an uncommitted, unpushed working tree (`circuit.py`,
  `game.py`, `sensory_probe.py`, `agent.py`, `run_agent_scoreboard.py`,
  `run_visual_sweep.py`, `flappy_fly_scores.md`,
  `docs/sensory-encoding-experiments.md`) that needs committing before the
  planned `awesome-fly` submission PR -- see that repo's own state, not
  tracked here.
