"""Proposed V4 snapshot boundary. No production controller or runtime transport."""
import math

REQUIRED_HELLO = ("protocol_version","build_sha","controller_sha","rig_hash",
                  "physics_hash","parameter_schema_hash","dt","capabilities")
REQUIRED_SAMPLE = ("time_s","body_orientation","head_orientation","joint_transforms",
                   "individual_thrust","nozzle_directions","velocity","angular_velocity",
                   "acceleration","maneuver_state","contact_events","armor_state")


def validate_hello(message):
    if not isinstance(message,dict) or any(not message.get(k) for k in REQUIRED_HELLO):
        raise ValueError("missing Unity build fingerprint/capability")
    if message["protocol_version"] != 1 or message["dt"] <= 0 or not math.isfinite(message["dt"]):
        raise ValueError("incompatible Unity protocol/time step")
    return message


def validate_trace(hello, trace):
    validate_hello(hello)
    if trace.get("source_kind") != "UNITY" or trace.get("build_sha") != hello["build_sha"]:
        raise ValueError("stale or non-Unity trace")
    samples=trace.get("samples")
    if not isinstance(samples,list) or len(samples)<2:
        raise ValueError("trace incomplete")
    prior=-1
    for sample in samples:
        if any(key not in sample for key in REQUIRED_SAMPLE):
            raise ValueError("missing authoritative V4 telemetry")
        if any(not isinstance(sample[k],dict) for k in ("joint_transforms","individual_thrust","nozzle_directions","armor_state")):
            raise ValueError("missing authoritative V4 telemetry")
        t=sample["time_s"]
        if not isinstance(t,(float,int)) or not math.isfinite(t) or t<=prior:
            raise ValueError("nonmonotonic Unity clock")
        prior=t
        for k in ("body_orientation","head_orientation","velocity","angular_velocity","acceleration"):
            if not isinstance(sample[k],(list,tuple)) or any(not isinstance(x,(float,int)) or not math.isfinite(x) for x in sample[k]):
                raise ValueError("invalid Unity vector")
    return {"build_sha":hello["build_sha"],"samples":len(samples),"source_kind":"UNITY"}
