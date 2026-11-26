# Flight Learning Laboratory — SYNTHETIC / V4 NOT CONNECTED

This is an isolated Python toy laboratory. It runs actual deterministic mass,
drag, gravity and bounded thrust episodes; its improvements **do not** measure
Iron Man V4 suit performance. No V4 runtime files are modified.

Python 3.11+; stdlib only. In PowerShell:

```powershell
cd Tools/FlightLearning
py -3 -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\flightlab --data-dir "$env:LOCALAPPDATA\IronManFlightLab" doctor
.venv\Scripts\flightlab --data-dir "$env:LOCALAPPDATA\IronManFlightLab" baseline
.venv\Scripts\flightlab --data-dir "$env:LOCALAPPDATA\IronManFlightLab" train --budget-candidates 32 --seed 42
.venv\Scripts\flightlab --data-dir "$env:LOCALAPPDATA\IronManFlightLab" verify
.venv\Scripts\flightlab --data-dir "$env:LOCALAPPDATA\IronManFlightLab" dashboard
.venv\Scripts\python -m unittest discover -s tests -v
```

The CLI is also available with `python -m flightlab.cli` before installation.

## Film reference pipeline (local only)

Keep the original movie, JPEG cache, SQLite evidence and optional model weights
outside this Git worktree. This import fully decodes the video and indexes actual
decoder PTS for every frame. Cut boundaries are **candidates**, not human-verified
scenes. Camera view and character movement remain UNKNOWN until reviewed.

```powershell
$data = "$env:LOCALAPPDATA\IronManFlightLab"
$video = "D:\Media\Iron Man - Flying Scenes Compilation HD.mp4"
flightlab --data-dir $data references import-video $video
# Copy source_hash from the returned JSON:
$hash = "YOUR_SOURCE_HASH"
flightlab --data-dir $data references materialize-frames $hash
flightlab --data-dir $data references review $hash
flightlab --data-dir $data references report $hash
flightlab --data-dir $data references export $hash "$data\annotations.jsonl"
flightlab --data-dir $data train-cmaes --generations 8 --seed 42
```

`references review` starts a loopback-only editor at `http://127.0.0.1:8766`.
It plays the original video, shows exact cached frame IDs, overlays manual 2D
landmarks, stores emission visibility, and versions each correction. The JPEG
cache is disposable; the SQLite DB and exported JSONL are the reusable dataset.
For this 12-minute 720p source the full local JPEG cache took about 500 MB.
Do not publish the video, frames, weights, or unreviewed model outputs to GitHub.

Optional local GPU inference needs a **suit-trained** detector weight with an
explicit Iron Man class. Generic person detection is deliberately rejected.
Install a compatible local PyTorch/CUDA and `ultralytics` in the venv, then:

```powershell
flightlab --data-dir $data references infer $hash --detector "D:\models\ironman-best.pt" --pose "D:\models\pose-best.pt" --device cuda:0 --batch-size 4 --gpu-fraction 0.5
```

The inference loop checkpoints each batch, resumes by model hash, and tracks
boxes within shots; results remain `UNVERIFIED_INFERENCE`. A pose model is
optional. Unknown joints are not filled. The 17-keypoint default mapping does
not supply spine, palms, feet or armor, so those require a custom model or
manual review. GPU settings are limits/starting points, not measured throughput.
Run detector/pose precision and recall against held-out human-labeled shots
before training style models. Camera motion cannot be treated as suit velocity.

`flightlab.cinematic.compare` provides deterministic pose/limited timing costs
for verified, same-maneuver, comparable-camera sequences. It returns N/A for
the overall 0–100 score until human calibration and coverage exist. `motion`
extracts observed 2D changes only between adjacent reviewed frames in a shot.
The optional Bradley–Terry preference learner requires at least 50 usable A/B
votes and grouped validation; no preference model is currently trained.
`unity_adapter` validates a proposed V4 snapshot telemetry contract; it has no
live Unity transport or production controller changes.
Data root is required for all commands except doctor. Keep it outside Git.
SQLite evidence and per-episode trace JSON are stored there, with a checkpoint
after each completed candidate. Reissuing the same seed reuses verified cached
traces, including after a crash; budget may grow. The optimizer is currently a
seeded bounded random search, not CMA-ES. Only train/validation synthetic
physical losses exist. No cinematic, human or V4 score is claimed. The holdout
set is untouched. No background process starts automatically.

The dashboard runs on 127.0.0.1:8765 only. Open that URL locally; Start runs
one worker, Pause/Stop finish the current candidate, Resume rechecks the same
seed/budget and reuses immutable evidence. Curves and counts are read from the
checkpoint and SQLite. Closing the dashboard server stops its worker. There is
no Unity replay or generated 3D suit view.

Supported toy scenarios: S01 hover, S03 boost, S05 brake, S06 release, S11 cut.
S07 bank, S17 input semantics and Unity adapter are unavailable until the V4
schema/rig interface is supplied. No export to gameplay is implemented.
