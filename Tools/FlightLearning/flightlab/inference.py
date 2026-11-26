"""Optional local suit-specific detector/pose inference; no bundled model weights."""
import hashlib
import json
from pathlib import Path

from .references import connect

COCO_TO_SUIT = {0:"head",5:"left_shoulder",6:"right_shoulder",7:"left_elbow",
                8:"right_elbow",9:"left_wrist",10:"right_wrist",11:"left_hip",
                12:"right_hip",13:"left_knee",14:"right_knee",15:"left_ankle",16:"right_ankle"}


def iou(a,b):
    x1=max(a[0],b[0]); y1=max(a[1],b[1]); x2=min(a[2],b[2]); y2=min(a[3],b[3])
    inter=max(0,x2-x1)*max(0,y2-y1)
    area=lambda z:max(0,z[2]-z[0])*max(0,z[3]-z[1])
    return inter/(area(a)+area(b)-inter) if area(a)+area(b)>inter else 0.0


def assign_tracks(previous, current, next_id, same_shot):
    """Greedy unique IoU association, reset at cut. IDs are visual hypotheses."""
    matches=[]
    if same_shot:
        matches=sorted(((iou(a["bbox"],b["bbox"]),i,j) for i,a in enumerate(previous)
                        for j,b in enumerate(current)),reverse=True)
    used_previous=set();used_current=set()
    for overlap,i,j in matches:
        if overlap<.3: break
        if i not in used_previous and j not in used_current:
            current[j]["track_id"]=previous[i]["track_id"]
            used_previous.add(i); used_current.add(j)
    for item in current:
        if "track_id" not in item:
            item["track_id"]=next_id;next_id+=1
    return current,next_id


def _digest(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(4*1024*1024),b""):h.update(block)
    return h.hexdigest()


def infer(root,digest,detector_path,pose_path=None,batch_size=4,device="cpu",gpu_fraction=.5,
          should_stop=lambda:False):
    """Requires a suit-trained detector with an explicit ironman class; no person fallback."""
    if not 1<=batch_size<=16 or not .1<=gpu_fraction<=.9:
        raise ValueError("batch size or GPU cap out of range")
    detector_path=Path(detector_path).resolve(strict=True)
    pose_path=Path(pose_path).resolve(strict=True) if pose_path else None
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("install optional ultralytics and torch locally") from exc
    if str(device).startswith("cuda"):
        import torch
        if not torch.cuda.is_available(): raise ValueError("CUDA not available")
        torch.cuda.set_per_process_memory_fraction(gpu_fraction)
    detector=YOLO(str(detector_path))
    names=detector.names
    valid_ids={int(k) for k,v in names.items() if v.lower().replace("_","").replace(" ","") in ("ironman","ironmansuit")}
    if not valid_ids:
        raise ValueError("detector must have a trained Iron Man suit class; generic person is not enough")
    pose_model=YOLO(str(pose_path)) if pose_path else None
    model_hash=_digest(detector_path)+(":"+_digest(pose_path) if pose_path else "")
    db=connect(root)
    db.execute("""CREATE TABLE IF NOT EXISTS predictions(
        source_hash TEXT NOT NULL,frame_id INTEGER NOT NULL,model_hash TEXT NOT NULL,
        shot_id INTEGER NOT NULL,payload TEXT NOT NULL,
        PRIMARY KEY(source_hash,frame_id,model_hash))""")
    source=db.execute("SELECT * FROM sources WHERE hash=? AND state='COMPLETE'",(digest,)).fetchone()
    if not source: raise ValueError("video source missing")
    folder=Path(root)/"references"/"frames"/digest
    if not (folder/f'{source["declared_frames"]-1:06d}.jpg').exists():
        raise ValueError("materialize exact frame cache first")
    rows=list(db.execute("SELECT frame_id,shot_id FROM frames WHERE source_hash=? ORDER BY frame_id",(digest,)))
    previous=[];previous_shot=None;next_id=1;processed=0
    # Reconstruct tracker context for already completed prefix, then resume.
    start=0
    for fid,shot in rows:
        old=db.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=? AND model_hash=?",
                       (digest,fid,model_hash)).fetchone()
        if not old: break
        previous=json.loads(old[0])["detections"]
        previous_shot=shot
        next_id=max(next_id,*[x["track_id"]+1 for x in previous])
        start+=1
    for pos in range(start,len(rows),batch_size):
        if should_stop(): break
        chunk=rows[pos:pos+batch_size]
        paths=[str(folder/f'{row["frame_id"]:06d}.jpg') for row in chunk]
        detected=detector.predict(source=paths,device=device,conf=.2,imgsz=640,verbose=False)
        poses=pose_model.predict(source=paths,device=device,conf=.2,imgsz=640,verbose=False) if pose_model else [None]*len(chunk)
        if len(detected)!=len(chunk) or len(poses)!=len(chunk): raise ValueError("model omitted frame")
        for row,result,pose_result in zip(chunk,detected,poses):
            items=[]
            boxes=result.boxes
            if boxes is not None:
                for bbox,confidence,cls in zip(boxes.xyxy.cpu().tolist(),boxes.conf.cpu().tolist(),boxes.cls.cpu().tolist()):
                    if int(cls) not in valid_ids: continue
                    items.append({"bbox":[float(x) for x in bbox],"raw_model_confidence":float(confidence),
                                  "pose_2d":{},"review_status":"NEEDS_REVIEW","suit_variant":"UNKNOWN"})
            if pose_result is not None and pose_result.boxes is not None and pose_result.keypoints is not None:
                for pbox,keypoints in zip(pose_result.boxes.xyxy.cpu().tolist(),pose_result.keypoints.data.cpu().tolist()):
                    if not items: break
                    best=max(items,key=lambda item:iou(item["bbox"],pbox))
                    if iou(best["bbox"],pbox)<.4: continue
                    for index,name in COCO_TO_SUIT.items():
                        if index>=len(keypoints): continue
                        values=keypoints[index]; confidence=float(values[2]) if len(values)>2 else 0.0
                        if confidence>=.25 and values[0]>0 and values[1]>0:
                            best["pose_2d"][name]={"x":float(values[0])/source["width"],
                                                    "y":float(values[1])/source["height"],
                                                    "confidence":confidence,"manuallyVerified":False}
            items,next_id=assign_tracks(previous,items,next_id,row["shot_id"]==previous_shot)
            payload={"detections":items,"model_hash":model_hash,"source_kind":"FILM",
                     "status":"UNVERIFIED_INFERENCE","camera_view":"UNKNOWN"}
            db.execute("INSERT INTO predictions VALUES (?,?,?,?,?)",
                       (digest,row["frame_id"],model_hash,row["shot_id"],json.dumps(payload,sort_keys=True)))
            previous=items;previous_shot=row["shot_id"];processed+=1
        db.commit()
    total=db.execute("SELECT COUNT(*) FROM predictions WHERE source_hash=? AND model_hash=?",(digest,model_hash)).fetchone()[0]
    db.close()
    return {"source_kind":"FILM","model_hash":model_hash,"processed_this_run":processed,
            "frames_with_inference":total,"complete":total==len(rows),
            "verification":"UNVERIFIED; benchmark against manual sample before training"}
