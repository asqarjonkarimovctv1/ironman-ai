# V4 integration contract (proposed, unverified)

No runtime adapter is attached. Unity worker must provide HELLO with protocol,
build/controller SHA, rig/physics/parameter hashes, dt and capabilities. RESET
accepts validated config only at episode start. RUN_EPISODE returns exact run
and episode IDs and a trace with authoritative per-engine thrust and permission
mask, pose, state, intent, applied forces and termination. Reject stale replies,
unsupported scenario/schema and non-finite values. Runtime fast physics and
engine permission checks stay V4-owned. No V4 source patch has been applied.

The toy whitelist is synthetic and must never be mapped to V4 params without
auditing V4's real tunable schema and a new baseline.
