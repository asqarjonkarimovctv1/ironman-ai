# IRON MAN V5 — FLIGHT LEARNING AI & LABORATORY
## Codex / independent AI agent uchun master implementation specification

**Platform:** Windows · Unity 6 URP / C# · Python · local-first training laboratory  
**Status:** V4 bilan parallel ravishda boshlanadigan yangi R&D branch. V4 tugashini kutib turish shart emas; haqiqiy controllerga yakuniy integratsiya faqat V4 baseline tasdiqlangach.  
**Asosiy maqsad:** o'yinchi boshqaradigan Iron Man kostyumining uchish sifatini mustaqil simulyatsiya, o'lchash, optimizatsiya va inson bahosi orqali muntazam yaxshilovchi haqiqiy o'rganuvchi tizim.

---

# 0. AGENT UCHUN BOSH BUYRUQ

Sen Claude bajarayotgan V4 flight controller'ni qayta yozish uchun emas, uni kelajakda tajriba orqali takomillashtiruvchi alohida V5 Flight Learning Laboratory'ni implementatsiya qilish uchun ishlayapsan. Faqat roadmap yoki UI mockup tayyorlab to'xtama. Birinchi real ishlaydigan end-to-end learning loop'ni qur, test qil, natijasini ko'rsat va keyingi modullarni ketma-ket qo'sh.

V4 Flight Intelligence — real vaqtda o'yinchining niyatini tushunadigan deterministik planner, pose solver va thrust allocator. V5 Learning AI — offline/isolated muhitda shu tizimning parametrlarini, manevr tanlash usulini va keyinchalik bounded residual policy'ni o'rganadi. U o'yinchi o'rniga avtomatik uchadigan botga aylanmasin. Training'dagi pilot bot faqat tajriba uchun input beradi. Deployment'da o'yinchi nazorati saqlanadi.

Tizim hech qachon faqat bitta reward raqamini ko'paytirishga urinib, kostyumning og'irligi, haqiqiy fizika yoki vizual sifatini buzmasin. Yaxshi harakat degani fizik jihatdan mumkin, boshqaruvga javob beradigan, filmga yaqin va foydalanuvchi yoqtiradigan harakatdir. Natija yaxshilanmasa buni ochiq ko'rsat. O'rganish doimo o'sish kafolati emas.

## 0.1. Mavjud manbalar va qarorlar

Repo'da mavjud bo'lsa quyidagilarni o'qi, bo'lmasa egasidan lokal yo'lni so'ra yoki interfeys qatlamidan boshla:

- `IRON_MAN_V4_CINEMATIC_FLIGHT_INTELLIGENCE.md` — V4 master spec, ayniqsa §1 (film reference), §2 (planner), §3 (wrench), §12–13 (tuning/tests).
- `IRON_MAN_V4_CONTROLS_ADDENDUM.md` — eski controls takliflari. Quyidagi keyin qabul qilingan o'zgarishlar ustuvor.
- `Docs/Suit/V4/ROADMAP.md`, `CURRENT_TASK.md`, `SUIT_CONTROLS.md`, `Docs/Suit/M3/`, `Docs/Suit/P1/`, `Docs/Suit/P2/` — real joriy holat, mavjud bo'lsa.
- `Iron Man - Flying Scenes Compilation HD.mp4` — foydalanuvchi taqdim etgan film kompilyatsiyasi; lokal reference material, repoga qo'shma.

Keyin qabul qilingan controls talablari: Q/E manual roll yo'q; Mouse + A/D automatic bank va yonlama thrust; Shift universal power modifier (havoda o'zi ham travel direction bo'yicha boost, kombinatsiyada joriy intentni kuchaytiradi); X latched engine cut/re-arm; F cut'ni bekor qilmaydi; Alt vaqtincha palms-only; Mouse3 rear view travel reference'ni teskari qilib yubormaydi. Jang tugmalari reserve. Aniq binding va conflict policy uchun eng so'nggi tasdiqlangan V4 repo hujjatlari ustuvor. V5 bu semantikalarni o'zgartirishga vakolatli emas.

Tarixiy [REPORT] raqamlar, haqiqiy baseline emas: M3.0 `b082390`; M3.1 `81a9d5b` da 0–85 m/s 2.75 s; P1 `63a8c95` da C braking 3.26 s, torso −18°, forward impulse 733 N·s (0.25 s dan keyin 160 N·s); P2 `9178cff` da release 35→0 m/s 2.67 s, overshoot 0.11 m/s, altitude +0.06 m, boost initial response 0.11 s. PlayMode 70/70, EditMode 27/28, M12 skip deb xabar qilingan. Bularni V4 final natijasi sifatida hardcode qilma. Har bir build/rig/config uchun yangi baseline o'lcha.

## 0.2. Parallel ishning qat'iy chegarasi

