# Current task

GitHub repo `asqarjonkarimovctv1/ironman-ai` contains only README at initial
commit `4edf00c`; get the actual V4 Unity project or a safe snapshot before
building a Unity adapter. Next independent task: finish L2 CMA-ES/constraints,
then L4 local reference annotation and pairwise review. Do not touch V4 files.

Entry point: `Tools/FlightLearning/flightlab/cli.py`.
Dependency: Python 3.11+ only; V4 interface not available here.
Acceptance: repeatable toy optimization, bounded candidates, immutable evidence,
functional local UI, and source/coverage labels. Production gate stays blocked.
