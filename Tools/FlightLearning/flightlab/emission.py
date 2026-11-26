"""Conservative visual light candidates near wrists and ankles; not thrust."""
import hashlib
import json
from pathlib import Path

import numpy as np

from .references import connect

VERSION="emission-bright-ring-v1"
JOINTS={"left_palm":("left_palm","left_wrist"),
        "right_palm":("right_palm","right_wrist"),
        "left_foot":("left_foot","left_ankle"),
        "right_foot":("right_foot","right_ankle")}


def brightness_candidate(gray,point,box):
    """Image patch versus local ring. Unknown when the landmark is unreliable."""
    if not point or point.get("confidence",0)<.35:return {"state":"UNKNOWN","confidence":0}
    height,width=gray.shape
    x=int(point["x"]*width);y=int(point["y"]*height)
    if not 0<=x<width or not 0<=y<height:return {"state":"UNKNOWN","confidence":0}
    radius=max(4,min(16,round((box[2]-box[0])*.07)))
    yy,xx=np.ogrid[max(0,y-3*radius):min(height,y+3*radius+1),
                   max(0,x-3*radius):min(width,x+3*radius+1)]
    distance=(xx-x)**2+(yy-y)**2
    crop=gray[max(0,y-3*radius):min(height,y+3*radius+1),
              max(0,x-3*radius):min(width,x+3*radius+1)]
    inner=crop[distance<=radius**2]
    ring=crop[(distance>(2*radius)**2)&(distance<=(3*radius)**2)]
    if len(inner)<12 or len(ring)<12:return {"state":"UNKNOWN","confidence":0}
    core=float(np.quantile(inner,.85));background=float(np.median(ring))
    contrast=core-background
    candidate=core>=190 and contrast>=45
    return {"state":"BRIGHT_PATCH_CANDIDATE" if candidate else "NO_BRIGHT_PATCH",
            "confidence":round(min(.85,max(.1,contrast/130)) if candidate else .2,3),
            "core_luma":round(core,1),"local_contrast":round(contrast,1),
            "warning":"local light includes reflections, fire and camera effects"}


def frame_emissions(image,detections):
    from PIL import Image
    with Image.open(image) as im:gray=np.asarray(im.convert("L"))
    results=[]
    for d in detections:
        joints={}
        for emitter,options in JOINTS.items():
            point=next((d.get("pose_2d",{}).get(j) for j in options if d.get("pose_2d",{}).get(j)),None)
            candidate=brightness_candidate(gray,point,d["bbox"])
            candidate["landmark_used"]=next((j for j in options if d.get("pose_2d",{}).get(j)),None)
            joints[emitter]=candidate
        results.append({"track_id":d["track_id"],"emitters":joints})
    return results


def scan_emissions(root,digest,model_hash,output_path):
    """Versioned per-frame review proposals and consecutive visible-effect events."""
    db=connect(root)
    rows=list(db.execute("SELECT p.frame_id,p.shot_id,p.payload,f.pts FROM predictions p JOIN frames f USING(source_hash,frame_id) "
                         "WHERE p.source_hash=? AND p.model_hash=? ORDER BY p.frame_id",(digest,model_hash)))
    if not rows:raise ValueError("prediction model not found")
    version=hashlib.sha256(json.dumps([model_hash,VERSION]).encode()).hexdigest()
    db.execute("CREATE TABLE IF NOT EXISTS emission_candidates(source_hash TEXT,frame_id INTEGER,model_hash TEXT, "
               "version TEXT,payload TEXT,PRIMARY KEY(source_hash,frame_id,version))")
    folder=Path(root)/"references"/"frames"/digest
    events=[];open_events={};scanned=0;bright=0
    for row in rows:
        fid=row["frame_id"]
        old=db.execute("SELECT payload FROM emission_candidates WHERE source_hash=? AND frame_id=? AND version=?",
                       (digest,fid,version)).fetchone()
        if old:items=json.loads(old[0])["detections"]
        else:
            detections=json.loads(row["payload"])["detections"]
            image=folder/f"{fid:06d}.jpg"
            if not image.exists():raise ValueError(f"exact image absent: {image}")
            items=frame_emissions(image,detections) if detections else []
            db.execute("INSERT INTO emission_candidates VALUES (?,?,?,?,?)",
                       (digest,fid,model_hash,version,json.dumps({"detections":items,"status":"UNVERIFIED_VISUAL_LIGHT"})))
            scanned+=1
            if scanned%250==0:db.commit()
        current=set()
        for item in items:
            for emitter,proposal in item["emitters"].items():
                if proposal["state"]=="BRIGHT_PATCH_CANDIDATE":
                    bright+=1;key=(row["shot_id"],item["track_id"],emitter)
                    current.add(key)
                    if key not in open_events:open_events[key]=[fid,row["pts"],fid,row["pts"]]
                    elif open_events[key][2]==fid-1:
                        open_events[key][2:]=[fid,row["pts"]]
                    else:
                        start=open_events.pop(key)
                        if start[2]>start[0]:events.append((key,start))
                        open_events[key]=[fid,row["pts"],fid,row["pts"]]
        for key in list(open_events):
            if key not in current:
                span=open_events.pop(key)
                if span[2]>span[0]:events.append((key,span))
    for key,span in open_events.items():
        if span[2]>span[0]:events.append((key,span))
    db.commit();db.close()
    path=Path(output_path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w") as f:
        for (shot,track,emitter),(first,first_pts,last,last_pts) in events:
            f.write(json.dumps({"source_hash":digest,"model_hash":model_hash,"algorithm":VERSION,
                                "shot_id":shot,"track_id":track,"emitter":emitter,
                                "first_frame":first,"last_frame":last,"duration_s":last_pts-first_pts,
                                "status":"UNVERIFIED_VISUAL_LIGHT; NOT_THRUST"})+"\n")
    return {"source_hash":digest,"model_hash":model_hash,"version":version,"frames":len(rows),
            "newly_scanned":scanned,"bright_patch_instances":bright,"multi_frame_events":len(events),
            "events_path":str(path),"status":"UNVERIFIED_VISUAL_LIGHT"}