1. `git status`, `git worktree list`, `git branch`, `git rev-parse HEAD` orqali mavjud ishlarni tekshir. Claude va city/environment worktree'lariga tegma. V4 branch'da hech qanday commit, reset, rebase, cherry-pick, format yoki global settings edit qilma.
2. Alohida branch `flight-learning-v5` va alohida worktree yarat (repo tartibi yoki mavjud branch bilan konflikt bo'lsa xavfsiz muqobil nom). V5 worktree uchun alohida Unity Library, Temp, Logs, build output. Ikki Unity jarayoni bitta project directory'ni bir vaqtda ochmasin.
3. Yangi fayllar uchun ownership: `Tools/FlightLearning/`, `Docs/Suit/V5/`, `Assets/FlightLearning/` (yoki repo strukturasiga mos ajratilgan namespace). V4 production controller'larini o'zgartirish hozir taqiqlanadi. O'qish mumkin. Adapter'ni V5 owned faylda yoz. Public API yetarli bo'lmasa interface contract va minimal integration patch taklifini hujjatlashtir, V4'ga avtomatik qo'llama.
4. Agar Unity snapshot bilan ishlash mumkin bo'lmasa, synthetic toy backend orqali pipeline'ni test qil. UI'da katta `SYNTHETIC / V4 NOT CONNECTED` belgisini ko'rsat. Toy physics natijasi suit yaxshilanishi emas. V4 eski snapshot bo'lsa `SNAPSHOT / NOT FINAL` deb belgilansin.
5. V4 final snapshot uchun alohida approved commit + rig/config/schema fingerprint talab qilinadi. Eski candidate config'ni yangi build'ga avtomatik ko'chirma: compatibility audit, baseline va validation qayta ishlasin.
6. Local data va artifacts Git'dan tashqarida. Katta MP4, checkpoints, Unity builds, Python venv, CSV dump, credentials commit qilinmasin. User fayllarini o'chirma. Avval `git diff` va test evidence, keyin V5 branch commit. V4 branch'ga merge faqat alohida tasdiq bilan.

---

# 1. SYSTEM ARCHITECTURE

```text
                       FLIGHT AI LABORATORY
       scenario editor / training controls / review / reports
                                |
                        Experiment Orchestrator
                                |
       +------------------------+------------------------+
       |                        |                        |
    Unity Worker          Reference Dataset       Candidate Registry
  pinned V4 snapshot     pose labels + timing     config / model hashes
       |                        |                        |
    Telemetry ------------ Metric Evaluator ----------- Score Card
       |                        |                        |
       +-------- Hard Constraint Validator -------------+
                                |
                   Optimizer / RL / Preference model
                                |
                 Validation -> Pareto shortlist -> Human review
                                |
              Explicit approved export -> V4 runtime adapter
```

Separate components:

- `ScenarioRunner`: seeded reset, scripted input timeline, fixed physics tick, episode termination.
- `FlightAdapter`: read authoritative telemetry, apply semantic pilot intent, load approved bounded tuning at reset, optional bounded planner action. V5 does not own physics.
- `ExperimentOrchestrator`: run queue, worker lifecycle, retries, pause/resume, resource limits.
- `MetricsEvaluator`: deterministic, versioned per-scenario metrics; no optimization hidden in evaluator.
- `HardGateValidator`: engine permissions, finite values, rig/physics limits and forbidden shortcuts.
- `Optimizer`: ask/tell interface for random search, CMA-ES and subsequent methods.
- `ReferencePipeline`: annotated visual clips and uncertainty masks, not force estimation from movies.
- `PreferenceLearner`: pairwise feedback, interpretable initial score, optional learned ranking.
- `ModelRegistry`: immutable baseline/candidate/checkpoint with provenance, validation, export and rollback.
- `LabUI`: local dashboard, training controls, comparison viewer, user feedback.

Suggested stack: Unity actual simulation, Python orchestration, NumPy/SciPy numerical tools, SQLite, PyTorch only for neural training stages. CMA-ES library or equivalent verified implementation. PPO via compatible ML-Agents / Gymnasium bridge or existing stable implementation; audit installed Unity package and Python compatibility before choosing. Do not assume particular package version or require upgrading V4. Lock actual tested dependencies. No external API or LLM required. No cloud upload. Default local web UI with backend + browser dashboard (e.g. FastAPI and local frontend); reuse existing stack if suitable. Bind to loopback by default, no unauthenticated LAN exposure. Train CLI usable without UI.

## 1.1. Directory proposal

```text
Tools/FlightLearning/
  pyproject.toml
  README.md
  configs/             # experiment/scenario/metric schema, versioned
  flightlab/
    protocol/          # contract and validation
    backends/          # toy, Unity snapshot, replay
    scenarios/
    metrics/
    constraints/
    optimize/
    rl/
    references/
    preferences/
    registry/
    orchestration/
    dashboard/
  tests/
Assets/FlightLearning/
  Runtime/             # adapter in own assembly
  Training/            # scene/runner; not production gameplay
  Tests/
Docs/Suit/V5/
  MASTER_SPEC.md
  ARCHITECTURE.md
  ROADMAP.md
  CURRENT_TASK.md
  STATUS.md
  INTEGRATION_CONTRACT.md
  REWARD_SPEC.md
  REFERENCE_INDEX.md
  DECISIONS.md
  KNOWN_ISSUES.md
```

Keep generated runs in configurable external folder such as `%LOCALAPPDATA%/IronManFlightLab/` or user-selected SSD. Document paths. Do not require administrator rights. Store actual runtime versions and dependency lockfile; one launch script for Windows PowerShell, one setup command, clear errors if missing dependencies.

---

# 2. UNITY SIMULATOR CONTRACT

## 2.1. Simulation ownership

The only authoritative forces are V4 repulsors, gravity, real aero and contact. Training adapter may reset scene at episode start and set initial test conditions (position, rotation, velocity, mass perturbation if supported) only through explicit test fixture. After episode begins, never write Rigidbody position/velocity/rotation to win reward. No additional force or torque, invisible altitude hold, geometry cheating, changed engine permissions, manual collisions disabled, reward-dependent time scaling. Read-only telemetry during episodes. All actual gameplay logic must be the same production controller path in authoritative validation.

Prefer a dedicated headless player build to Editor compilation per trial. `-batchmode -nographics` when supported. Training scene minimal (ground, obstacles, landing pad, optional wind/load fixtures); full gameplay city for final validation only. Scene reset must clear physics/controller state, integrators, plan cache, RNG, actuators, engine permissions and contact history. Settling phase before measurement documented. Do not rebuild Unity per parameter vector. Load validated config at episode reset and hold it fixed during episode. Rendered replay is a separate worker/task, not required for every trial.

Physics cadence: use actual snapshot fixed dt (V4 spec default 0.02 s if existing). Policy decisions initially 10–20 Hz, fast allocation every physics tick. Do not change dt to fake responsiveness. Simulated seconds vs wall-clock seconds separate. Faster-than-real-time headless allowed only if identical integration semantics and measured parity. PhysX may differ between machines; same-build same-seed reproducibility within documented tolerances, not bitwise guarantee. Reset and deterministic input playback tests.

## 2.2. Protocol

Choose local TCP with framed messages or existing Unity/Python ML-Agents transport. Begin with newline-delimited JSON command/control plus batched typed telemetry (JSONL / binary / Parquet as performance requires). Version all schemas; units and frames explicit. Avoid sending full skeleton/mesh every tick; use summary and optional per-episode full trace. Timeouts use monotonic clock; episode results atomic. Use run ID and worker ID to reject stale replies. No unsafe pickle/untrusted model deserialization.

```text
HELLO -> capabilities, protocol_version, build_sha, controller_sha,
         rig_hash, physics_config_hash, parameter_schema_hash, dt,
         supported_scenarios, supported_observation/action_fields
RESET -> run_id, episode_id, scenario_id, seed, candidate_id,
         config, initial_condition, input_timeline
STEP / RUN_EPISODE -> semantic intent or fixed scenario script
OBS -> tick/time, state, actual applied forces, constraints, events
RESULT -> termination, summary, trace_path/hash, wall_ms, sim_seconds
CANCEL -> stop episode at controlled boundary; mark canceled
SHUTDOWN -> flush and close worker
```

`RESET` may fail unsupported config/rig; report unavailable, not poor reward. Stale or malformed result invalidates episode. Repeated worker crash quarantines candidate and worker; distinguish controller failure, infrastructure error, cancellation. Do not train on corrupted samples as success.

## 2.3. Observation vector and trace

Authoritative per-tick state (capability-negotiated):

- SI position, world velocity, angular velocity; body quaternion; target travel and look directions; body-relative velocity.
- Gravity, mass, center of mass, inertia; ground distance and normal; contact flags/impulse; wind/drag force if supported.
- Semantic input, boost/brake/vertical/turn intent, reverse view, mode, armed latch and engine permission mask.
- Six actual thrust N, nozzle direction and world position, engine max available, saturation, health, current/spool state.
- Desired/achieved force and torque, normalized residuals, planner candidate ID, target vs actual pose, fallback reasons.
- Joint positions/angles/rates, mechanical limit and armor collision flags, head error, aero plate angles and actual aero contribution.
- Controller/allocator/planner CPU time; physics dt; non-finite state flags.

For neural observations convert to body frame where useful, use quaternion or continuous rotation representation rather than wrapped Euler discontinuity. Preserve travel/world-up references. Normalize with fixed config scales (speed 90 m/s, accel 25 m/s², force m*g, torque m*g*lever, actual joint ranges) as initial choices; document clipping and missing masks. No privileged future inputs or test outcome in policy observations. Save normalization stats with model. No training data from holdout for normalization/model fitting.

## 2.4. Action tiers (strictly staged)

A. **Parameter optimization**: bounded normalized configuration vector, fixed per episode. E.g. planner cost weights, command response, capture time, pose preference weights, bank blend, dwell, drag compensation gains. Actual whitelist derived from V4 tunable schema. No mass/gravity/engine max/joint limits tuning unless separate explicitly approved design experiment; never optimize validation thresholds.

B. **Candidate ranking**: learned scores/priors for V4-generated feasible maneuvers. V4 still rejects infeasible and executes real controller. Learn which valid candidate to prefer, not raw force.

C. **Bounded residual policy** (optional after A/B): small corrections to allowed planner parameters or pose targets; action filtered/clamped by V4 actual geometry. Initial residual cap ±10% of approved parameter span, joint target offsets ≤5° where validated; action rate 10–20 Hz. No direct root pose, velocity, raw motor override, hidden auto-hover, or ignoring user inputs. If safety shield clamps often, log and reject poor policy.

D. Raw end-to-end torque/thrust RL is **not part of initial deployment**. It may be studied only in an explicitly approved isolated research phase with full actuator constraints and independent validation. Never replace V4 fallback.

---

# 3. TRAINING SCENARIOS — WHAT THE AI PRACTICES

A scenario is a frozen manifest: ID/version, build capability, starting state, terrain, input timeline with timestamps in simulation time, seeds, success/termination rules, metrics, maximum duration, optional disturbance. Script controls are synthetic pilot input, not force injection. Every candidate gets identical scenario and seed set in comparisons.

| ID | Scenario | Initial conditions / inputs | Key metrics |
|---|---|---|---|
| S01 | Stable hover | 10–60 sim seconds, no movement in Assisted | drift, altitude RMS, angle/rate jitter, thrust effort |
| S02 | Precision move | hover, W/A/D/Space pulse at several durations | latency, target tracking, stop overshoot |
| S03 | Airborne boost | hover, W+Shift / Shift only | response, 0→30/60/85, useful thrust |
| S04 | Universal boost | A/D/S/Space/Ctrl + Shift, direction changes | correct direction, lateral/vertical accel, stability |
| S05 | C brake | 30/60/85/90 m/s, camera forward/side/back | time, distance, positive impulse, torso/limb pose |
| S06 | Release brake | 35 m/s, release Assisted input | stop time, residual drift, altitude, comfort |
| S07 | Bank turn | 10/30/60/90 m/s, mouse 45/90°, A/D support | heading, radius, speed retention, bank, jerk |
| S08 | Reversal | ±180° command, various speeds | trajectory, time, retained speed or feasible decel |
| S09 | Continuous blend | boost→turn→brake→climb, interrupted commands | latency, no forced hover, plan switching |
| S10 | Rear view | Mouse3 at 10/30/60/85 m/s, hold/release | unchanged intent, trajectory, neck/armor validity |
| S11 | X cut | 50/100 m starting height, coast/freefall | zero force, gravity curve, no speed clamp |
| S12 | Palm catch | X then Alt at several heights/speeds | palms-only, arrest envelope, recovery |
| S13 | Landing | soft/fast/hard profiles, rooftop, variable descent | contact speed, impulse, penetration, pose |
| S14 | Aero brake | panels available / jammed, C vs Shift+C | real drag gain, no fake aero, pose and stop |
| S15 | Robustness | actuator health, known loads, wind, perturbations | tracking, constraints, fallback |
| S16 | Walk/takeoff | existing ground locomotion and W+Shift/F | no regression, no unexpected sprint |
| S17 | Input safety | X/Alt/F/Shift/Mouse3, focus loss, opposite axes | exact permission and input semantics |
| S18 | Long mixed flight | seeded 60–120 s input script | drift, fallbacks, oscillation, runtime cost |
| S19 | Payload | supported external load and COM shift | robustness and actual load response |
| S20 | Supersonic | only after V4.X passes separate gate | real high-speed aero, collision and control |

Start S01/S03/S05/S06/S07/S11/S17 in minimal supported backend; add capabilities progressively. Unsupported scenarios = SKIP_UNAVAILABLE, never passed. X cut and deliberate Direct crash are not failed simply because falling occurred; evaluate the requested semantics and actual force. Separate intentionally impossible/fault scenarios from achievable goals. No hidden auto-rescue during X/Direct.

Curriculum: easy clear-air low speed -> normal maneuver -> mixed inputs -> wind/damage/terrain -> difficult recovery. Do not remove easy scenarios from regression. Domain randomization only around explicitly allowed test conditions (e.g. ±5% mass / ±10% aerodynamic coefficient if V4 supports it, wind range chosen from actual game). Randomize test environment, not candidate ability to cheat. Log sampled values. Split by scenario variants and seeds into train (~60%), validation (~20%), sealed holdout (~20%); additionally hold out entire maneuver variants so near-duplicate seeds do not dominate. Same splits for candidate comparisons; final holdout not used for tuning. If repeated holdout feedback drives optimization, rotate a fresh sealed set.

---

# 4. HOW AI KNOWS GOOD FROM BAD — EVALUATION

## 4.1. Hard gates first (non-negotiable)

Fail candidate if it violates any mandatory invariant during applicable scenarios: non-finite simulation, forbidden engine thrust, unauthorized velocity/rotation/force injection, mechanical limit beyond measured numerical tolerance, rigid armor intersection beyond validated tolerance, invalid state/telemetry, hidden hover with X, input semantics regression, unapproved changes to rig/physics limits. Test these both via runtime trace and source/config ownership checks; telemetry alone cannot prove no hidden force. Check production V4 invariants and regression suite before deployment. A required gate unavailable due to V4 unfinished => candidate provisional only, not deployable.

Use distinct `PASS`, `FAIL`, `SKIP_UNAVAILABLE`, `INFRA_ERROR`, `CANCELED` states. Gate violation is not simply −100 reward that can be offset by other gains. Feasible candidate set comes first; scoring within that set. Contact constraints scenario-dependent: deliberately commanded hard landing/freefall not same as unintended ground collision in Assisted hover.

## 4.2. Physical metrics (exact definitions)

All windows anchored to input events, same fixed dt. Save raw values and units before normalizing.

```text
response_time = first t >= input_t where projected net acceleration increment
                exceeds fixed calibrated threshold for 3 consecutive ticks
stop_time     = first time speed <= 0.3 m/s for >= 0.2 s after brake
                (horizontal or full vector as scenario defines)
stop_distance = integral ||v_horizontal|| dt until stop_time
forward_impulse = integral max(0, dot(F_repulsors, v_hat_horizontal)) dt
                over brake interval (N*s; exclude near-zero speed direction)
reverse_overshoot = max(0, -min(dot(v_horizontal, initial_travel_hat)))
altitude_loss = max(0, initial_y - min(y(t)))
altitude_rise = max(0, max(y(t)) - initial_y)
turn_retention = speed_at_heading_capture / initial_speed
turn_radius_instant = speed^2 / max(normal_acceleration, epsilon)
tracking_error = RMS(||v - feasible_target_v||)
attitude_jitter = RMS(high_pass(body_angular_velocity))
limb_jitter = RMS(high_pass(joint_angular_velocity))
jerk = (a(t) - a(t-dt)) / dt, report p95 and RMS
wrench_error = normalized RMS(force_residual, torque_residual)
thrust_effort_proxy = integral sum_i (T_i / max_i)^2 dt
```

Report commanded vs attainable target separately: do not let controller reduce its own target to improve tracking score. For requested turn, report heading completion and time alongside speed retention; never reward going straight. For stop, unfinished timeout is censored/fail for that scenario, not zero distance. Power proxy is not real Joules without calibrated power model. CPU p50/p95/max measured separately on comparable build hardware. Jitter filter cutoff/metric window fixed in reward spec; do not penalize intended maneuver itself. Measure ascent/landing via correct vertical convention. Collision and engine masks are hard gates, not negotiable.

## 4.3. Initial target table (game design tuning, not measured film physics)

| Metric | Target | Initial unacceptable anchor / note |
|---|---|---|
| Boost first response | ≤0.2 s | 0.7 s; calibrate acceleration threshold on baseline and freeze |
| 0→85 m/s boost | ≤3.0 s | 4.2 s; preserve V4 if better |
| C brake at 85 m/s | ≤2.5 s | 4.5 s; report feasibility, don't force unsafe improvement |
| Brake positive impulse | as close to 0 as feasible | 1320 N·s historical, distinguish entry and after 0.25 s |
| Brake sustained backwards torso tilt | 10–25° reference region | >60°; transition separately; do not mandate tilt when not needed |
| Brake reverse overshoot | ≤0.5 m/s | 1.0 m/s |
| C natural settle, when appropriate | 0.2–0.8 m | no reward for artificially sinking; near ground use clearance |
| Assisted release 35→0 | ≤2.5 s | 6 s; current historical 2.67 s acceptable provisional |
| Assisted release altitude change | ≤0.15 m | >1 m |
| Hover stability / turn retention | calibrated from pinned baseline | define scenario-specific bands; no arbitrary canon |
| CPU p95, runtime controller | ≤2 ms V4 design target | hardware dependent; no per-tick spikes from policy |

These are initial calibration values, not universal thresholds. Freeze reward version before comparison. Hard limits from actual rig and engine semantics separate. For every new target justify by baseline, film observation or design decision. If physical constraints make target unattainable, mark gap and show tradeoff rather than loosening tests silently.

## 4.4. Normalize and aggregate

For lower-is-better metric with good threshold g and poor anchor b>g:

```python
score = clip((b - measured) / (b - g), 0.0, 1.0)
```

For higher-is-better use inverse orientation. For target interval, score 1 inside acceptable band and decay outside by fixed scales. Avoid unbounded reward for excessive acceleration or sinking. Missing metric is explicitly N/A; if required, candidate remains provisional. Do not substitute 1 or 0 silently. Report coverage. Use a frozen weights config per scenario; optional missing metrics may be renormalized only for diagnostic score with explicit coverage and no comparability to complete score.

Initial overall score components (sum exactly 100):

| Component | Weight | Meaning |
|---|---:|---|
| Physical maneuver performance | 30 | completion, acceleration, stop, radius, effort |
| Cinematic reference agreement | 30 | pose, phase timing, motion transitions |
| Player control fidelity | 20 | latency, tracking, input semantics, no undesired drift |
| Stability & robustness | 10 | hover, jitter, disturbances, held-out failure rate |
| Human preference | 10 | calibrated pairwise feedback model or human ratings |

Human preference or film data may be absent early. Show e.g. `PHYSICS PROVISIONAL (60/100 weight coverage)` and raw component scores; never call incomplete score cinematic or comparable to full score. Keep separate objective vector, Pareto frontier and worst-case scenario. No single average can hide a failing brake or hover. Define per-scenario metrics weighted within component, then aggregate by scenario family so long hover doesn't drown rare maneuvers. Use confidence intervals via paired seeds/bootstrap or adequate repeated trials; no false precision. Report median, worst-case/p10 or lower-tail mean. Candidate comparison uses same scoring version, build, initial states, seeds and dt.

Promotion objective: hard gates pass; key scenario performance no worse than baseline beyond frozen non-inferiority tolerance (example 5% relative or metric-specific absolute margin), robust validation improvement (initial practical threshold ≥2 score points on complete comparable scale or meaningful Pareto improvement), no unapproved visual regression; user approves. Confidence too weak => more validation or keep baseline. Do not demand score increase every episode.

## 4.5. Reward shaping for optional RL

Separate final evaluator from training reward. A potential step reward may use improvement in tracking/pose progress, small effort/jerk costs, and terminal success bonus; fixed episode time penalty only if completing faster is meaningful. Hard violation terminates training episode with failure and shield, cannot be canceled by high score. Do not penalize fall in intended X freefall. Avoid reward hacking: spinning to collect turn reward, slowing to make stability easy, pausing to avoid collision, dragging out episode, chasing own target, exploiting reset, disabling motors to save power. Unit tests for deliberately bad traces. Do not let learned reward become the only promotion criterion.

---

# 5. LEARNING ALGORITHMS — IMPLEMENT IN ORDER

## 5.1. Baseline, random search, sensitivity

First prove training pipeline actually works using known optimum in synthetic backend. Then pinned Unity snapshot. Start with 6–12 whitelisted continuous parameters rather than hundreds. Parameter manifest includes ID, unit, default, lower/upper, scale transform (linear/log), applicable maneuvers, dependencies, rationale. Encode normalized z in [0,1]; decode to physical units, validate cross-field constraints. Keep baseline always among candidates. Sample 24–48 candidates via seeded random or Latin hypercube (initial budget, adjustable); compare to baseline on same train scenario subset. Use sensitivity plots to find influential parameters. Categorical maneuver options handled separately, not coerced into continuous CMA-ES dimensions.

Initial algorithm should be capable of improving real cost, not generating random numbers and calling it learning. Synthetic fixture with known optimum must demonstrate convergence across ≥3 seeds and fail if evaluator is broken. No hardcoded progress curve. If Unity candidate scores fail to improve, report actual result.

## 5.2. CMA-ES bounded optimization

Use ask/tell optimizer interface, compatible CMA-ES library with versioned RNG/state. For d continuous dimensions, population starting point `4 + floor(3*ln(d))`, tune by measured simulation cost; typical 10–16 for small initial vector. Start around baseline with normalized sigma ~0.10–0.20. Use bounded transform or library constraint handler, not silent out-of-range values. A generation:

```python
while budget.remaining() and not stop_requested():
    candidates = optimizer.ask()
    for z in candidates:
        config = decode_and_validate(z, schema)
        if not config.valid:
            record_invalid(z, reason=config.reason)
            continue
        results = run_paired_scenarios(config, train_manifest)
        metrics = evaluator.compute(results)
        gates = validator.check(results, config)
        register_trial(config, results, metrics, gates)
    fitness = rank_feasible_first_then_objectives(candidates)
    optimizer.tell(candidates, fitness)  # consistent loss convention
    save_checkpoint_atomically()
    shortlist = update_pareto_frontier()
    periodically_validate(shortlist, validation_manifest)
```

For optimizer APIs requiring scalar loss use fixed bounded infeasible ranking above worst feasible loss, never allow infeasible to win promotion. Infrastructure errors retry limited times; don't treat them as physics failures or silently discard a poor trial. Preserve ordering for reproducibility. Use cache key `(build_hash, rig_hash, config_hash, scenario_version, seed, evaluator_version)`; a cache hit reuses evidence, never pretends a new simulation was executed. Pareto archive tracks tradeoffs (fast stop vs pose vs stability). Early terminate only hard fail/time budget/known impossible, not because a promising alternative appears. Stop if max episodes/wall time reached, no meaningful validation gain for N generations (initial 5–10), or user pauses. Checkpoint every generation and resume with RNG state.

Use two-stage evaluation: small cheap screening scenario set -> wider train/validation scenario family -> sealed holdout once shortlisted. Screening results not evidence of general improvement. Never select only a single lucky seed. Important scenarios (X, masks, hover, ground takeoff) run as short smoke tests before expensive candidates.

## 5.3. Learned maneuver selection (V4 planner remains owner)

Collect dataset from V4 planner: state features, feasible candidate list, predicted metrics, selected candidate, executed action, realized outcome after short horizon (0.3–0.6 s) and episode result. Keep candidate IDs and geometry/version. Offline ranking model learns to estimate outcome/relative utility for feasible candidates; start simple gradient-boosted trees or small MLP, compare against V4 fixed cost. Label from **real executed** candidate outcomes. Counterfactuals need branched simulation from reproducible reset/replayed prefix or validated snapshot; do not label unexecuted candidates as if their predicted outcome were actual. Collect alternative outcomes by scripted exploration in lab only.

Candidate features: speed, direction error, available lateral/vertical force, torque reserve, altitude/clearance, current and proposed joint state, candidate predicted stop/turn/pose quality, engine mask, previous candidate dwell. Output score + uncertainty/confidence. Train on grouped episode splits. At runtime model may rank only feasible candidates; if out of distribution or uncertainty high use V4 scoring. Check inference budget (initial ≤0.2 ms p95 on target CPU, measured). Learned ranker must beat baseline actual executed validation, not just classification accuracy.

## 5.4. Reinforcement Learning (optional after parameter/ranker gates)

Use PPO or other proven continuous/discrete policy implementation. Start with bounded residual actions (tier C), never unrestricted motor control. Environment exposes semantic intent, state and candidate actions; random pilot scripts prevent agent learning to ignore player. PPO example starting configuration, not final:

- Observation normalized and masked; 2 hidden layers × 128 units, tanh/ReLU based on tested implementation.
- Policy interval 0.05–0.10 s; physics tick unchanged.
- Learning rate 3e-4, gamma 0.99, GAE lambda 0.95, clipping 0.2, rollout 1024–2048 policy steps, minibatch 64–256, 3–10 epochs. Tune by sample efficiency and numerical stability, not fixed promise.
- Training can use stochastic action; deployment deterministic mean/argmax as appropriate. Freeze exploration in gameplay.
- Reward computed from commanded trajectory progress, stable feasible action, film pose references when available. Use independent terminal metrics and hard shield. Distinguish truncation (time limit) from terminal failure for value bootstrap.
- Save checkpoint with policy, normalization, optimizer state, reward version, seeds and environment build. Train multiple seeds and compare median/worst, not cherry-picked best training graph.

Benchmark CPU/GPU: tiny MLP may be faster on CPU, RTX 3060 not automatically accelerate Unity physics. Use GPU when measured benefit. If PPO cannot outperform simpler CMA-ES/ranking, keep simpler method. AI label does not require forcing a neural network into production.

---

# 6. FILM REFERENCE DATASET — CINEMATIC LEARNING

## 6.1. Source and limitations

V4 master §1 records observations and hypotheses from the user video. Metadata: 1280×720, 24000/1001 fps, 17,905 frames, ~746.79 s. Prior review decoded every frame, visually sampled across timeline and reviewed selected sequences densely; not every frame independently visually labeled. Do not claim film-derived exact Newton, speed, 3D joint angles or true camera trajectory. Film edit, motion blur, visual effects and lens perspective obscure mechanics. Use actual presentation timestamps (PTS), not assumptions about constant frame count when new media differs.

Read R01–R15 of V4 spec. The following initial seed clips are imported as *annotation tasks*, not automatically verified 3D motion capture:

| Reference | Approximate interval in provided file | Annotation focus |
|---|---|---|
| R01 rapid aero brake | 01:56.283–01:58.160 | arms opening, back plates, upright transition, palms/legs |
| R02 heavy landing | 01:06.692–01:09.2 | orientation change, palm/foot jets, contact uncertainty, knee compression |
| R03 backs-up/side cruise | 06:21.715–06:24.2 | body orientation separate from travel/view |
| R04 water brake→climb | 06:49.409–06:52.1 | continuous blending, natural settle, climb |
| R05 asymmetric brake | 11:40.617–11:42.452 | independent limb motion, one knee forward, torso upright |
| R06 bank→boost | 12:05.391–12:06.351 | turning and acceleration overlap |
| other R07–R15 | import exact intervals from V4 master | takeoff, load, recovery, faults, additional sequences |

R01: frame 2806→2817 = 11 frame intervals ≈0.459 s; 2806→2820 ≈0.584 s. This is observed pose transition, not stopping time. R02: palm-side bright flow at frame 1611 and foot-side bright flow at 1621, ≈0.417 s apart; contact hidden by dust, uncertain. Record visible emission events only, not motor throttle percentage.

## 6.2. Annotation pipeline

1. Import local video path, compute SHA-256, store metadata. Do not distribute raw movie or upload to external services. User's local path and derived annotation data only.
2. Clip ranges, detect shot cuts with image difference or manual marker, verify boundaries. Never interpolate poses across cuts. Frame viewer stepping forward/back one frame (41.7 ms nominal). Show timecode and frame index.
3. Annotate maneuver type, phase labels (entry, powered motion, capture, recovery), visible silhouette, head/torso relative direction, joint landmarks (shoulder/elbow/wrist/hip/knee/ankle), limb asymmetry, aero plate state, visible jets, contact confidence, camera view category.
4. Optional local pose estimation assists annotation. Armor, occlusion and unusual flying orientations make normal human keypoint models unreliable. Save confidence and allow manual correction. Never treat unknown/missing keypoints as exact positions. If 3D reconstruction attempted, document camera assumptions, scale ambiguity and uncertainty. Do not require paid APIs or massive model training.
5. Save versioned annotation JSONL with source hash, clip, PTS, frame, label, visible mask, confidence, annotator, camera/cut ID. Allow import/export and manual editing. Frame annotations should be reusable by V4 visual review.

```json
{"reference_id":"R01","frame":2812,"pts_s":117.284,"shot_id":"manual_pending","phase":"brake_entry","labels":{"arms":"open","palm_emission":"visible_both","torso":"transitioning"},"keypoints_2d":null,"confidence":{"phase":0.7,"3d_pose":0.0},"status":"needs_review"}
```

Example record uses historical V4 observation; not new measured 3D label. Store actual decoder PTS once imported.

## 6.3. Pose similarity and imitation

First use interpretable descriptors (torso tilt band, knee/hip relative configuration, asymmetry, phase duration, limb movement ordering) and compare with Unity joint trace rendered from comparable side/front/rear camera. For manually verified 2D joints, project simulated 3D skeleton through comparable camera, normalize by torso scale/translation, compare visible points only. Use robust distance (Huber) weighted by confidence and valid joints. No pixel-perfect matching across different suit models/lighting. Pose difference is not proof of different forces.

```text
pose_cost = sum_j confidence_j * Huber(distance_j / scale)
            / max(sum_j confidence_j, epsilon)
phase_cost = weighted difference in phase duration and event ordering
cinematic_cost = w_pose * pose_cost + w_phase * phase_cost
                + w_motion * transition_quality_cost
```

For matching varying duration, constrained dynamic time warping or phase-aligned comparison; cap time warp (initial ±20% of reference phase length where meaningful) and score timing separately so slow motion cannot fake a good pose. Compare the same maneuver context, not every pose to every frame. A stationary symmetric hover is not penalized for lacking cinematic asymmetry. Missing reference coverage is N/A, not learned from fabricated targets.

Behavior cloning only after reliable state/action demonstrations exist (e.g. simulated expert policy or manually labeled feasible planner candidates). A film image sequence alone contains no ground-truth control actions or physics. Do not train a raw motor policy directly on movie pixels and claim it learned film physics. Film descriptors guide preference/reference loss; actual forces and constraints remain Unity authority.

---

# 7. HUMAN PREFERENCE LEARNING — USER TEACHES THE AI

User sees two gameplay replays A/B from identical initial state and input sequence. Hide algorithm identity and randomized side ordering (avoid bias). Same camera, FOV, lighting, playback speed, no marketing edits. Can switch front/side/rear, real time / 0.25×, debug overlay optional. User chooses A, B, equal, neither, or skip. Separate tags: awkward L pose, too much arm movement, weak boost, unnatural stop, too light landing, good weight, good turn, camera issue, etc. Allow free text. Store scope (maneuver, rig/build, user preferences version), not personal profile beyond project feedback.

Start with direct votes and transparent feature weights. Don't demand dozens of labels before first use. Once enough diverse labels exist (initial goal ≥50–100 useful comparisons, not a guarantee), train regularized Bradley–Terry logistic ranking model:

```text
P(A preferred over B) = sigmoid(w · (features_A - features_B))
loss = -y*log(p) - (1-y)*log(1-p) + lambda*||w||²
```

Use y=1 for A, 0 for B, 0.5 for equal if appropriate; `neither` is separate rejection and tag, not arbitrary tie; skip excluded. Features include physical performance, pose descriptors, smoothness and user control fidelity. Split comparisons by clip/scenario group so same clip cannot leak into both train and test. Report held-out ranking accuracy/calibration and uncertainty. If insufficient labels or poor accuracy, show direct preference only and keep preference model disabled. Do not overwrite previous votes; corrections are versioned.

Active learning: prioritize pairs with high predicted uncertainty, diverse maneuvers and feasible Pareto alternatives; do not repeatedly ask about near-identical clips. Keep number of requests user-controlled. A user-preferred but hard-invalid candidate cannot be exported. A valid style preference may trade small physical performance for much better visual quality if within accepted non-inferiority bounds and user confirms. Keep physical score independent from subjective preference.

---

# 8. FLIGHT AI LABORATORY — ACTUAL UI, NOT MOCKUP

Build a usable local dashboard with coherent dark professional interface, readable text, restrained color, realtime data. A functional CLI must also exist. Avoid spending initial milestones on cosmetic polish instead of real learning. UI must show source of values: toy, replay, Unity snapshot, final V4. No dummy successful episodes.

### Dashboard / overview

- Active build hash, rig/config fingerprint, simulation backend, status, training mode, scenario, elapsed wall time and simulated time.
- Start / pause / resume / stop; budget controls (episodes, minutes, worker count, disk cap). Stop safely terminates/marks current work, checkpoints completed generation.
- Actual completed/failed/skipped/invalid trials, valid candidate count, best validation vs pinned baseline, score coverage, pending human review.
- Curves: trial metrics, train vs validation, best verified checkpoint, per-family score, constraint failures; raw value tooltip. No fabricated growth line.

### 3D review and replay

- Real Unity worker replay (captured or launched separately) with play/pause, seek, step, 0.25×/1× speed, synchronized telemetry. Do not render every headless training episode. Use same-build deterministic replay; if diverges show mismatch. Optional schematic preview for toy backend marked clearly, not substitute for actual suit visualization.
- Inspect six thrust traces, pose angles, acceleration, actual trajectory, desired/achieved wrench, altitude, speed, bank, contact, per-engine mask. Compare A/B with synchronized time cursor.
- Human vote and reason tags, queued review tasks, reference clip viewer with annotations.

### Experiments / settings

- Create experiment from whitelisted parameters and scenario manifest, see initial/default/range and units. Select backend and pinned build. Run baseline, optimizer, validation and optional RL. Export raw CSV/JSON + charts.
- Registry: immutable candidates, hyperparameters, scores, evidence, promotion gates, model files. Candidate detail shows failed scenarios and why algorithm selected it. Replay exact config.
- Export candidate only after explicit approve action and successful gate; preview exact diff/affected params. No silent live gameplay deployment. Rollback to known-good baseline.
- Data management: configurable disk cap, retention policy, show size, delete disposable runs only with user confirmation; preserve approved checkpoints and raw evidence needed for audit.

Suggested navigation: Overview / Training / Scenario Library / Flight Replay / Film References / Human Review / Models / Settings. No inactive buttons disguised as functionality. Features not implemented yet clearly marked unavailable.

---

# 9. STORAGE, PROVENANCE, REPRODUCIBILITY

SQLite (WAL where appropriate, single writer or robust transaction strategy) for metadata, files for traces/replays/checkpoints. Suggested tables:

```text
builds(id, commit_sha, unity_version, rig_hash, physics_hash, schema_hash, artifact_path)
scenarios(id, version, manifest_hash, family, split, payload_json)
experiments(id, build_id, algorithm, reward_version, seed, budget_json, status, created_at)
candidates(id, experiment_id, parent_id, config_json, config_hash, status)
episodes(id, candidate_id, scenario_id, seed, state, termination, sim_s, wall_s, trace_hash, trace_path)
metrics(episode_id, metric_id, value, unit, valid, evaluator_version)
gates(candidate_id, gate_id, status, reason, evidence_path)
preferences(id, candidate_a, candidate_b, scenario_id, choice, tags_json, review_version)
artifacts(id, sha256, type, path, created_at)
promotions(id, candidate_id, target_build_id, status, approved_at, previous_id, manifest_path)
```

Use schema migrations. Immutable manifests and actual timestamps. Episode write transactional; partial result marked interrupted. Unique run IDs and hash-based duplicate prevention. File references validated against lab root; do not trust arbitrary executable paths from imported manifests. Model artifacts local, no unsafe deserialization. Store seeds for Python/NumPy/optimizer/Unity and PyTorch when used; note hardware nondeterminism. Resume from last valid checkpoint. Unit test corruption, duplicate IDs, stale replies, cancellation and worker timeout.

Example CLI contract (adapt implementation names, document actual commands):

```powershell
flightlab doctor
flightlab init --data-dir D:\FlightLab
flightlab baseline --backend toy --scenario-set smoke --seed 42
flightlab train --backend toy --algorithm cmaes --budget-episodes 120 --seed 42
flightlab dashboard --host 127.0.0.1
flightlab register-build --manifest path\to\snapshot.json
flightlab baseline --build <id> --scenario-set core
flightlab train --build <id> --algorithm cmaes --workers 1 --budget-episodes 300
flightlab validate --candidate <id> --split validation
flightlab export --candidate <id> --output path\to\candidate-package
```

Commands above are proposed interface, not already installed tools. Implement only commands backed by real functionality and update README accordingly. CLI `doctor` checks dependencies, Python interpreter, GPU availability, free disk, Unity build and protocol compatibility; no fake successful check when absent.

---

# 10. PERFORMANCE & PARALLEL WORK ON USER PC

Target machine as reported: Windows, i7-14700, RTX 3060 12 GB, 32 GB RAM, ~512 GB SSD. Verify actual resources at runtime. Claude is running Unity tests on same machine, so avoid starving CPU or locking system. Start one headless worker, low priority, configurable CPU affinity/thread limits if useful, max wall time and memory/disk budget. Default no training until user explicitly presses Start. When Claude is actively testing, prefer pause or one lightweight toy worker only, not multiple Unity instances. User must be able to stop worker tree safely; do not kill unrelated Unity/Codex/Claude processes. No automatic OS startup or background tasks without user opt-in.

Measure episodes/sec, simulated seconds per wall second, CPU/RAM/GPU/disk, worker stalls, p50/p95 episode time. Increase workers one at a time only after throughput and responsiveness benchmark. Initial disk budget configurable 5–10 GB for lab artifacts (Unity worktree/build/cache may consume additional space; preflight free disk and show estimate). Store compact summary for every trial; full tick traces for baseline, failures, shortlisted candidates and selected samples; keep compressed data or Parquet if needed. Do not retain raw video for every episode. Render comparisons only on demand or shortlist. Limit telemetry network overhead with batches. Reuse build and worker across trials. Batch Python numerical calculations; avoid per-tick allocations in Unity; do not add learner overhead to production fast allocator.

A training run may take minutes/hours or longer depending on physics throughput. Measure first. No promise of a fixed number of hours or guaranteed 95–100% quality. ML compute speed not same as simulation speed. Show actual estimated remaining budget based on measured throughput, with uncertainty.

---

# 11. SAFE INTEGRATION AFTER V4 IS READY

## 11.1. Contract handshake and baseline refresh

When user and Claude approve V4 final snapshot: register immutable exact commit/build hash; map actual `FlightIntent`, state, actuator, planner and pose schema to adapter; update capability matrix; run S01–S18 where supported. Compare headless vs actual gameplay replay within documented tolerances (same dt/config/initial conditions). Pin current baseline and scoring version. Do not transfer toy parameters into V4. Train on actual V4 simulation from scratch or use explicitly justified initialization only. Retest each previous model when V4 code/rig/physics hash changes.

## 11.2. Promotion gates

1. All required hard gates pass. No unresolved compatibility or missing required evidence.
2. Candidate beats or is acceptably non-inferior to baseline on validation, per-scenario metrics and worst-case robustness. Then run sealed holdout once.
3. Relevant V4 regressions plus full regression before production merge. Report actual pass/fail/skip. M12 stays skipped if not implemented; not counted as passed. No test threshold changes to get green.
4. Actual gameplay videos and user playtest; user explicitly approves visual/handling tradeoffs. No claim of human approval from a learned preference prediction.
5. Package contains approved parameter diff and optional model (portable verified format e.g. ONNX if runtime supports it), input normalization, output constraints, compatibility manifest, hashes, metrics/gates, rollback info. No arbitrary code execution from candidate package.
6. V4 owner reviews minimal integration diff. Load config only at reset / appropriate safe boundary, never mid-air hot swap. Optional policy behind feature flag, original deterministic controller available immediately on invalid action, OOD, timeout, exception, high clamp rate. X/Alt permissions checked by V4 every physics tick regardless of learner action. User can disable learning variant from settings.

`ModelRegistry` flow: `DRAFT -> TRAINED -> VALIDATED -> REVIEWED -> APPROVED -> EXPORTED -> INTEGRATED`. Rejected or superseded versions retained for audit within disk budget. No optimizer can set APPROVED itself. Last-known-good rollback is a verified artifact, not git reset of someone else's worktree. Continuous improvement means repeat offline experiments on new data and propose new candidates, not an unattended policy modifying the game while user plays. Gameplay telemetry collection opt-in and local, with clear on/off and retention settings.

---

# 12. IMPLEMENTATION ROADMAP — WORK NOW VS WAIT FOR V4

Implement milestones in sequence. Focused tests per change, full regression at substantial gates. Every milestone commit only own branch files. Do not wait for V4 to build independent components, do not claim actual Iron Man training until connected.

| Phase | Scope | Can do now? | Gate |
|---|---|---|---|
| L0 | Worktree/ownership audit, architecture, protocol, doctor | Yes | clean isolated branch, inventory, no V4 modifications |
| L1 | Toy backend + scenario runner + telemetry + evaluator + SQLite | Yes | real reproducible episode, bad-trace rejection, restart recovery |
| L2 | Baseline/random search/CMA-ES + budgets + checkpoint | Yes | known-optimum improvement vs random, repeat across seeds, no fake data |
| L3 | Functional local lab UI, training controls, curves, run registry | Yes | real runs displayed; pause/resume/stop; backend badge |
| L4 | Film importer/annotation tool, descriptors, pairwise feedback | Yes | source provenance, manual frame review, export annotations, preference storage |
| L5 | Unity adapter and dedicated training worker for pinned snapshot | Yes if safe snapshot available | real Unity S01/S03/S05 etc., parity and explicit missing capabilities; no production edits |
| L6 | Real V4 final integration + baseline + parameter optimization | After approved V4 | comparable baseline/validation, hard constraints, improvement or honest no gain |
| L7 | Learned candidate ranking + preference model | Dataset-dependent | held-out and actual Unity comparison; fallback and CPU budget |
| L8 | Optional bounded residual PPO / imitation experiments | After L6/L7 gates | no worse than simpler baseline; shield; independent validation |
| L9 | Full validation, user replay review, export and rollback | After V4 | approved package, actual tests, explicit integration |
| L10 | Repeat learning cycle from opt-in new gameplay data | After L9 | offline retraining and new approval each version |

If L5 blocked by Claude or unsupported interface, finish L0–L4 and document integration contract with fake backend tests; don't modify V4 to unblock yourself. If older snapshot is safe, use it for real adapter proof and label provisional. Do not run large Unity jobs at same time as Claude without user consent/resource budget. Do not claim V5 final simply because UI and toy optimization work.

## 12.1. First session exact actions

1. Inspect repo, instructions (`AGENTS.md`, existing branch/worktree), report SHA and ownership. Create isolated V5 worktree. Verify free space and Python/Unity versions. Never modify existing V4 files.
2. Save this spec under `Docs/Suit/V5/MASTER_SPEC.md`. Create `ARCHITECTURE.md`, `ROADMAP.md`, `CURRENT_TASK.md`, `STATUS.md`, `INTEGRATION_CONTRACT.md`, `REWARD_SPEC.md` with actual module paths and phase gates.
3. Implement protocol schemas and synthetic backend. Toy model can be a small deterministic mass/drag/controller fixture with known optimal tuning; must be marked synthetic. No attempt to recreate complex Iron Man in Python instead of using Unity.
4. Implement baseline run, evaluator and hard-gate negative tests. Store SQLite and telemetry results. Implement CLI doctor/baseline. Demonstrate actual command output and trace. Commit L0/L1 separately.
5. Add optimizer ask/tell and checkpoint/resume. Prove known-optimum fixture convergence and reproducibility. Commit L2. Then UI and remaining phases. First deliverable is a real runnable lab, not a 50-page plan.

## 12.2. Session continuity

`CURRENT_TASK.md` only next small task, actual entry point, dependencies, acceptance tests, blocker; `STATUS.md` last commit, exact tests, backend, current performance, what remains. Each milestone short report: changed files, actual command, actual evidence paths, pass/fail/skip, measured results, limitations, next step. Do not burn time retuning tiny differences before full core exists. Test while code stable; no Unity recompilation during run. Unique logs, actual result XML/exit code; no stale watcher false pass.

---

# 13. ACCEPTANCE TEST MATRIX

| ID | Test | Required result |
|---|---|---|
| T01 | V5 branch isolation | no production V4 or environment worktree modification |
| T02 | Toy same seed/config replay | reproducible within defined tolerance; synthetic badge |
| T03 | Known bad traces | NaN, engine mask, incomplete stop, illegal pose rejected correctly |
| T04 | Metrics unit tests | known analytic constant-accel/braking/turn traces yield expected units/values |
| T05 | Reward sanity | fast but invalid never wins; no reward for wrong direction or incomplete maneuver |
| T06 | Optimizer known optimum | better actual fixture objective than baseline, repeated seeds |
| T07 | Stop/resume/restart | checkpoint integrity, no duplicate episodes, no unrelated process kill |
| T08 | Registry data | immutable hashes, schema validation, corrupted package rejected |
| T09 | UI data truth | graph equals stored real results, backend label, missing score coverage |
| T10 | User review | A/B ordering randomized, tags/votes saved, skip/neither semantics |
| T11 | Reference import | hash/PTS/clip labels, frame step, missing confidence handled |
| T12 | Unity handshake | wrong build/schema/rig rejected, unsupported scenario explicit |
| T13 | Real simulation parity | training runner vs gameplay controller with same input, documented tolerance |
| T14 | X/Alt/F/Shift/Mouse3 | actual V4 approved semantics; zero forbidden thrust |
| T15 | Candidate evaluation | same seed/scenario/config, no holdout leakage, complete evidence |
| T16 | Stability/robustness | mixed inputs, damage/wind if supported, no hidden force/teleport |
| T17 | Neural optional | actual validation vs deterministic baseline, OOD/invalid action fallback |
| T18 | Performance | measured CPU/RAM/disk/throughput, responsive machine, runtime policy within budget |
| T19 | Export/rollback | incompatible/unapproved candidate blocked, approved package reversible |
| T20 | Final visual and regression | user gameplay approval + actual V4 test results incl. skip, no threshold cheating |

T02–T11 can be completed while V4 is in development; T12–T20 need actual Unity capabilities and final baseline as relevant. Record unavailable tests honestly. No all-green mock dashboard.

---

# 14. FINAL DELIVERABLES

- Runnable Flight Learning Laboratory with local UI and CLI, setup instructions and tested dependencies.
- Versioned training scenario library, metric/reward spec, hard validator, real optimization loop with checkpoints and evidence.
- Film reference annotation/review tooling and human preference workflow.
- Unity adapter contract, actual snapshot integration if accessible, later final V4 integration with isolated worker.
- SQLite metadata, reproducible telemetry traces, baseline/candidate comparisons, Pareto registry and actual charts.
- Approved export workflow, runtime fallback, rollback package and tested compatibility.
- Separate commits, progress docs and blockers; no V4 changes before approval.

**Final directive:** Start L0 now. Build independent learning infrastructure while Claude completes V4. First let the AI learn to optimize bounded parameters correctly, then to choose better feasible maneuvers, only later experiment with neural residual policy. Every improvement must be demonstrated by actual simulation, physical constraints, film-reference comparison where available, and user judgment. The goal is not to invent scores, or to make a bot that plays the game instead of the player. The goal is an Iron Man flight controller that can be improved through experience without losing the feeling of flying, the user's control, or the real physics already achieved.
