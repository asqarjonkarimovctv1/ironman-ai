"""Optional local suit-specific detector/pose inference; no bundled model weights."""
import hashlib
import json
from pathlib import Path

from .references import LANDMARKS, connect

COCO_TO_SUIT = {0:"head",5:"left_shoulder",6:"right_shoulder",7:"left_elbow",
                8:"right_elbow",9:"left_wrist",10:"right_wrist",11:"left_hip",
                12:"right_hip",13:"left_knee",14:"right_knee",15:"left_ankle",16:"right_ankle"}
MAPPING_VERSION = "keypoints-v2"
TRACK_VERSION = "shot-gap3-containment-v3"


def map_keypoints(values,width,height):
    """COCO17 or custom21 only. Missing joints are absent, never synthesized."""
    if len(values)==17:
        mapping=COCO_TO_SUIT
        schema="COCO17"
    elif len(values)==len(LANDMARKS):
        mapping=dict(enumerate(LANDMARKS))
        schema="SUIT21"
    else:
        raise ValueError(f"unsupported keypoint count {len(values)}; explicit mapping required")
    points={}
    for index,name in mapping.items():
        row=values[index]
        confidence=float(row[2]) if len(row)>2 else 0.0
        x,y=map(float,row[:2])
        if .25<=confidence<=1 and 0<x<=width and 0<y<=height:
            points[name]={"x":x/width,"y":y/height,"confidence":confidence,
                          "visibility":"MODEL_ESTIMATE","occluded":False,
                          "manuallyVerified":False}
    return points,schema


def _names_map(names):
    return dict(enumerate(names)) if isinstance(names,(list,tuple)) else names


def iou(a,b):
    x1=max(a[0],b[0]); y1=max(a[1],b[1]); x2=min(a[2],b[2]); y2=min(a[3],b[3])
    inter=max(0,x2-x1)*max(0,y2-y1)
    area=lambda z:max(0,z[2]-z[0])*max(0,z[3]-z[1])
    return inter/(area(a)+area(b)-inter) if area(a)+area(b)>inter else 0.0


def association_score(a,b):
    """Allow a shrinking, centered silhouette to keep its visual identity."""
    overlap=iou(a,b)
    ax=(a[0]+a[2])/2;ay=(a[1]+a[3])/2
    bx=(b[0]+b[2])/2;by=(b[1]+b[3])/2
    area=lambda z:max(0,z[2]-z[0])*max(0,z[3]-z[1])
    smaller=min(area(a),area(b));larger=max(area(a),area(b))
    if smaller==0 or smaller/larger<.08:return overlap
    if abs(ax-bx)>.3*max(a[2]-a[0],b[2]-b[0]) or abs(ay-by)>.3*max(a[3]-a[1],b[3]-b[1]):return overlap
    inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return max(overlap,.35*inter/smaller)


