# Flight Learning V5 — isolated film and synthetic laboratories

This branch is independent of the V4 production worktree. Code is versioned in
Git; movie, exact frames, SQLite annotations, datasets, training runs and weights
live under `FLIGHTLAB_DATA_DIR` outside Git. Film evidence is visual evidence,
not measured force, real speed or suit telemetry.

## Windows / RTX 3060 12 GB

Install Python 3.11+, FFmpeg/FFprobe on PATH. In this directory:

```bat
INSTALL.bat
ANALYZE_VIDEO.bat "D:\Media\Iron Man - Flying Scenes Compilation HD.mp4"
```

`INSTALL.bat` creates `.venv`, installs official CUDA PyTorch wheels and the
optional Ultralytics dependency, and prints CUDA availability. The installer
requires network access; verify the wheel selector at the official PyTorch
site if your installed driver needs another supported CUDA build. Evidence
defaults to `%LOCALAPPDATA%\IronManFlightLab`; set `FLIGHTLAB_DATA_DIR` to
another **non-Git** location before running if needed. Free disk space should
cover the source, ~500 MB JPEG cache, copy-on-export datasets and checkpoints.

`ANALYZE_VIDEO.bat` verifies the source hash, indexes every decoder PTS, extracts
exact frames, picks 400 shot-diverse review frames, runs generic person/pose
screening on the pool and builds an active review queue. Generic predictions are
**unverified person candidates**. The JSON output gives `source_hash` and
`pool_version`; keep both for subsequent commands. To run all 17,905 frames
with a locally trained suit model, reissue:

```bat
ANALYZE_VIDEO.bat "D:\Media\Iron Man - Flying Scenes Compilation HD.mp4" --detector "D:\models\detect\best.pt" --pose "D:\models\pose\best.pt" --conf 0.4
```

Full inference writes a checkpoint each batch; repeating the same model paths,
hashes and options resumes a contiguous prefix. If you deliberately want
generic-person screening of all frames, pass `--full-generic`. A model change
creates a separate inference identity. YOLO's class ID must be `ironman` for a
trained detector; generic `person` requires the explicit screening mode.
Choose `--conf` on validation shots before full inference; it is included in
the checkpoint identity.
For an older completed run with fragmented IDs, `references retrack HASH
OLD_MODEL_HASH` creates a new prediction version without overwriting raw boxes.
If complete generic pose predictions already exist for the same film, use
`references infer HASH --detector SUIT.PT --reuse-pose-predictions MODEL_HASH
--conf 0.4` to associate them with new suit boxes without repeating pose
inference. Reused joints retain unverified model provenance.

Review the yellow proposals, draw/correct a green suit box and visible joints,
mark Iron Man presence or verified absence, camera view and emitter appearance:

```bat
.venv\Scripts\flightlab --data-dir "%LOCALAPPDATA%\IronManFlightLab" references review SOURCE_HASH
```

The local editor is bound to 127.0.0.1:8766. Model output never becomes a
verified label automatically. Treat distant, occluded, different-suit and
other-character frames as uncertain. A visible light is a **visual emission**,
not proof of physical thrust. Avoid mixing camera pans, zooms and cuts into
character motion. Each manual correction is revisioned.

After enough **human verified** boxes and negatives in distinct shots:

```bat
TRAIN.bat SOURCE_HASH POOL_VERSION detect
TRAIN.bat SOURCE_HASH POOL_VERSION pose
TRAIN.bat SOURCE_HASH POOL_VERSION all
```

Detection export requires at least 30 positives and 20 negatives. Pose export
requires 20 frames with at least 8 manually verified SUIT21 joints each. These
are minimum technical gates, not a claim of generalization. Train/validation/
test use whole shot groups; the test set is not used in training. Defaults:
YOLO11 nano base, 640 px, batch 4, 80 epochs, 2 Windows workers, AMP on GPU,
`last.pt` plus five-epoch snapshots. Training uses GPU 0 when CUDA is available;
CPU is for a smoke test. Use `--resume PATH_TO_last.pt` for the same dataset
version, or review more frames to produce a new immutable dataset version.
`all` runs both eligible tasks, compares on validation shot groups, then
refreshes pool inference and the **train-split** review queue. Reserve the
test shots for a final explicit `references benchmark --pool-version VERSION
--split test`. Tasks
without enough verified labels remain pending with a specific reason.
The detector selection record outside Git compares candidate and incumbent
across validation thresholds 0.2/0.4/0.6; it promotes only a candidate with
zero validation negative false positives that improves detection without
worsening false positives. A regression remains a checkpoint for diagnosis,
not the selected model. Small samples still need manual review.
After full inference, run `references audit-inference HASH POOL_VERSION
MODEL_HASH`. The audit checks newly reviewed train/validation negatives and
full-film proposal density; it can revoke the provisional selection without
using test-shot labels as the gate.

