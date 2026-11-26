# Status

Local branch `flight-learning-v5` in separate worktree; base `4edf00c`. Main
worktree clean. This public GitHub repo has only README, not the V4 Unity
project. No Unity worker, movie, suit training or production controller edits.
Toy backend is SYNTHETIC / V4 NOT CONNECTED. User approved publication;
remote `flight-learning-v5` contains four L0–L3 commits. Local V5 worktree
tracks the remote branch; V4 `main` remains unchanged.

2026-11-26: Python 3.12.14; `python -m unittest discover -s tests -v`
from Tools/FlightLearning: 7 tests passed. `flightlab --data-dir
/tmp/flightlab-v5-evidence train --budget-candidates 24 --seed 42`:
train loss baseline 2.784992 → 1.269289; validation loss 2.779534 →
1.261290, actual toy episode traces/checkpoint in that data directory.
Dashboard HTTP smoke: POST start (3 candidates), GET status showed 80 stored
episodes, 3 completed trials, backend label; no dummy graph. L2 CMA-ES,
L3 replay/budgets, L4 film/user workflow, L5 Unity and L6–L10 remain.

2026-11-26 cinematic extension (local V5 branch only): all 17,905 film frames
decoded and indexed by PTS, 219 unverified cut candidates, 6 manually reviewed
frames and 40 approximate 2D points. Exact-frame local review editor, JSONL
roundtrip, optional suit-weight inference adapter, conservative cinematic cost,
preference storage/training gate and Unity telemetry contract added. 3-generation
bounded CMA-ES synthetic validation 2.779534 → 1.296736. No movie or JPEGs in
Git. See REFERENCE_ANALYSIS_REPORT.md for precise coverage and limitations.