def assign_tracks(previous, current, next_id, same_shot):
    """Greedy unique IoU association, reset at cut. IDs are visual hypotheses."""
    matches=[]
    if same_shot:
        matches=sorted(((association_score(a["bbox"],b["bbox"]),i,j) for i,a in enumerate(previous)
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


def recent_candidates(recent,frame_id,shot_id):
    """Last sighting of each track within three exact frames of the same shot."""
    by_track={}
    for old in recent:
        if old["shot_id"]==shot_id and 0<frame_id-old["frame_id"]<=3:
            old_track=by_track.get(old["track_id"])
            if old_track is None or old["frame_id"]>old_track["frame_id"]:
                by_track[old["track_id"]]=old
    return list(by_track.values())


def match_reused_poses(items,candidates,source_hash):
    """Unique box association. Pose points retain model provenance and masks."""
    candidates=[x for x in candidates if x.get("pose_2d")]
    matches=sorted(((iou(item["bbox"],source_item["bbox"]),i,j)
                    for i,item in enumerate(items) for j,source_item in enumerate(candidates)),reverse=True)
    used_items=set();used_poses=set()
    for overlap,i,j in matches:
        if overlap<.3:break
        if i not in used_items and j not in used_poses:
            items[i]["pose_2d"]=candidates[j]["pose_2d"]
            items[i]["keypoint_schema"]=candidates[j].get("keypoint_schema","UNKNOWN")
            items[i]["pose_reused_from"]=source_hash
            used_items.add(i);used_poses.add(j)
    return items


def _digest(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(4*1024*1024),b""):h.update(block)
    return h.hexdigest()


def recover_progress(rows,lookup):
    """Require a contiguous stored prefix and recover global next track ID."""
    previous=[];previous_shot=previous_id=None;next_id=1;start=0;gap=False
    for fid,shot in rows:
        old=lookup(fid)
        if old is None:
            gap=True
            continue
        if gap:raise ValueError("noncontiguous inference checkpoint; repair explicitly before resume")
        previous=old["detections"]
        previous_shot=shot;previous_id=fid
        next_id=max([next_id]+[x["track_id"]+1 for x in previous])
        start+=1
    return start,previous,previous_shot,previous_id,next_id


def infer(root,digest,detector_path,pose_path=None,batch_size=4,device="cpu",gpu_fraction=.5,
          person_candidate=False,pool_version=None,conf=.2,
          should_stop=lambda:False,pose_prediction_hash=None):
    """Suit-specific inference or explicitly untrusted generic-person screening."""
    if not 1<=batch_size<=16 or not .1<=gpu_fraction<=.9 or not .01<=conf<=.95:
        raise ValueError("batch size or GPU cap out of range")
    detector_path=Path(detector_path).resolve(strict=True)
    if pose_prediction_hash and pose_path:raise ValueError("choose a pose weight or existing pose predictions")
    pose_path=Path(pose_path).resolve(strict=True) if pose_path else None
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("install optional ultralytics and torch locally") from exc
    if str(device).startswith("cuda") or str(device).isdigit():
        import torch
        if not torch.cuda.is_available(): raise ValueError("CUDA not available")
        torch.cuda.set_per_process_memory_fraction(gpu_fraction)
    detector=YOLO(str(detector_path))
    names=_names_map(detector.names)
    accepted=("person",) if person_candidate else ("ironman","ironmansuit")
    valid_ids={int(k) for k,v in names.items() if v.lower().replace("_","").replace(" ","") in accepted}
    if not valid_ids:
        raise ValueError("matching detector class absent; use --person-candidate only for untrusted screening")
    pose_model=YOLO(str(pose_path)) if pose_path else None
    detector_digest=_digest(detector_path)
    pose_digest=_digest(pose_path) if pose_path else None
    model_hash=hashlib.sha256(json.dumps([detector_digest,pose_digest,
        MAPPING_VERSION,TRACK_VERSION,person_candidate,conf,640,pool_version,
        pose_prediction_hash]).encode()).hexdigest()
    db=connect(root)
    db.execute("""CREATE TABLE IF NOT EXISTS predictions(
        source_hash TEXT NOT NULL,frame_id INTEGER NOT NULL,model_hash TEXT NOT NULL,
        shot_id INTEGER NOT NULL,payload TEXT NOT NULL,
        PRIMARY KEY(source_hash,frame_id,model_hash))""")
    source=db.execute("SELECT * FROM sources WHERE hash=? AND state='COMPLETE'",(digest,)).fetchone()
    if not source: raise ValueError("video source missing")
    if pose_prediction_hash:
        available=db.execute("SELECT COUNT(*),MIN(frame_id),MAX(frame_id) FROM predictions WHERE source_hash=? AND model_hash=?",
                             (digest,pose_prediction_hash)).fetchone()
        if tuple(available)!=(source["declared_frames"],0,source["declared_frames"]-1):
            raise ValueError("reuse requires a complete same-source full-video pose prediction set")
    folder=Path(root)/"references"/"frames"/digest
    if not (folder/f'{source["declared_frames"]-1:06d}.jpg').exists():
        raise ValueError("materialize exact frame cache first")
    if pool_version:
        rows=list(db.execute("SELECT frame_id,shot_id FROM review_pool WHERE source_hash=? AND version=? ORDER BY frame_id",
                             (digest,pool_version)))
        if not rows: raise ValueError("review pool missing")
    else:
        rows=list(db.execute("SELECT frame_id,shot_id FROM frames WHERE source_hash=? ORDER BY frame_id",(digest,)))
    def lookup(fid):
        old=db.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=? AND model_hash=?",
                       (digest,fid,model_hash)).fetchone()
        return json.loads(old[0]) if old else None
    start,previous,previous_shot,previous_id,next_id=recover_progress(rows,lookup)
    recent=[]
    for oldrow in rows[max(0,start-3):start]:
        old=lookup(oldrow["frame_id"])
        if old:
            recent.extend({**x,"frame_id":oldrow["frame_id"],"shot_id":oldrow["shot_id"]}
                          for x in old["detections"])
    stored=db.execute("SELECT COUNT(*) FROM predictions WHERE source_hash=? AND model_hash=?",(digest,model_hash)).fetchone()[0]
    if stored!=start:raise ValueError("out-of-scope inference rows in checkpoint")
    processed=0
    for pos in range(start,len(rows),batch_size):
        if should_stop(): break
        chunk=rows[pos:pos+batch_size]
        paths=[str(folder/f'{row["frame_id"]:06d}.jpg') for row in chunk]
        detected=detector.predict(source=paths,device=device,conf=conf,imgsz=640,verbose=False)
        poses=pose_model.predict(source=paths,device=device,conf=conf,imgsz=640,verbose=False) if pose_model else [None]*len(chunk)
        if len(detected)!=len(chunk) or len(poses)!=len(chunk): raise ValueError("model omitted frame")
        for row,result,pose_result in zip(chunk,detected,poses):
            items=[]
            boxes=result.boxes
            if boxes is not None:
                for bbox,confidence,cls in zip(boxes.xyxy.cpu().tolist(),boxes.conf.cpu().tolist(),boxes.cls.cpu().tolist()):
                    if int(cls) not in valid_ids: continue
                    items.append({"bbox":[float(x) for x in bbox],
                                  "bbox_norm":[bbox[0]/source["width"],bbox[1]/source["height"],
                                               bbox[2]/source["width"],bbox[3]/source["height"]],
                                  "raw_model_confidence":float(confidence),
                                  "pose_2d":{},"review_status":"NEEDS_REVIEW","suit_variant":"UNKNOWN"})
            if pose_result is not None and pose_result.boxes is not None and pose_result.keypoints is not None:
                pose_boxes=pose_result.boxes.xyxy.cpu().tolist()
                pose_points=pose_result.keypoints.data.cpu().tolist()
                matches=sorted(((iou(item["bbox"],pbox),i,j) for i,item in enumerate(items)
                                for j,pbox in enumerate(pose_boxes)),reverse=True)
                used_items=set();used_poses=set()
                for overlap,i,j in matches:
                    if overlap<.4: break
                    if i not in used_items and j not in used_poses:
                        points,schema=map_keypoints(pose_points[j],source["width"],source["height"])
                        items[i]["pose_2d"]=points
                        items[i]["keypoint_schema"]=schema
                        used_items.add(i);used_poses.add(j)
            if pose_prediction_hash:
                reuse=db.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=? AND model_hash=?",
                                 (digest,row["frame_id"],pose_prediction_hash)).fetchone()
                items=match_reused_poses(items,json.loads(reuse[0])["detections"],pose_prediction_hash)
            candidates=recent_candidates(recent,row["frame_id"],row["shot_id"])
            items,next_id=assign_tracks(candidates,items,next_id,bool(candidates))
            payload={"detections":items,"model_hash":model_hash,"source_kind":"FILM",
                     "status":"UNVERIFIED_PERSON_CANDIDATE" if person_candidate else "UNVERIFIED_INFERENCE",
                     "camera_view":"UNKNOWN","mapping_version":MAPPING_VERSION,
                     "tracking_version":TRACK_VERSION,"confidence_threshold":conf,
                     "detector_weight_sha256":detector_digest,"pose_weight_sha256":pose_digest,
                     "pose_prediction_hash":pose_prediction_hash}
            db.execute("INSERT INTO predictions VALUES (?,?,?,?,?)",
                       (digest,row["frame_id"],model_hash,row["shot_id"],json.dumps(payload,sort_keys=True)))
            previous=items;previous_shot=row["shot_id"];previous_id=row["frame_id"];processed+=1
            recent=candidates+[{**x,"frame_id":row["frame_id"],"shot_id":row["shot_id"]} for x in items]
        db.commit()
    total=db.execute("SELECT COUNT(*) FROM predictions WHERE source_hash=? AND model_hash=?",(digest,model_hash)).fetchone()[0]
    db.close()
    return {"source_kind":"FILM","model_hash":model_hash,"processed_this_run":processed,
            "frames_with_inference":total,"scope":"pool:"+pool_version if pool_version else "full_video",
            "complete":total==len(rows),
            "verification":"UNVERIFIED; benchmark against manual sample before training"}


