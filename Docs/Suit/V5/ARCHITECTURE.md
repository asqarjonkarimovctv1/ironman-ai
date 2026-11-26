# Architecture (V4 not connected)

`flightlab.protocol` owns versioned backend/config identity and the strict reply
check. `flightlab.toy` produces real time-stepped synthetic episodes; the toy
controller can alter only bounded tuning gains. `flightlab.evaluate` checks
trace integrity and hard gates before computing per-scenario metrics/loss.
`flightlab.registry` stores immutable episode traces and SQLite metadata;
`flightlab.experiment` pairs the same seeds for candidate and baseline,
persists a restartable seeded search checkpoint, then evaluates separate
validation seeds. `flightlab.cli` is the user entry point.
`flightlab.dashboard` serves measured local evidence from SQLite and the
checkpoint and starts/stops one CPU search worker. It has no Unity renderer.

No force or velocity injection occurs after toy episode start except the toy
model's explicit forces and integrator. This says nothing about future Unity
parity; source review of a V4 adapter and real Unity parity remain required.
