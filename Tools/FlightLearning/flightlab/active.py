"""Evidence-driven review queue; priority is a heuristic, not model confidence."""
import hashlib
import json
from pathlib import Path

from .inference import iou
from .references import connect, frame_annotation


def priority(annotation, predictions, prev=None, other=None):
    reasons=[];value=0.0
    items=predictions.get("detections",[]) if predictions else []
    if annotation and annotation.get("review_status")=="VERIFIED":
        presence=annotation.get("presence")
        if presence=="NOT_VISIBLE" and items:
            reasons.append("verified_negative_model_false_positive");value+=8
        elif presence=="VISIBLE" and annotation.get("bbox"):
            overlap=max((iou(x["bbox_norm"],annotation["bbox"]) for x in items if "bbox_norm" in x),default=0)
            if overlap<.3: reasons.append("verified_suit_model_miss");value+=8
    if predictions is None:
        reasons.append("no_inference");value+=.2
    else:
        if items:
            scores=[x.get("raw_model_confidence",0) for x in items]
            uncertainty=min(abs(s-.5) for s in scores)
            value+=max(0,1-2*uncertainty)
            if uncertainty<.2:reasons.append("uncertain_detection")
            if any(x.get("pose_2d") and len(x["pose_2d"])<6 for x in items):
                reasons.append("partial_pose");value+=.8
        if prev and prev.get("detections") and not items:
            reasons.append("track_disappeared");value+=1.2
        if other is not None and bool(items)!=bool(other.get("detections",[])):
            reasons.append("model_disagreement");value+=2
    return round(value,5),reasons


def build_queue(root,digest,pool_version,model_hash=None,other_hash=None,limit=300,split=None):
    if split not in (None,"train","validation","test"):
        raise ValueError("invalid shot-group split")
    db=connect(root)
    query=("SELECT p.frame_id,p.shot_id,p.split,f.blur,f.quality FROM review_pool p "
           "JOIN frames f USING(source_hash,frame_id) WHERE p.source_hash=? AND p.version=?")
    args=[digest,pool_version]
    if split:query+=" AND p.split=?";args.append(split)
    rows=list(db.execute(query+" ORDER BY frame_id",args))
    if not rows:raise ValueError("review pool missing")
    def get_prediction(fid,which):
        if not which:return None
        row=db.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=? AND model_hash=?",
                       (digest,fid,which)).fetchone()
        return json.loads(row[0]) if row else None
    ranked=[]
    for row in rows:
        fid=row["frame_id"]
        ann=frame_annotation(db,digest,fid)
        pred=get_prediction(fid,model_hash)
        prev=get_prediction(fid-1,model_hash) if fid>0 else None
        if fid>0:
            prev_shot=db.execute("SELECT shot_id FROM frames WHERE source_hash=? AND frame_id=?",(digest,fid-1)).fetchone()
            if not prev_shot or prev_shot[0]!=row["shot_id"]:prev=None
        other=get_prediction(fid,other_hash)
        score,reasons=priority(ann,pred,prev,other)
        if ann and ann.get("review_status")=="VERIFIED" and not any(r.startswith("verified_") for r in reasons):
            continue
        if row["blur"]<3:score+=.5;reasons.append("low_detail")
        if row["quality"]<20:score+=.3;reasons.append("low_contrast")
        ranked.append({"frame_id":fid,"shot_id":row["shot_id"],"split":row["split"],
                       "priority":round(score,5),"reasons":reasons})
    ranked.sort(key=lambda x:(-x["priority"],x["frame_id"]))
    selected=[];shot_counts={}
    for item in ranked:
        if shot_counts.get(item["shot_id"],0)>=4:continue
        selected.append(item);shot_counts[item["shot_id"]]=shot_counts.get(item["shot_id"],0)+1
        if len(selected)>=limit:break
    revision=db.execute("SELECT COALESCE(MAX(revision),0) FROM annotations WHERE source_hash=?",(digest,)).fetchone()[0]
    version=hashlib.sha256(json.dumps([digest,pool_version,model_hash,other_hash,revision,split,
                                       [(x["frame_id"],x["priority"]) for x in selected]]).encode()).hexdigest()[:16]
    db.execute("""CREATE TABLE IF NOT EXISTS review_queue(source_hash TEXT,version TEXT,
        frame_id INTEGER,priority REAL,reasons TEXT,model_hash TEXT,
        PRIMARY KEY(source_hash,version,frame_id))""")
    for item in selected:
        db.execute("INSERT OR REPLACE INTO review_queue VALUES (?,?,?,?,?,?)",
                   (digest,version,item["frame_id"],item["priority"],json.dumps(item["reasons"]),model_hash))
    db.commit();db.close()
    return {"version":version,"queued":len(selected),"source_hash":digest,
            "model_hash":model_hash,"split":split,"status":"MODEL_DRIVEN" if model_hash else "COVERAGE_ONLY",
            "items":selected}
