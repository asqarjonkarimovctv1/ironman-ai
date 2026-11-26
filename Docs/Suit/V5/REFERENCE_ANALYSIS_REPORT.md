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

Six positive exact frames were visually reviewed (R01: 2804, 2812, 2820; R02: 1611,
1621; R05: 16820), plus four negative frames (1940, 5819, 7013, 12981).
Those four have no identifiable Iron Man in the reviewed frame, although other
characters or effects may be present. Forty approximate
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
| Human visually reviewed frames | 10 (6 suit visible, 4 negatives) |
| Frames with manual 2D points | 5 |
| Manually recorded 2D points | 40 |
| Initial review pool | 400 across 219 proposed shots; 390 need review |
| Two generic model pairs on pool | 400 frames each, unverified person proposals |
| Full generic person+pose inference | 17,905/17,905; resumed after frame 12,135 |
| Generic person candidates | 5,467 frames, 9,356 boxes; **not** suit detections |
| Generic pose candidate instances | 5,463; **not** verified suit poses |
| Automatically detected Iron Man frames | N/A — no suit-trained model yet |
| Automatically estimated SUIT21 poses | N/A — no suit-trained pose model yet |
| Human visual maneuver segments | 3 (R01, R05, R06); camera motion unknown |
| Trained film or preference models | 0 |
| Cinematic 0–100 score | N/A — no calibration |

The model-ready inference adapter accepts suit-specific weights; generic
person weights require explicit `--person-candidate` mode and never yield an
Iron Man identity claim. It ran two paired detectors/pose estimators over all
400 selected pool frames, with predictions stored separately from labels. The
initial deterministic pool has 243 train, 72 validation and 85 test frames,
grouped by proposed shot. Active review ranks model disagreements, verified
misses, verified negative false positives and uncertain/partial detections;
its first version contains 250 review items. Pool diversity uses shot/time,
contrast, pixel-change and quality proxies; camera view, costume variant and
light condition are still **unverified** until human inspection.

Full generic inference was interrupted after 12,136 frames and resumed for
the remaining **5,769**, covering all 17,905. An ID split in R01 occurred
when the suit shrank in the image and disappeared from detection briefly. A
versioned retracking pass bridges up to three same-shot frames and handles a
centered shrinking silhouette: R01 frame 2804–2820 now has **15/17** frames
on one visual track, compared with 11/17 before repair. The raw predictions
are preserved. This remains an unverified visual association.

### Provisional pretrained comparison (10 manually labeled frames)

| Generic weight | Box match at IoU ≥ 0.3 | False detections on 4 negatives | Pose PCK at 0.1 box diagonal |
|---|---:|---:|---:|
| YOLO11n detector | 4/6 positive frames | 1/4 | N/A |
| YOLO26n detector | 4/6 | 1/4 | N/A |
| YOLO11n pose | 2/6 | 0/4 | 0/7 evaluated joints (missing count as misses) |
| YOLO26n pose | 3/6 | 1/4 | 1/8 evaluated joints (missing count as misses) |

This is a tiny, biased development sample, not held-out accuracy or a speed
ranking. Pretrained COCO models detect `person` and 17 human joints, including
spurious people and missing armor palms/feet; unknown SUIT21 joints remain
absent. The 400 pool items are **not** 400 verified labels. Automatic training
correctly refuses the current 6 positive/4 negative set. It requires 30/20
verified detection labels, or 20 sufficiently joint-labeled pose frames, and
whole-shot split coverage. Only three visual maneuver segments exist, so no
film-style classifier has been trained.

### R01–R15 visual review of contact sheets

These observations guide review; segment boundaries and maneuver identities
remain proposed until exact-frame verification. R01, R02, R05 and R06 were
also checked on denser sequential sheets.

| Reference | Visible sequence / ambiguity to verify |
|---|---|
| R01 | Frame 2804–2820 frontal horizontal approach → arms extend/palms glow → more upright/distant; camera scale changes, so no physical deceleration estimate. |
| R02 | 1608–1630 distant figure enlarges, two hands glow, ground approach; cut and first contact near 1632–1638 need separate phase labels. |
| R03 | Side/rear body and nearby objects/payload; identify which pixels belong to the suit. |
| R04 | Approach over water, hover and splash; spray and camera change obscure feet. |
| R05 | 16810–16834 building-side asymmetric pose, one visible palm/foot light; background geometry helps distinguish camera tracking. |
| R06 | 17392–17415 banked asymmetric pose → more frontal streamlined pose and strong blur/emission; late blur weakens keypoint confidence. |
| R07 | Dark armor / possible different suit; require identity and variant check. |
| R08 | Palms in a lift sequence; separate lit effect from thrust assertion. |
| R09 | Body roll with whiteout/cut; split shots before measuring transition. |
| R10 | Several side/rear shots and cuts; do not join discontinuous image motion. |
| R11 | Hover/takeoff to horizontal flight; locate exact phase transition. |
| R12 | Building-confined maneuver; depth and occlusion affect pose. |
| R13 | Payload flight with other persons; track suit identity separately. |
| R14 | Another winged character is present; disambiguate costume and track. |
| R15 | Landing and suit retraction / exposed person; annotation class changes over time. |

Manual corrections are revisioned with JSONL export/import. Dense within-shot
inference and contact-sheet review produced **three** visual 2D sequences:
R01 braking pose change, 0.667333 s and 15/17 track coverage; R05 asymmetric
emission/pose, 1.001000 s and 23/25; R06 bank-to-streamline/visible boost,
0.959292 s and 19/24. Their phase notes explicitly mark camera motion unknown.
These cinematic labels do not establish physical acceleration. The temporal
classifier requires at least 30 human-labeled segments and five examples/two
shots per shot-group split. 2D movement is not 3D speed, and a visual emission
is not measured force.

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
