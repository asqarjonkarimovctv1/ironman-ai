# Synthetic evaluator v1

Hard gates precede loss: finite and complete trace, 0.02 s clock, permission
mask, zero cut force, engine force accounting. Incomplete stop is FAIL, not a
small stop distance. Hover loss is altitude RMS in m; boost is tracking RMS
against a fixed 50 m/s target divided by 10 plus altitude RMS; brake/release
loss is stop time in s + 5× reverse overshoot in m/s + altitude RMS in m.
S11 freefall is a semantic gate with separate diagnostic vertical error and
does not guide search. Mean loss is the unweighted mean across paired train
episodes, so it has mixed toy units and is **not** the V5 100 point score.
Candidate comparison holds scenario/seed/evaluator constant. Validation seeds
907 and 1601 are never used by the search. Film/human weights absent; coverage
explicitly says synthetic physical only. The V4 evaluator requires a frozen
scenario-specific metric and score manifest before production use.
