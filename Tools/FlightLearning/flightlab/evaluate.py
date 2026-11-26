"""Versioned toy metric and hard-gate evaluator; invalid samples cannot win."""
import math

from .toy import DT, SCENARIOS

EVALUATOR_VERSION = "toy-eval-1"


def hard_gates(episode):
    trace = episode.get("trace")
    if not isinstance(trace, list) or not trace:
        return ["missing_trace"]
    errors = []
    expected_n = round(SCENARIOS[episode["scenario"]][0] / DT)
    if episode.get("termination") != "duration" or len(trace) != expected_n:
        errors.append("incomplete_episode")
    for i, s in enumerate(trace):
        values = [s.get(k) for k in ("t_s", "x_m", "y_m", "vx_mps", "vy_mps",
                                    "ax_mps2", "ay_mps2", "f_forward_n", "f_up_n", "dt_s")]
        if any(not isinstance(v, (float, int)) or not math.isfinite(v) for v in values):
            errors.append("non_finite_or_missing")
            break
        if s.get("tick") != i or abs(s["t_s"] - i * DT) > 1e-8 or s["dt_s"] != DT:
            errors.append("invalid_clock")
            break
        thrust = s.get("thrust_n")
        mask = s.get("engine_mask")
        if not isinstance(thrust, (list, tuple)) or len(thrust) != 6 or not isinstance(mask, int):
            errors.append("invalid_actuator_telemetry")
            break
        if any(not isinstance(f, (float, int)) or not math.isfinite(f) for f in thrust):
            errors.append("non_finite_thrust")
            break
        if mask & ~0b111111 or any(abs(f) > 1e-7 for j, f in enumerate(thrust) if not (mask & (1 << j))):
            errors.append("forbidden_thrust")
            break
        if s["intent"] == "cut" and (mask != 0 or abs(s["f_forward_n"]) > 1e-7 or abs(s["f_up_n"]) > 1e-7):
            errors.append("cut_violation")
            break
        if abs(sum(thrust[:4]) - s["f_forward_n"]) > 1e-6 or abs(sum(thrust[4:]) - s["f_up_n"]) > 1e-6:
            errors.append("force_accounting")
            break
    return errors


def stop_time(trace, threshold=0.3, dwell=0.2):
    needed = math.ceil(dwell / DT)
    for i in range(len(trace) - needed + 1):
        if all(abs(s["vx_mps"]) <= threshold for s in trace[i:i + needed]):
            return i * DT
    return None


def metrics(episode):
    trace = episode["trace"]
    scenario = episode["scenario"]
    y0 = trace[0]["y_m"]
    out = {
        "altitude_rms_m": math.sqrt(sum((s["y_m"] - y0)**2 for s in trace) / len(trace)),
        "altitude_loss_m": max(0.0, y0 - min(s["y_m"] for s in trace)),
        "altitude_rise_m": max(0.0, max(s["y_m"] for s in trace) - y0),
    }
    if scenario == "S03":
        out["final_speed_mps"] = trace[-1]["vx_mps"]
        out["tracking_rms_mps"] = math.sqrt(sum((s["vx_mps"] - 50)**2 for s in trace) / len(trace))
    elif scenario in ("S05", "S06"):
        st = stop_time(trace)
        out["stop_time_s"] = st  # None means incomplete, never a perfect stop.
        out["stop_distance_m"] = None if st is None else sum(abs(s["vx_mps"]) * DT for s in trace[:round(st / DT)])
        out["reverse_overshoot_mps"] = max(0.0, -min(s["vx_mps"] for s in trace))
        out["forward_impulse_Ns"] = sum(max(0.0, s["f_forward_n"]) * DT for s in trace)
    elif scenario == "S11":
        out["freefall_vy_error_mps"] = abs(trace[-1]["vy_mps"] + 9.81 * trace[-1]["t_s"])
    return out


def evaluate(episode):
    errors = hard_gates(episode)
    if errors:
        return {"status": "FAIL", "reasons": errors, "metrics": {}, "loss": None, "coverage": "synthetic physical only"}
    m = metrics(episode)
    scenario = episode["scenario"]
    if scenario == "S01":
        loss = m["altitude_rms_m"]
    elif scenario == "S03":
        loss = m["tracking_rms_mps"] / 10 + m["altitude_rms_m"]
    elif scenario in ("S05", "S06"):
        if m["stop_time_s"] is None:
            return {"status": "FAIL", "reasons": ["incomplete_stop"], "metrics": m, "loss": None, "coverage": "synthetic physical only"}
        loss = m["stop_time_s"] + 5 * m["reverse_overshoot_mps"] + m["altitude_rms_m"]
    else:
        loss = m["freefall_vy_error_mps"]
    return {"status": "PASS", "reasons": [], "metrics": m, "loss": loss, "coverage": "synthetic physical only"}
