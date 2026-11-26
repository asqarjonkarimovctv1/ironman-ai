"""Evidence weighted 2D cinematic comparison; never interprets pixels as force."""
import math


def _huber(x, delta=0.25):
    x = abs(x)
    return x * x / (2 * delta) if x <= delta else x - delta / 2


def _scale(points):
    for a, b in (("left_shoulder", "right_hip"), ("right_shoulder", "left_hip"),
                 ("neck", "pelvis")):
        if points.get(a) and points.get(b):
            pa, pb = points[a], points[b]
            length = math.hypot(pa["x"] - pb["x"], pa["y"] - pb["y"])
            if length > 0.02:
                return length
    return None


def pose_cost(reference, simulation, min_joints=5):
    """Both are 2D projections in a comparable camera view, [0,1] coordinates."""
    if not isinstance(reference, dict) or not isinstance(simulation, dict):
        return None
    scale_r, scale_s = _scale(reference), _scale(simulation)
    if scale_r is None or scale_s is None:
        return None
    common = [k for k in reference.keys() & simulation.keys()
              if reference[k] and simulation[k] and reference[k].get("confidence", 0) >= 0.25]
    if len(common) < min_joints:
        return None
    # Pelvis/neck anchor prevents image translation from turning into movement.
    anchor = "pelvis" if "pelvis" in common else "neck" if "neck" in common else None
    if anchor is None:
        return None
    ra, sa = reference[anchor], simulation[anchor]
    numerator = denominator = 0.0
    for joint in common:
        r, s = reference[joint], simulation[joint]
        weight = min(r["confidence"], s.get("confidence", 1.0))
        distance = math.hypot((r["x"]-ra["x"])/scale_r-(s["x"]-sa["x"])/scale_s,
                              (r["y"]-ra["y"])/scale_r-(s["y"]-sa["y"])/scale_s)
        numerator += weight * _huber(distance)
        denominator += weight
    return numerator / denominator if denominator else None


def _dtw(reference, simulation, band=0.2):
    """Shot-local DTW with bounded warping; missing comparisons cannot form a path."""
    n, m = len(reference), len(simulation)
    if not n or not m or abs(n-m)/n > band:
        return None
    previous = {(0, 0): 0.0}
    for i in range(1, n+1):
        current = {}
        for j in range(max(1, math.floor((i-1)*m/n-band*m)),
                       min(m, math.ceil((i-1)*m/n+band*m)+1)+1):
            if j > m or abs(i/n-j/m) > band + 1/max(n,m):
                continue
            cost = pose_cost(reference[i-1], simulation[j-1])
            parents = [previous.get((i-1,j-1)), previous.get((i-1,j)), current.get((i,j-1))]
            valid = [v for v in parents if v is not None]
            if cost is not None and valid:
                current[(i,j)] = min(valid) + cost
        previous = current
    return previous.get((n,m), None) / max(n,m) if (n,m) in previous else None


def _emission_cost(reference, simulation):
    """Compare visibility of effects, never infer thrust magnitude."""
    if len(reference)<4 or len(simulation)<4:return None
    emitters=("left_palm","right_palm","left_foot","right_foot")
    differences=[]
    for i,ref in enumerate(reference):
        sim=simulation[round(i*(len(simulation)-1)/(len(reference)-1))]
        a,b=ref.get("repulsors",{}),sim.get("repulsors",{})
        for name in emitters:
            if a.get(name) in ("VISIBLE_EMISSION","NO_VISIBLE_EMISSION") and b.get(name) in ("VISIBLE_EMISSION","NO_VISIBLE_EMISSION"):
                differences.append(float(a[name]!=b[name]))
    return sum(differences)/len(differences) if len(differences)>=4 else None


def _transition_cost(reference, simulation):
    """Pose-relative joint direction changes, only for contiguous verified samples."""
    if len(reference)<3 or len(simulation)<3:return None
    costs=[]
    for i in range(1,len(reference)):
        j=round(i*(len(simulation)-1)/(len(reference)-1))
        k=round((i-1)*(len(simulation)-1)/(len(reference)-1))
        if j==k:continue
        r0,r1=reference[i-1].get("pose_2d"),reference[i].get("pose_2d")
        s0,s1=simulation[k].get("pose_2d"),simulation[j].get("pose_2d")
        if any(not isinstance(x,dict) for x in (r0,r1,s0,s1)):continue
        ar,br=_scale(r0),_scale(r1);a_s,b_s=_scale(s0),_scale(s1)
        if any(v is None for v in (ar,br,a_s,b_s)):continue
        anchor="pelvis" if all(x.get("pelvis") for x in (r0,r1,s0,s1)) else None
        if not anchor:continue
        common=r0.keys()&r1.keys()&s0.keys()&s1.keys()
        for joint in common:
            points=[x.get(joint) for x in (r0,r1,s0,s1)]
            if not all(points) or min(x.get("confidence",0) for x in points)<.25:continue
            def relative(p,frame,scale):
                return ((p["x"]-frame[anchor]["x"])/scale,(p["y"]-frame[anchor]["y"])/scale)
            a,b,c,d=(relative(p,f,z) for p,f,z in zip(points,(r0,r1,s0,s1),(ar,br,a_s,b_s)))
            costs.append(_huber(math.hypot((b[0]-a[0])-(d[0]-c[0]),(b[1]-a[1])-(d[1]-c[1]))))
    return sum(costs)/len(costs) if len(costs)>=5 else None


def compare(ref, sim):
    """Return component costs and coverage. No 0–100 score without calibration."""
    if ref.get("source_kind") != "FILM" or sim.get("source_kind") not in ("UNITY", "MOCK_PROJECTION"):
        raise ValueError("source kinds must remain distinct")
    if ref.get("maneuver") != sim.get("maneuver") or ref.get("camera_view") != sim.get("camera_view"):
        raise ValueError("maneuver and camera view must match")
    if ref.get("camera_view") in (None, "UNKNOWN") or ref.get("shot_id") is None:
        return {"cinematic_score": None, "reason": "camera/shot not verified", "coverage": 0}
    frames_r, frames_s = ref.get("frames", []), sim.get("frames", [])
    if len({f.get("shot_id") for f in frames_r}) != 1 or any(f.get("review_status") != "VERIFIED" for f in frames_r):
        return {"cinematic_score": None, "reason": "reference unverified or crosses shot", "coverage": 0}
    cost = _dtw([f.get("pose_2d") for f in frames_r], [f.get("pose_2d") for f in frames_s])
    duration_r, duration_s = ref.get("duration_s"), sim.get("duration_s")
    timing = (abs(duration_s-duration_r)/duration_r if isinstance(duration_r, (int,float)) and
              isinstance(duration_s, (int,float)) and duration_r > 0 else None)
    components = {"pose_motion_dtw": cost, "timing": timing,
                  "coordination": None, "orientation": None, "emission_timing": None,
                  "transition_quality": None}
    components["emission_timing"]=_emission_cost(frames_r,frames_s)
    components["transition_quality"]=_transition_cost(frames_r,frames_s)
    weights = {"pose_motion_dtw": .3, "timing": .2, "coordination": .2,
               "orientation": .1, "emission_timing": .1, "transition_quality": .1}
    coverage = sum(weights[k] for k,v in components.items() if v is not None)
    # Do not renormalize partial data to an apparently complete score.
    return {"cinematic_score": None, "component_costs": components,
            "coverage": round(coverage, 4), "calibrated": False,
            "reason": "human calibration and complete features unavailable"}
