# Cinematic reference analysis — 2026-11-26

## Source and reproducibility

- Source: user-provided `Iron Man - Flying Scenes Compilation HD.mp4`, **local only**.
- SHA-256: `00c012904ca75b1016e20eea059d487982667d5bce403836b5e93a6f75f7d0eb`.
- 1280×720, 24000/1001 fps, declared duration 746.787708 s.
- FFprobe declared and decoded **17,905** frames; independent FFmpeg raw-frame pass
  decoded and indexed **17,905** frames. PTS spans 0.000000–746.746000 s.
- Every frame has a row with PTS, proposed shot ID, image contrast and vertical
  gradient / pixel-change proxies, and explicit `UNKNOWN` suit presence until
  reviewed. These image metrics are not calibrated detection probabilities.
- 17,905 local JPEGs extracted for exact frame-by-frame review (~500 MB).
  Neither the movie nor these frames are part of the Git branch.

## What was actually observed

The absolute pixel-change rule proposed **219** shot intervals, including the
initial interval. These are unverified hard-cut candidates. Fades, scene grouping,
camera angle and global camera motion remain unknown. No suit motion is inferred
from image-plane movement or edits. The 15 supplied R01–R15 intervals are
`NEEDS_REVIEW` tasks, not verified maneuver ground truth.

Six exact frames were visually reviewed (R01: 2804, 2812, 2820; R02: 1611,
1621; R05: 16820). Iron Man is visibly present in those six. Forty approximate
2D landmark centers were recorded with point-specific confidence; frame 1611
is too distant for reliable joints. Other joints remain absent rather than
imputed. Bright palm-side VFX is visible at 2812, 1621 and 16820; the visual
source of distant flows is ambiguous. The records do not assert actual thrust.

R01 sample: 2804 (PTS 116.950167) shows a forward-facing, nearly horizontal
pose with arms spread; 2812 (117.283833) shows extended arms, raised armor
plates and bright palms; 2820 (117.617500) shows a distant upright pose. The
2804→2820 sample span is **0.667333 s**, which is a pose/image sequence span,
not stopping time. The seeded 2806→2820 interval is 0.583917 s by actual PTS;
the detailed onset and phase ordering are still unverified. At R02, 1611 and
1621 differ by 0.417083 s, but the source identification and first ground
contact are not verified.

## Coverage and model status

| Measure | Observed |
|---|---:|
| Full decoded/indexed frames | 17,905 / 17,905 |
| Shot-boundary candidates | 219 |
| Human visually reviewed frames | 6 |
| Frames with manual 2D points | 5 |
| Manually recorded 2D points | 40 |
| Automatically detected Iron Man frames | N/A — suit model unavailable |
| Automatically estimated quality poses | N/A — pose model unavailable |
| Verified maneuver segments | 0 |
| Trained film or preference models | 0 |
| Cinematic 0–100 score | N/A — no calibration |

The model-ready local inference adapter requires suit-specific weights. A
generic person detector is rejected. It can process and checkpoint every frame,
associate proposed tracks within shots and store raw model scores and optional
17-point pose output for review, but it was **not run** here. Manual corrections
are revisioned, with JSONL export/import. No precision/recall/F1 is reported
until a held-out labeled sample exists. Shot/scene-group splits are enforced for
future training; 2D movement is not 3D speed.

The cinematic comparison computes observed, confidence-weighted normalized 2D
pose and timing/DTW costs only when verified references and comparable camera
views exist. Missing components remain N/A and the total 0–100 score is withheld.
It is separate from physical toy loss and eventual human preference.

## Optimization and Unity boundary

True bounded CMA-ES on the **synthetic toy backend**, seed 42, population 7,
3 generations, resumed from generation 2 checkpoint: validation loss
**2.779534 → 1.296736**. The baseline and validation seeds were held separate.
These numbers say nothing about V4 suit performance or film likeness. The
preference learner has no votes and remains disabled. The Unity adapter only
validates a proposed telemetry schema; V4 controller and rig snapshot are absent.

## Next evidence needed

1. A locally trained and benchmarked Iron Man detector/pose model, or a much
   larger manual shot-diverse labeled set, to measure detection and joint accuracy.
2. Human verification of shot boundaries, camera views, maneuver phase endpoints,
   asymmetry and emission events across all 15 seed intervals and more shots.
3. V4 snapshot/build fingerprint, rig mapping and actual Unity telemetry to
   project comparable 2D poses and evaluate physical gates.
4. Paired same-build replay votes for preference training and score calibration.

All generated evidence lives in the configured local `--data-dir`. The Git
branch contains code and this report only; no original video or extracted frame.
