"""Validation-only detector checkpoint selection; test shots stay sealed."""
import json
import hashlib
from pathlib import Path

from .benchmark import benchmark
from .inference import _digest


def select_detector(root,digest,pool_version,candidate,device="cpu",thresholds=(.2,.4,.6)):
    candidate=Path(candidate).resolve(strict=True)
    root=Path(root).resolve()
    selected=root/"models"/"detect"/"selected.json"
    incumbent=json.loads(selected.read_text()) if selected.exists() else None
    weights=[str(candidate)]
    if incumbent and Path(incumbent["checkpoint"]).resolve()!=candidate:
        weights.append(incumbent["checkpoint"])
    reports={}
    for threshold in thresholds:
        result=benchmark(root,digest,weights,device,pool_version=pool_version,
                         split="validation",conf=threshold)
        if result["sample_size"]<8:raise ValueError("at least 8 verified validation frames required")
        for item in result["models"]:
            reports[(item["weight_sha256"],threshold)]={
                "tp":item["matched_at_iou_0_3"],"positive":item["positive_frames"],
                "fp":item["false_positive_negative_frames"],"negative":item["negative_frames"],
                "confidence_threshold":threshold}
    digest_candidate=_digest(candidate)
    choices=[v for (h,t),v in reports.items() if h==digest_candidate]
    best=max(choices,key=lambda x:(x["tp"]-2*x["fp"],-x["fp"],x["tp"],x["confidence_threshold"]))
    if best["positive"]<3 or best["negative"]<3:
        raise ValueError("validation must include >=3 positives and negatives")
    old_score=None
    if incumbent:
        incumbent_digest=incumbent["weight_sha256"]
        incumbent_threshold=incumbent["validation"]["confidence_threshold"]
        old_score=reports.get((incumbent_digest,incumbent_threshold))
        if old_score is None and incumbent_digest==digest_candidate:old_score=incumbent["validation"]
    promote=best["fp"]==0 and best["tp"]>=1 and (not old_score or
            best["tp"]>old_score["tp"] and best["fp"]<=old_score["fp"] or
            best["tp"]==old_score["tp"] and best["fp"]<old_score["fp"])
    decision={"candidate":str(candidate),"weight_sha256":digest_candidate,
              "validation":best,"promoted":promote,"incumbent_validation":old_score,
              "test":"UNTOUCHED_BY_SELECTION","caveat":"tiny validation sample; manual audit required"}
    history=root/"models"/"detect"/"selection_history.jsonl"
    history.parent.mkdir(parents=True,exist_ok=True)
    with history.open("a") as f:f.write(json.dumps(decision,sort_keys=True)+"\n")
    if promote:
        tmp=selected.with_suffix(".tmp")
        tmp.write_text(json.dumps({"checkpoint":str(candidate),"weight_sha256":digest_candidate,
                                   "validation":best,"pool_version":pool_version,
                                   "status":"PROVISIONAL_VALIDATION_SELECTED"},indent=2))
        tmp.replace(selected)
    return decision


def audit_full(root,digest,pool_version,model_hash):
    """Revoke provisional promotion on newly checked train/val negatives."""
    from .references import connect, frame_annotation
    from .inference import MAPPING_VERSION, TRACK_VERSION, iou
    root=Path(root).resolve()
    with connect(root) as db:
        total=db.execute("SELECT decoded_frames FROM sources WHERE hash=?",(digest,)).fetchone()
        if not total:raise ValueError("film source missing")
        coverage=db.execute("SELECT COUNT(*) FROM predictions WHERE source_hash=? AND model_hash=?",
                            (digest,model_hash)).fetchone()[0]
        if coverage!=total[0]:raise ValueError("full-video prediction coverage required")
        first=db.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=0 AND model_hash=?",
                         (digest,model_hash)).fetchone()
        metadata=json.loads(first[0])
        if metadata.get("status")!="UNVERIFIED_INFERENCE":raise ValueError("suit-specific inference required")
        counts={"train":{"positive":0,"negative":0,"matched":0,"false_positive_negative":0},
                "validation":{"positive":0,"negative":0,"matched":0,"false_positive_negative":0},
                "test":{"positive":0,"negative":0,"matched":0,"false_positive_negative":0}}
        for row in db.execute("SELECT p.frame_id,p.split FROM review_pool p JOIN frames f USING(source_hash,frame_id) "
                              "WHERE p.source_hash=? AND p.version=? AND f.annotation_status='VERIFIED'",(digest,pool_version)):
            ann=frame_annotation(db,digest,row["frame_id"])
            prediction=db.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=? AND model_hash=?",
                                  (digest,row["frame_id"],model_hash)).fetchone()
            items=json.loads(prediction[0])["detections"]
            split=counts[row["split"]]
            if ann["presence"]=="NOT_VISIBLE":
                split["negative"]+=1;split["false_positive_negative"]+=int(bool(items))
            elif ann["presence"]=="VISIBLE" and ann.get("bbox"):
                split["positive"]+=1
                split["matched"]+=int(any(iou(x["bbox_norm"],ann["bbox"])>=.3 for x in items))
        rows=db.execute("SELECT payload FROM predictions WHERE source_hash=? AND model_hash=?",(digest,model_hash))
        boxes=multi=frames=pose=0
        for row in rows:
            items=json.loads(row[0])["detections"]
            frames+=bool(items);boxes+=len(items);multi+=len(items)>=3
            pose+=sum(bool(x.get("pose_2d")) for x in items)
    development=counts["train"]["negative"]+counts["validation"]["negative"]
    errors=counts["train"]["false_positive_negative"]+counts["validation"]["false_positive_negative"]
    review_required=development<10 or errors/development>.1
    audit={"source_hash":digest,"model_hash":model_hash,"frames":coverage,
           "candidate_frames":frames,"boxes":boxes,"frames_with_at_least_3_boxes":multi,
           "pose_candidate_instances":pose,"reviewed_splits":counts,
           "train_validation_negative_false_positive_rate":errors/development if development else None,
           "status":"REVIEW_REQUIRED" if review_required else "PROVISIONAL_PASS",
           "test_not_used_for_gate":True,
           "warning":"full-film boxes and reused poses remain unverified; no production accuracy claim"}
    folder=root/"models"/"detect";folder.mkdir(parents=True,exist_ok=True)
    (folder/f"audit-{model_hash[:16]}.json").write_text(json.dumps(audit,indent=2))
    selected=folder/"selected.json"
    if selected.exists():
        state=json.loads(selected.read_text())
        pose_hash=metadata.get("pose_prediction_hash")
        expected=hashlib.sha256(json.dumps([state["weight_sha256"],None,MAPPING_VERSION,TRACK_VERSION,
                                           False,metadata["confidence_threshold"],640,None,pose_hash]).encode()).hexdigest()
        verified_weight=(metadata.get("detector_weight_sha256")==state["weight_sha256"] and
                         metadata.get("confidence_threshold")==state["validation"]["confidence_threshold"])
        if expected==model_hash or verified_weight:
            state["status"]="REVIEW_REQUIRED_FULL_AUDIT" if review_required else "PROVISIONAL_FULL_AUDIT_PASS"
            state["audit_model_hash"]=model_hash
            selected.write_text(json.dumps(state,indent=2))
    return audit
