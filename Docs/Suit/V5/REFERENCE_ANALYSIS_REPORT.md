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
| Human visually reviewed frames | 60 (31 suit visible, 29 negatives) |
| Frames with manual 2D points | 5 |
| Manually recorded 2D points | 40 |
| Initial review pool | 400 across 219 proposed shots; 340 need review |
| Two generic model pairs on pool | 400 frames each, unverified person proposals |
| Full generic person+pose inference | 17,905/17,905; resumed after frame 12,135 |
| Generic person candidates | 5,467 frames, 9,356 boxes; **not** suit detections |
| Generic pose candidate instances | 5,463; **not** verified suit poses |
| Suit detector | Experimental fine-tuned YOLO11n; full-film audit requires review |
| Automatically estimated SUIT21 poses | N/A — no suit-trained pose model yet |
| Human visual maneuver segments | 3 (R01, R05, R06); camera motion unknown |
| Trained film models | 1 experimental detection checkpoint; pose/maneuver 0 |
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

After contact-sheet inspection, 25 additional red/gold suit frames and 16
clear negatives were human checked; proposed boxes were accepted as approximate
suit extent only after visual review. Nine active-learning hard negatives from
the **train split** raised the total to 31 positives and 29 negatives. These
model-assisted boxes may inherit localization bias. Dataset v1 split is 28
train / 8 validation / 15 test; v2 is 37 / 8 / 15. Whole proposed shots remain
disjoint; the test set is small and dominated by R01, so metrics are fragile.
The 400-frame pool includes low/mid/high image-contrast proxies in 39/139/222
frames; 13 generic person candidates occupy less than 1% of the image, 55
between 1–10%, 70 above 10%, and 262 have no generic person candidate. These
are diversity proxies, not verified lighting or suit-scale categories.

### Experimental suit detector and checkpoint selection

YOLO11n was fine-tuned on the first **51** visually checked frames for 12 CPU
epochs. The initial operating threshold 0.2 matched 11/12 positive test
frames but falsely detected a suit in all three test negatives. A threshold
sweep on **validation only** selected 0.4: 3/4 positive matches and 0/4
negative false positives. At that fixed threshold, the previously separated
15-frame test yielded **10/12** positive matches and **0/3** negative false
positives at IoU ≥ 0.3. This is a small model-assisted test, strongly skewed
to one R01 shot, and does not establish real-world accuracy.

Nine additional train-only hard negatives formed dataset v2 with 60 frames.
A 40-epoch continuation from the first checkpoint regressed to 1/4 positive
validation matches at 0.4 (0/4 negative false positives); it was **rejected**
by the validation-only selection gate. Both model versions and their lineage
remain outside Git. More independent positives and varied negatives are needed
before deployment. The test examples were not used to choose the second
checkpoint.

Full generic inference was interrupted after 12,136 frames and resumed for
the remaining **5,769**, covering all 17,905. An ID split in R01 occurred
when the suit shrank in the image and disappeared from detection briefly. A
versioned retracking pass bridges up to three same-shot frames and handles a
centered shrinking silhouette: R01 frame 2804–2820 now has **15/17** frames
on one visual track, compared with 11/17 before repair. The raw predictions
are preserved. This remains an unverified visual association.

The validation-selected experimental detector at threshold **0.4** also ran
across **all 17,905 frames**, reusing the existing generic COCO17 pose
proposals where box overlap allowed. It proposed **23,533 boxes** on **8,076
frames**, with 3,145 unverified reused pose instances. **2,797 frames** had
three or more boxes, including multiple proposals around the single visible
R01 suit. After nine newly reviewed train negatives, 7/22 train negatives
received a false suit proposal; validation was 0/4 and test was 0/3. The
train+validation negative false-positive rate is **7/26 = 26.9%**. The
full-video audit changed the checkpoint status to `REVIEW_REQUIRED_FULL_AUDIT`.
The 8,076 frames are **model candidates**, not verified Iron Man frames. This
shows why the encouraging 15-frame test result cannot be treated as a finished
detector. The generic tracked 2D motion sequences remain preferable to the
fragmented suit-detector tracks for the current cinematic dataset.

An independent visual-light scan of the full generic tracked sequence found
**535** local bright-patch candidates near model wrists/ankles and **81**
same-shot multi-frame events. The median event lasts one frame interval
(about 0.0417 s); R05 has several two- and three-frame palm/foot candidates.
These are review targets because reflections, explosions, blur and erroneous
joint locations can create the same signal. No emission is counted as thrust.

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
correctly refused the initial 6 positive/4 negative set. It requires 30/20
verified detection labels, or 20 sufficiently joint-labeled pose frames, and
whole-shot split coverage. Only two sufficiently joint-rich pose frames and
three visual maneuver segments exist, so pose and maneuver models remain
untrained.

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

1. Many more independently checked positives and hard negatives from distinct
   shots to fix the detector's 7/26 development-negative false positives;
   at least 18 more joint-rich frames for the minimum SUIT21 pose gate.
2. Human verification of shot boundaries, camera views, maneuver phase endpoints,
   asymmetry and emission events across all 15 seed intervals and more shots;
   at least 27 more labeled visual segments for the minimum maneuver gate.
3. V4 snapshot/build fingerprint, rig mapping and actual Unity telemetry to
   project comparable 2D poses and evaluate physical gates.
4. Paired same-build replay votes for preference training and score calibration.

All generated evidence lives in the configured local `--data-dir`. The Git
branch contains code and this report only; no original video or extracted frame.
