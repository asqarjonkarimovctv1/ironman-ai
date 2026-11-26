"""Versioned, strict local episode contract. Unity transport is not connected."""
from dataclasses import dataclass
import hashlib
import json
import math

PROTOCOL_VERSION = 1
BACKEND = "SYNTHETIC / V4 NOT CONNECTED"
SCHEMA = {
    "response_gain": (0.5, 5.0, 1.0),
    "brake_gain": (0.5, 6.0, 1.0),
    "hover_gain": (0.3, 4.0, 0.7),
}
SCHEMA_HASH = hashlib.sha256(json.dumps(SCHEMA, sort_keys=True).encode()).hexdigest()


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                     separators=(",", ":")).encode()).hexdigest()


def validate_config(config):
    if set(config) != set(SCHEMA):
        raise ValueError("unknown/missing tuning parameter")
    for key, (lower, upper, _) in SCHEMA.items():
        x = config[key]
        if isinstance(x, bool) or not isinstance(x, (float, int)) or not math.isfinite(x):
            raise ValueError(f"{key}: non-finite or non-numeric")
        if not lower <= x <= upper:
            raise ValueError(f"{key}: out of bounds [{lower}, {upper}]")
    return {k: float(config[k]) for k in SCHEMA}


DEFAULT = {k: bounds[2] for k, bounds in SCHEMA.items()}


@dataclass(frozen=True)
class Hello:
    protocol_version: int = PROTOCOL_VERSION
    backend: str = BACKEND
    build_sha: str = "synthetic-v1"
    rig_hash: str = "toy-no-rig"
    physics_config_hash: str = "toy-mass80-drag0.08-dt0.02"
    parameter_schema_hash: str = SCHEMA_HASH
    dt: float = 0.02
    supported_scenarios: tuple = ("S01", "S03", "S05", "S06", "S11")


def validate_reply(expected_run_id, expected_episode_id, reply):
    if not isinstance(reply, dict) or reply.get("run_id") != expected_run_id or reply.get("episode_id") != expected_episode_id:
        raise ValueError("stale/malformed worker result")
    if reply.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError("protocol version mismatch")
    if reply.get("backend") != BACKEND or reply.get("schema_hash") != SCHEMA_HASH:
        raise ValueError("backend/schema mismatch")
    return reply
