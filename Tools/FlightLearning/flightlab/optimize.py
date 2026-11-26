"""Seeded bounded random search; CMA-ES remains a separate future milestone."""
import json
from pathlib import Path
import random

from .evaluate import EVALUATOR_VERSION
from .experiment import run_candidate, VALIDATION
from .protocol import BACKEND, DEFAULT, SCHEMA, SCHEMA_HASH, canonical_hash
from .registry import Registry, atomic_write


def _checkpoint_payload(exp_id, seed, trials, best):
    state = {"experiment_id": exp_id, "seed": seed,
             "completed_candidates": len(trials), "best_candidate_id": best["candidate_id"],
             "trials": trials, "algorithm": "seeded_random_search"}
    return {**state, "integrity_hash": canonical_hash(state)}


def train(data_dir, budget_candidates=32, seed=42, should_stop=lambda: False):
    if budget_candidates < 1:
        raise ValueError("budget_candidates must be positive")
    registry = Registry(data_dir)
    exp_id = "toy-random-" + canonical_hash([SCHEMA_HASH, seed, EVALUATOR_VERSION])[:12]
    checkpoint = Path(data_dir) / "checkpoints" / (exp_id + ".json")
    rng = random.Random(seed)
    try:
        registry.experiment(exp_id, "seeded_random_search", BACKEND, SCHEMA_HASH, seed)
        prior = None
        if checkpoint.exists():
            prior = json.loads(checkpoint.read_text())
            digest = prior.pop("integrity_hash", None)
            if digest != canonical_hash(prior) or prior.get("experiment_id") != exp_id or prior.get("seed") != seed:
                raise ValueError("checkpoint corrupt or incompatible")
        base = run_candidate(registry, exp_id, DEFAULT, origin="baseline")
        best = base
        trials = []
        # Candidate sequence is generated from seed each invocation. Cache preserves
        # evidence on restart; budget can grow without changing earlier candidates.
        for index in range(budget_candidates):
            if should_stop():
                break
            config = {name: round(rng.uniform(low, high), 9)
                      for name, (low, high, _) in SCHEMA.items()}
            result = run_candidate(registry, exp_id, config)
            trials.append({"index": index, "candidate_id": result["candidate_id"],
                           "loss": result["mean_loss"], "feasible": result["feasible"]})
            if result["feasible"] and result["mean_loss"] < best["mean_loss"]:
                best = result
            if prior and index < prior["completed_candidates"] and trials[-1] != prior["trials"][index]:
                raise ValueError("checkpoint does not match immutable evidence")
            if prior and index + 1 == prior["completed_candidates"] and best["candidate_id"] != prior["best_candidate_id"]:
                raise ValueError("checkpoint best candidate mismatch")
            if not prior or index + 1 >= prior["completed_candidates"]:
                atomic_write(checkpoint, json.dumps(_checkpoint_payload(exp_id, seed, trials, best), indent=2))
        # Validation uses separate fixed seeds and does not guide the search.
        base_validation = run_candidate(registry, exp_id, DEFAULT, seeds=VALIDATION, origin="baseline")
        best_validation = run_candidate(registry, exp_id, best["config"], seeds=VALIDATION)
        registry.verify()
        return {"experiment_id": exp_id, "algorithm": "seeded_random_search",
                "status": "PAUSED" if len(trials) < budget_candidates else "COMPLETED",
                "backend": BACKEND, "baseline_train_loss": base["mean_loss"],
                "best_train_loss": best["mean_loss"], "baseline_validation_loss": base_validation["mean_loss"],
                "best_validation_loss": best_validation["mean_loss"], "best_config": best["config"],
                "trials": trials, "checkpoint": str(checkpoint), "coverage": "synthetic physical only"}
    finally:
        registry.close()