def retrack_predictions(root,digest,source_model_hash):
    """Versioned repair of complete historical predictions without rerunning YOLO."""
    db=connect(root)
    source=list(db.execute("SELECT frame_id,shot_id,payload FROM predictions WHERE source_hash=? AND model_hash=? ORDER BY frame_id",
                           (digest,source_model_hash)))
    count=db.execute("SELECT decoded_frames FROM sources WHERE hash=?",(digest,)).fetchone()
    if not count or len(source)!=count[0] or any(r["frame_id"]!=i for i,r in enumerate(source)):
        raise ValueError("retracking requires a complete full-video prediction sequence")
    target=hashlib.sha256(json.dumps([source_model_hash,TRACK_VERSION,"retrack"]).encode()).hexdigest()
    existing=db.execute("SELECT COUNT(*) FROM predictions WHERE source_hash=? AND model_hash=?",(digest,target)).fetchone()[0]
    if existing not in (0,len(source)):raise ValueError("partial retrack checkpoint; repair explicitly")
    if not existing:
        recent=[];next_id=1
        for index,row in enumerate(source):
            payload=json.loads(row["payload"])
            # Retain detector order and raw predictions but replace visual track IDs.
            items=[{k:v for k,v in x.items() if k!="track_id"} for x in payload["detections"]]
            candidates=recent_candidates(recent,row["frame_id"],row["shot_id"])
            items,next_id=assign_tracks(candidates,items,next_id,bool(candidates))
            payload["detections"]=items;payload["model_hash"]=target
            payload["tracking_version"]=TRACK_VERSION;payload["derived_from_model_hash"]=source_model_hash
            db.execute("INSERT INTO predictions VALUES (?,?,?,?,?)",
                       (digest,row["frame_id"],target,row["shot_id"],json.dumps(payload,sort_keys=True)))
            recent=candidates+[{**x,"frame_id":row["frame_id"],"shot_id":row["shot_id"]} for x in items]
            if index%250==249:db.commit()
        db.commit()
    db.close()
    return {"model_hash":target,"frames":len(source),"status":"RETRACKED_UNVERIFIED", "version":TRACK_VERSION}
