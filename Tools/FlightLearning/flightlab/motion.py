"""Shot-local measured 2D temporal descriptors; no physical velocity inference."""
import json
import math

from .references import frame_annotation


def measured_motion(db, digest, first, last):
    rows = db.execute("SELECT frame_id,pts,shot_id FROM frames WHERE source_hash=? AND frame_id BETWEEN ? AND ? ORDER BY frame_id",
                      (digest,first,last)).fetchall()
    if not rows or rows[0]["frame_id"] != first or rows[-1]["frame_id"] != last:
        raise ValueError("missing frame range")
    if len({r["shot_id"] for r in rows}) != 1:
        raise ValueError("camera cut in motion window")
    observed = [(r,frame_annotation(db,digest,r["frame_id"])) for r in rows]
    observed = [(r,a) for r,a in observed if a and a.get("review_status")=="VERIFIED"]
    if len(observed) < 2:
        return {"source_kind":"FILM","frames":len(rows),"reviewed":len(observed),"coverage":0,
                "relative_joint_2d":None,"duration_s":rows[-1]["pts"]-rows[0]["pts"]}
    pairs = []
    for (a,pa),(b,pb) in zip(observed,observed[1:]):
        if b["frame_id"]-a["frame_id"] > 1:
            continue  # no interpolation over unreviewed frames
        joints = {}
        for name in pa.get("pose_2d",{}).keys() & pb.get("pose_2d",{}).keys():
            p,q=pa["pose_2d"][name],pb["pose_2d"][name]
            if p and q and min(p["confidence"],q["confidence"])>=.25:
                joints[name]={"dx_image":q["x"]-p["x"],"dy_image":q["y"]-p["y"],
                              "dt_s":b["pts"]-a["pts"],"confidence":min(p["confidence"],q["confidence"])}
        if joints: pairs.append({"from":a["frame_id"],"to":b["frame_id"],"joints":joints})
    return {"source_kind":"FILM","frames":len(rows),"reviewed":len(observed),
            "coverage":len(pairs)/max(1,len(rows)-1),"relative_joint_2d":pairs or None,
            "duration_s":rows[-1]["pts"]-rows[0]["pts"],
            "warning":"image-plane displacement includes camera motion; not 3D velocity"}


def group_split(groups, seed=42):
    """Assign whole shot/scene groups, never individual adjacent frames."""
    import random
    unique=sorted(set(groups))
    random.Random(seed).shuffle(unique)
    n=len(unique)
    train=set(unique[:round(.7*n)])
    valid=set(unique[round(.7*n):round(.85*n)])
    test=set(unique[round(.85*n):])
    return {"train":train,"validation":valid,"test":test}
