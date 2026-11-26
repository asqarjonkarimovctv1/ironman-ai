"""Small explicit mass/drag thrust fixture, not an Iron Man simulation."""
from dataclasses import asdict, dataclass
import math
import random

from .protocol import BACKEND, DEFAULT, Hello, validate_config

DT = 0.02
MASS = 80.0
GRAVITY = 9.81
MAX_FORWARD = 1600.0
MAX_REVERSE = 2000.0
MAX_UP = 1600.0
DRAG = 0.08

SCENARIOS = {
    "S01": (8.0, 0.0, "hover"),
    "S03": (4.0, 0.0, "boost"),
    "S05": (6.0, 30.0, "brake"),
    "S06": (6.0, 20.0, "release"),
    "S11": (2.0, 0.0, "cut"),
}


@dataclass(frozen=True)
class Tick:
    tick: int
    t_s: float
    x_m: float
    y_m: float
    vx_mps: float
    vy_mps: float
    ax_mps2: float
    ay_mps2: float
    intent: str
    engine_mask: int
    thrust_n: tuple[float, float, float, float, float, float]
    f_forward_n: float
    f_up_n: float
    dt_s: float = DT


def run_episode(scenario, config, seed):
    config = validate_config(config)
    if scenario not in SCENARIOS:
        raise ValueError("SKIP_UNAVAILABLE: toy scenario not implemented")
    duration, vx, intent = SCENARIOS[scenario]
    rng = random.Random(seed)
    # Shared seeded initial offset is a test fixture, fixed before the episode.
    y = 60.0 + rng.uniform(-0.08, 0.08)
    target_y = 60.0
    x = 0.0
    vy = 0.0
    samples = []
    for i in range(round(duration / DT)):
        t = i * DT
        if intent == "boost":
            target_vx = 50.0
        else:
            target_vx = 0.0
        commanded = MASS * config["response_gain"] * (target_vx - vx)
        if intent in ("brake", "release"):
            commanded = MASS * config["brake_gain"] * (target_vx - vx)
        f_forward = max(-MAX_REVERSE, min(MAX_FORWARD, commanded))
        f_up = max(0.0, min(MAX_UP, MASS * (GRAVITY + config["hover_gain"] * (target_y - y) - 1.8 * vy)))
        if intent == "cut":
            f_forward = f_up = 0.0
        # Three foot/palm pairs with a fixed permission mask; no hidden force.
        engines = (f_forward / 4, f_forward / 4, f_forward / 4, f_forward / 4,
                   f_up / 2, f_up / 2)
        ax = (f_forward - DRAG * vx * abs(vx)) / MASS
        ay = (f_up - MASS * GRAVITY - DRAG * vy * abs(vy)) / MASS
        samples.append(Tick(i, t, x, y, vx, vy, ax, ay, intent,
                            0 if intent == "cut" else 0b111111, engines,
                            f_forward, f_up))
        vx += ax * DT
        vy += ay * DT
        x += vx * DT
        y += vy * DT
        if not all(map(math.isfinite, (x, y, vx, vy))):
            break
    return {
        "backend": BACKEND, "hello": asdict(Hello()),
        "scenario": scenario, "seed": seed, "config": config,
        "termination": "duration" if len(samples) == round(duration / DT) else "non_finite",
        "trace": [asdict(s) for s in samples],
    }
