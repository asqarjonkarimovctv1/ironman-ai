"""Honest screening of generic pretrained models on reviewed movie frames."""
import json
import math
from pathlib import Path
import time

from .inference import _digest, iou, map_keypoints
from .references import connect, frame_annotation


def evaluate_frame(annotation, boxes, poses=None, overlap=.3):
    """Presence and point metrics; generic person hits are not suit identity proof."""
    expected=annotation["presence"]
    if expected=="NOT_VISIBLE":
        return {"negative":True,"false_positive":bool(boxes),"true_positive":False,
                "false_negative":False,"pose_hits":0,"pose_total":0}
    if expected!="VISIBLE" or not annotation.get("bbox"):
        raise ValueError("reviewed presence/bbox required")
    gt=annotation["bbox"]
    best=max(range(len(boxes)),key=lambda i:iou(boxes[i],gt),default=None)
    match=best is not None and iou(boxes[best],gt)>=overlap
    pose_hits=pose_total=0
    if match:
        diagonal=math.hypot(gt[2]-gt[0],gt[3]-gt[1])
        for name,point in annotation.get("pose_2d",{}).items():
            if point and point.get("confidence",0)>=.5:
                pose_total+=1
                inferred=poses[best].get(name) if poses and best<len(poses) else None
                if inferred and math.hypot(inferred["x"]-point["x"],inferred["y"]-point["y"])<=.1*diagonal:
                    pose_hits+=1
    return {"negative":False,"false_positive":False,"true_positive":match,
            "false_negative":not match,"pose_hits":pose_hits,"pose_total":pose_total}


def benchmark(root,digest,weights,device="cpu",imgsz=640,batch=4,pool_version=None,split=None,conf=.2):
    if not .01<=conf<=.95:raise ValueError("confidence threshold out of range")
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("install ultralytics in the local ML environment") from exc
    db=connect(root)
    source=db.execute("SELECT width,height FROM sources WHERE hash=? AND state='COMPLETE'",(digest,)).fetchone()
    if not source: raise ValueError("missing video index")
    data=[]
    if split and (not pool_version or split not in ("train","validation","test")):
        raise ValueError("a pool version and valid shot-group split are required")
    if pool_version:
        query="SELECT f.frame_id FROM frames f JOIN review_pool p USING(source_hash,frame_id) WHERE f.source_hash=? AND f.annotation_status='VERIFIED' AND p.version=?"
        params=[digest,pool_version]
        if split:query+=" AND p.split=?";params.append(split)
        query+=" ORDER BY f.frame_id"
    else:
        query="SELECT frame_id FROM frames WHERE source_hash=? AND annotation_status='VERIFIED' ORDER BY frame_id"
        params=[digest]
    for fid, in db.execute(query,params):
        annotation=frame_annotation(db,digest,fid)
        if annotation["presence"]=="NOT_VISIBLE" or (annotation["presence"]=="VISIBLE" and annotation.get("bbox")):
            data.append((fid,annotation))
    db.close()
    if len(data)<2 or not any(a["presence"]=="NOT_VISIBLE" for _,a in data):
        raise ValueError("need verified positive boxes and negative frames")
    folder=Path(root)/"references"/"frames"/digest
    reports=[]
    for weight in weights:
        weight=Path(weight).resolve(strict=True)
        model=YOLO(str(weight))
        model_name=weight.name
        outcomes=[];elapsed=0
        for offset in range(0,len(data),batch):
            chunk=data[offset:offset+batch]
            paths=[str(folder/f'{fid:06d}.jpg') for fid,_ in chunk]
            start=time.monotonic()
            results=model.predict(source=paths,device=device,imgsz=imgsz,conf=conf,verbose=False)
            elapsed+=time.monotonic()-start
            if len(results)!=len(chunk): raise ValueError("model omitted frame")
            for (fid,annotation),result in zip(chunk,results):
                boxes=[];poses=[]
                if result.boxes is not None:
                    for index,(box,cls) in enumerate(zip(result.boxes.xyxy.cpu().tolist(),result.boxes.cls.cpu().tolist())):
                        if str(model.names[int(cls)]).lower().replace("_","").replace(" ","") not in ("person","ironman","ironmansuit"):continue
                        boxes.append([box[0]/source["width"],box[1]/source["height"],
                                      box[2]/source["width"],box[3]/source["height"]])
                        if result.keypoints is not None:
                            values=result.keypoints.data.cpu().tolist()[index]
                            points,_=map_keypoints(values,source["width"],source["height"])
                            poses.append(points)
                outcome=evaluate_frame(annotation,boxes,poses)
                outcomes.append({"frame_id":fid,**outcome})
        positives=sum(not o["negative"] for o in outcomes)
        negatives=sum(o["negative"] for o in outcomes)
        tp=sum(o["true_positive"] for o in outcomes)
        fp=sum(o["false_positive"] for o in outcomes)
        hits=sum(o["pose_hits"] for o in outcomes)
        joints=sum(o["pose_total"] for o in outcomes)
        classes={str(v).lower() for v in model.names.values()}
        reports.append({"model":model_name,"weight_sha256":_digest(weight),"task":model.task,
                        "class_interpretation":"generic person proposal, not Iron Man classifier" if "person" in classes else "suit-specific class; still requires independent validation",
                        "positive_frames":positives,"negative_frames":negatives,"matched_at_iou_0_3":tp,
                        "recall":tp/positives if positives else None,
                        "false_positive_negative_frames":fp,
                        "negative_specificity":(negatives-fp)/negatives if negatives else None,
                        "pose_pck_0_1_bbox_diagonal":hits/joints if joints and model.task=="pose" else None,
                        "pose_joints_evaluated":joints if model.task=="pose" else 0,"wall_s":elapsed,
                        "per_frame":outcomes})
    return {"source_hash":digest,"sample_size":len(data),"pool_version":pool_version,"split":split,"confidence_threshold":conf,
            "status":"PROVISIONAL_TINY_MANUAL_SAMPLE" if len(data)<50 else "VERIFIED_SAMPLE_METRICS",
            "models":reports,"warning":"do not use sample to claim full-video accuracy or train/test generalization"}
