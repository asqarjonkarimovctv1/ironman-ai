"""Paired seeded scenarios, immutable evidence, and conservative optimizer loop."""
import json

from .evaluate import evaluate, EVALUATOR_VERSION
from .protocol import BACKEND, DEFAULT, SCHEMA_HASH, canonical_hash
from .registry import Registry
from .toy import run_episode

TRAIN = (42, 119, 251)
VALIDATION = (907, 1601)
SCENARIOS = ("S01", "S03", "S05", "S06", "S11")


def run_candidate(registry, exp_id, config, seeds=TRAIN, scenarios=SCENARIOS, origin="search"):
    candidate_id = registry.candidate(exp_id, config, origin)
    losses = []
    evidence = []
    for scenario in scenarios:
        for seed in seeds:
            existing = registry.get_episode(candidate_id, scenario, seed)
            if existing:
                stored, relpath, expected_hash = existing
                payload = json.loads((registry.root / relpath).read_text())
                if canonical_hash(payload) != expected_hash:
                    raise ValueError("cached trace corrupt")
                result = json.loads(stored)
                cached = True
            else:
                payload = run_episode(scenario, config, seed)
                result = evaluate(payload)
                registry.episode(candidate_id, scenario, seed, payload, result)
                cached = False
            evidence.append({"scenario": scenario, "seed": seed, "status": result["status"],
                             "reasons": result["reasons"], "loss": result["loss"], "cached": cached})
            if result["status"] == "PASS":
                if scenario != "S11":  # semantic hard gate; not an optimization target
                    losses.append(result["loss"])
    feasible = all(x["status"] == "PASS" for x in evidence)
    return {"candidate_id": candidate_id, "config": config, "feasible": feasible,
            "mean_loss": sum(losses) / len(losses) if feasible and losses else None,
            "evidence": evidence, "backend": BACKEND, "coverage": "synthetic physical only"}


def baseline(data_dir, seeds=TRAIN):
    registry = Registry(data_dir)
    exp_id = "toy-baseline-" + canonical_hash([SCHEMA_HASH, list(seeds), EVALUATOR_VERSION])[:12]
    try:
        registry.experiment(exp_id, "baseline", BACKEND, SCHEMA_HASH, 0)
        result = run_candidate(registry, exp_id, DEFAULT, seeds=seeds, origin="baseline")
        registry.verify()
        return result
    finally:
        registry.close()