Each new model should be benchmarked against newly reviewed holdout shots;
rerun analysis and `references review-queue` to prioritize misses, false
positives, disagreement, low confidence and fragmented poses. The queue is a
review heuristic, not calibrated model confidence. Do not use test-shot labels
to choose hyperparameters.

## Motion and cinematic learning

The latest frame annotations can be exported/imported with
`references export SOURCE_HASH FILE` / `import-annotations SOURCE_HASH FILE`.
Use the editor's segment form to mark maneuver and phase after inspecting a
single shot. Supported labels are in `flightlab.maneuvers.LABELS`; do not label
across cuts. Dense full-video predictions plus human segment labels produce a
versioned 24-sample 2D temporal dataset:

```text
flightlab --data-dir DATA references motion-dataset HASH MODEL_HASH DATA\motion.jsonl
flightlab --data-dir DATA references train-maneuver DATA\motion.jsonl --device 0
flightlab --data-dir DATA references classify-maneuvers HASH MODEL_HASH BEST.PT DATA\maneuvers.jsonl --device 0
```

The temporal learner is a small multi-label PyTorch network. It refuses to
train without 30 human labeled segments and at least 5 segments/2 distinct
shots in each shot-group split. Its outputs are unverified maneuver proposals.
The dataset keeps source frame spans, actual PTS duration, shot, track, model
hash, joint masks and visible emission flags. Image-space box movement is
explicitly camera contaminated, and measured motion never crosses a cut.

After full-video inference, `references scan-emissions HASH MODEL_HASH
DATA\emission_events.jsonl` proposes local bright patches near visible palm/
wrist or foot/ankle landmarks, stores per-frame uncertainty and groups
consecutive same-shot/track frames by actual PTS. Reflections, fire, occlusion
and missing joints cause errors. Its status is always an unverified **visual
light candidate**, never measured repulsor force.

`flightlab.cinematic.compare` computes same-view, same-maneuver pose and timing
costs from verified film versus a Unity projection. It withholds a total 0–100
score until camera, motion features and human calibration are sufficient. Film
visual cost is separate from synthetic physics and V4 safety gates. The
Bradley–Terry preference learner is also gated on sufficient human A/B votes.

## Current evidence and synthetic optimizer

The source was independently decoded at 17,905 frames and 219 **unverified**
cut candidates. The initial pool covers 400 frames across all 219 shots and
R01–R15; 60 frames (31 positive, 29 negative) were manually reviewed. Two
generic detection and two generic pose weights were initially tested on 10 frames.
Generic person+pose screening completed on all 17,905 frames with an actual
interrupted/resumed run. Three visually reviewed R01/R05/R06 segments form an
initial 2D motion dataset; camera motion is unknown. There are not yet enough
segments to fit the maneuver classifier.
The detailed small-sample results and model selection are in
`Docs/Suit/V5/REFERENCE_ANALYSIS_REPORT.md`. A preliminary suit detector was
trained, but full-film audit put it in `REVIEW_REQUIRED_FULL_AUDIT` after
7 false proposals in 26 reviewed train/validation negatives. Pose and maneuver
models still lack sufficient verified labels.

The synthetic `train` command is seeded bounded random search. Separately,
`train-cmaes` is an implemented bounded CMA-ES with generation checkpoints and
holdout protection. The older description saying CMA-ES was absent was stale.
Neither toy optimizer has a live V4 controller connection. `doctor`, `baseline`,
`verify`, `dashboard` and `python -m unittest discover -s tests -v` remain
available. A production Unity adapter needs the V4 rig snapshot and telemetry
schema; the V4 worktree is not modified.
