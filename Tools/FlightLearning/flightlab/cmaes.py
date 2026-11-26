"""Bounded covariance matrix adaptation with immutable toy physics evidence."""
import json
import math
from pathlib import Path

import numpy as np

from .evaluate import EVALUATOR_VERSION
from .experiment import run_candidate, VALIDATION
from .protocol import BACKEND, DEFAULT, SCHEMA, SCHEMA_HASH, canonical_hash
from .registry import Registry, atomic_write

VERSION = "cmaes-v1"


def _state_payload(exp_id, state):
    payload = {"experiment_id":exp_id,"version":VERSION,**state}
    return {**payload,"integrity_hash":canonical_hash(payload)}


def train(data_dir, generations=8, seed=42, should_stop=lambda: False):
    if not 1 <= generations <= 1000 or not 0 <= seed <= 2147483647:
        raise ValueError("invalid generation budget or seed")
    names = list(SCHEMA)
    n = len(names)
    lam = 4 + int(3 * math.log(n))
    mu = lam // 2
    weights = np.log(mu + .5) - np.log(np.arange(1,mu+1))
    weights /= sum(weights)
    mu_eff = 1/sum(weights**2)
    cc = (4+mu_eff/n)/(n+4+2*mu_eff/n)
    cs = (mu_eff+2)/(n+mu_eff+5)
    c1 = 2/((n+1.3)**2+mu_eff)
    cmu = min(1-c1,2*(mu_eff-2+1/mu_eff)/((n+2)**2+mu_eff))
    damps = 1+2*max(0,math.sqrt((mu_eff-1)/(n+1))-1)+cs
    chi_n = math.sqrt(n)*(1-1/(4*n)+1/(21*n*n))
    exp_id = "toy-cmaes-" + canonical_hash([SCHEMA_HASH,seed,EVALUATOR_VERSION,VERSION])[:12]
    checkpoint = Path(data_dir)/"checkpoints"/(exp_id+".json")
    registry = Registry(data_dir)
    try:
        registry.experiment(exp_id, VERSION, BACKEND, SCHEMA_HASH, seed)
        base = run_candidate(registry, exp_id, DEFAULT, origin="baseline")
        best = base
        if checkpoint.exists():
            state = json.loads(checkpoint.read_text())
            digest = state.pop("integrity_hash",None)
            if digest != canonical_hash(state) or state.pop("experiment_id",None) != exp_id or state.pop("version",None) != VERSION:
                raise ValueError("CMA-ES checkpoint corrupt or incompatible")
            if state["generation"] != len(state["history"]):
                raise ValueError("incomplete generation checkpoint")
            mean = np.array(state["mean"]); covariance = np.array(state["covariance"])
            p_c = np.array(state["p_c"]); p_s = np.array(state["p_s"])
            sigma = state["sigma"]; history = state["history"]
            rng = np.random.default_rng()
            rng.bit_generator.state = state["rng_state"]
            if state["best_config"] != DEFAULT:
                best = run_candidate(registry,exp_id,state["best_config"])
            if best["candidate_id"] != state["best_candidate_id"] or best["mean_loss"] != state["best_loss"]:
                raise ValueError("checkpoint best differs from trace evidence")
        else:
            mean = np.array([(DEFAULT[k]-SCHEMA[k][0])/(SCHEMA[k][1]-SCHEMA[k][0]) for k in names])
            covariance = np.eye(n)
            p_c = np.zeros(n); p_s = np.zeros(n)
            sigma = .22; history = []
            rng = np.random.default_rng(seed)
        for generation in range(len(history),generations):
            if should_stop(): break
            eigenvalues, eigenvectors = np.linalg.eigh(covariance)
            eigenvalues = np.maximum(eigenvalues,1e-12)
            transform = eigenvectors @ np.diag(np.sqrt(eigenvalues))
            inverse = eigenvectors @ np.diag(1/np.sqrt(eigenvalues)) @ eigenvectors.T
            proposals = []
            for _ in range(lam):
                x = np.clip(mean+sigma*(transform @ rng.standard_normal(n)),0,1)
                config = {k:round(float(SCHEMA[k][0]+x[i]*(SCHEMA[k][1]-SCHEMA[k][0])),9) for i,k in enumerate(names)}
                result = run_candidate(registry,exp_id,config)
                proposals.append((float(result["mean_loss"]) if result["feasible"] else 1e9,x,result))
                if result["feasible"] and result["mean_loss"] < best["mean_loss"]:
                    best = result
            proposals.sort(key=lambda item:item[0])
            old_mean = mean.copy()
            mean = np.sum([weights[i]*proposals[i][1] for i in range(mu)],axis=0)
            y_w = (mean-old_mean)/sigma
            p_s = (1-cs)*p_s + math.sqrt(cs*(2-cs)*mu_eff)*(inverse @ y_w)
            h_sig = float(np.linalg.norm(p_s)/math.sqrt(1-(1-cs)**(2*(generation+1)))/chi_n < 1.4+2/(n+1))
            p_c = (1-cc)*p_c + h_sig*math.sqrt(cc*(2-cc)*mu_eff)*y_w
            rank_mu = sum(weights[i]*np.outer((proposals[i][1]-old_mean)/sigma,
                                                (proposals[i][1]-old_mean)/sigma) for i in range(mu))
            covariance = (1-c1-cmu+c1*(1-h_sig)*cc*(2-cc))*covariance + c1*np.outer(p_c,p_c) + cmu*rank_mu
            covariance = (covariance+covariance.T)/2
            sigma *= math.exp((cs/damps)*(np.linalg.norm(p_s)/chi_n-1))
            sigma = min(max(sigma,1e-4),2.0)
            history.append({"generation":generation,"best_loss":best["mean_loss"],
                            "population":[{"candidate_id":r["candidate_id"],"loss":r["mean_loss"],
                                           "feasible":r["feasible"]} for _,_,r in proposals]})
            state = {"generation":len(history),"mean":mean.tolist(),"covariance":covariance.tolist(),
                     "p_c":p_c.tolist(),"p_s":p_s.tolist(),"sigma":sigma,"rng_state":rng.bit_generator.state,
                     "history":history,"best_config":best["config"],"best_candidate_id":best["candidate_id"],
                     "best_loss":best["mean_loss"]}
            atomic_write(checkpoint,json.dumps(_state_payload(exp_id,state),indent=2))
        base_val = run_candidate(registry,exp_id,DEFAULT,seeds=VALIDATION,origin="baseline")
        best_val = run_candidate(registry,exp_id,best["config"],seeds=VALIDATION)
        registry.verify()
        return {"experiment_id":exp_id,"algorithm":VERSION,"backend":BACKEND,
                "status":"PAUSED" if len(history)<generations else "COMPLETED",
                "generations":len(history),"population":lam,"best_config":best["config"],
                "best_train_loss":best["mean_loss"],"baseline_train_loss":base["mean_loss"],
                "best_validation_loss":best_val["mean_loss"],"baseline_validation_loss":base_val["mean_loss"],
                "history":history,"checkpoint":str(checkpoint),"coverage":"synthetic physical only"}
    finally:
        registry.close()
