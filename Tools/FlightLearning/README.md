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
