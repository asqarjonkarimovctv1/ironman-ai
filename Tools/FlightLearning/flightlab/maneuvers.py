"""Shot-local visual maneuver classifier. Film pixels never imply world velocity."""
import hashlib
import json
from pathlib import Path

from .references import EMITTERS, LANDMARKS, connect, frame_annotation

LABELS = ("hover", "takeoff", "landing", "forward_acceleration", "boost", "braking", "asymmetric_braking",
          "banked_turn", "body_roll", "sideways_flight", "recovery",
          "payload_flight", "confined_maneuver")
FEATURE_NAMES = ("box_w", "box_h", "box_cx", "box_cy", "box_conf", "pose_coverage",
                 "palm_emission", "palm_emission_seen", "foot_emission", "foot_emission_seen",
                 "box_observed") + tuple(
                 value for joint in LANDMARKS for value in (joint+"_x", joint+"_y", joint+"_seen"))


def frame_features(item, width, height, annotation=None):
    """Suit-centered, scale-normalized joints plus explicitly image-space box."""
    box = item.get("bbox_norm") if item else None
    if box is None and annotation: box = annotation.get("bbox")
    if box:
        x1,y1,x2,y2 = box
        bw=max(x2-x1,1e-5);bh=max(y2-y1,1e-5)
        base=[bw,bh,(x1+x2)/2,(y1+y2)/2,
              item.get("raw_model_confidence",0) if item else 1]
    else:
        x1=y1=0;bw=bh=1;base=[0]*5
    points=(annotation or {}).get("pose_2d") or (item or {}).get("pose_2d") or {}
    present=sum(bool(v and v.get("confidence",0)>=.25) for v in points.values())
    emit=(annotation or {}).get("repulsors",{})
    known=("VISIBLE_EMISSION","NO_VISIBLE_EMISSION")
    base.extend([present/len(LANDMARKS),
                 float(any(emit.get(k)=="VISIBLE_EMISSION" for k in EMITTERS[:2])),
                 float(any(emit.get(k) in known for k in EMITTERS[:2])),
                 float(any(emit.get(k)=="VISIBLE_EMISSION" for k in EMITTERS[2:4])),
                 float(any(emit.get(k) in known for k in EMITTERS[2:4])),
                 float(bool(box))])
    for joint in LANDMARKS:
        p=points.get(joint)
        if p and p.get("confidence",0)>=.25 and box:
            base.extend([(p["x"]-x1)/bw,(p["y"]-y1)/bh,1.])
        else:base.extend([0.,0.,0.])
    return [float(x) for x in base]


def _camera_guard(features):
    """Withhold size/position channels: pan, dolly and zoom cannot train maneuvers."""
    features=features.copy()
    features[:,:,0:4]=0
    return features


def _predictions(db,digest,model_hash,first,last):
    rows=list(db.execute("SELECT frame_id,payload FROM predictions WHERE source_hash=? AND model_hash=? "
                         "AND frame_id BETWEEN ? AND ? ORDER BY frame_id",(digest,model_hash,first,last)))
    return {r["frame_id"]:json.loads(r["payload"]) for r in rows}


def window(db,digest,model_hash,first,last,samples=24):
    """Dense full-video predictions in a single shot; missing frames stay masked."""
    frames=list(db.execute("SELECT frame_id,pts,shot_id,width,height FROM frames WHERE source_hash=? "
                           "AND frame_id BETWEEN ? AND ? ORDER BY frame_id",(digest,first,last)))
    if len(frames)!=last-first+1 or len({f["shot_id"] for f in frames})!=1:
        raise ValueError("maneuver window missing frames or crosses cut")
    pred=_predictions(db,digest,model_hash,first,last)
    if len(pred)<.8*len(frames):raise ValueError("dense inference coverage below 80%; run full-video inference")
    # Choose one persistent visual track. Identity is still a model hypothesis.
    counts={}
    for p in pred.values():
        for d in p["detections"]:counts[d["track_id"]]=counts.get(d["track_id"],0)+1
    if not counts:raise ValueError("no visual candidate in maneuver window")
    track=max(counts,key=lambda t:(counts[t],-t))
    if counts[track]<.4*len(frames):raise ValueError("track too fragmented for maneuver")
    indices=[round(i*(len(frames)-1)/(samples-1)) for i in range(samples)]
    values=[];mask=[]
    for idx in indices:
        f=frames[idx];p=pred.get(f["frame_id"])
        obj=next((d for d in p["detections"] if d["track_id"]==track),None) if p else None
        ann=frame_annotation(db,digest,f["frame_id"])
        values.append(frame_features(obj,f["width"],f["height"],ann if ann and ann.get("review_status")=="VERIFIED" else None))
        mask.append(int(obj is not None))
    return {"features":values,"mask":mask,"track_id":track,"shot_id":frames[0]["shot_id"],
            "duration_s":frames[-1]["pts"]-frames[0]["pts"],"coverage":len(pred)/len(frames),
            "track_coverage":counts[track]/len(frames)}


def export_motion(root,digest,model_hash,path):
    """Export human labeled segments and measured visual features, preserving provenance."""
    db=connect(root);output=Path(path);output.parent.mkdir(parents=True,exist_ok=True)
    segments=list(db.execute("SELECT s.* FROM segments s WHERE s.source_hash=? AND s.status='HUMAN_REVIEWED' "
                             "AND s.revision=(SELECT MAX(revision) FROM segments WHERE source_hash=s.source_hash "
                             "AND segment_id=s.segment_id) ORDER BY s.first_frame",(digest,)))
    records=[];skipped=[]
    for s in segments:
        labels=json.loads(s["labels"])
        if any(x not in LABELS for x in labels):
            skipped.append({"id":s["segment_id"],"reason":"unsupported label"});continue
        try:sample=window(db,digest,model_hash,s["first_frame"],s["last_frame"])
        except ValueError as exc:
            skipped.append({"id":s["segment_id"],"reason":str(exc)});continue
        records.append({"source_hash":digest,"source_kind":"FILM","camera_motion":"UNKNOWN",
                        "segment_id":s["segment_id"],"revision":s["revision"],
                        "first_frame":s["first_frame"],"last_frame":s["last_frame"],
                        "labels":labels,"phase":s["phase"],"model_hash":model_hash,
                        "input_status":"MODEL_FEATURES_HUMAN_SEGMENT_LABEL",**sample})
    db.close()
    with output.open("w",encoding="utf-8") as f:
        for record in records:f.write(json.dumps(record,sort_keys=True)+"\n")
    return {"path":str(output),"usable":len(records),"skipped":skipped,
            "feature_names":FEATURE_NAMES,"status":"NO_TRAINING_LABELS" if not records else "LABELED_2D_MOTION"}


def train_maneuver(root,dataset_path,epochs=60,device="cpu"):
    """Small CPU/CUDA temporal MLP; whole-shot validation, checkpoint and provenance."""
    import numpy as np
    import torch
    from torch import nn
    from .motion import group_split
    rows=[json.loads(s) for s in Path(dataset_path).read_text().splitlines() if s.strip()]
    groups=group_split([r["shot_id"] for r in rows])
    count={k:sum(r["shot_id"] in v for r in rows) for k,v in groups.items()}
    if len(rows)<30 or any(count[k]<5 or len(groups[k])<2 for k in groups):
        raise ValueError(f"need >=30 labeled segments and >=5 segments / 2 shots per split: {count}")
    signature=hashlib.sha256(Path(dataset_path).read_bytes()).hexdigest()[:16]
    out=Path(root)/"models"/"maneuver"/signature
    if out.exists():raise ValueError("run exists; create the next dataset version")
    out.mkdir(parents=True)
    torch.manual_seed(42)
    features=np.asarray([r["features"] for r in rows],dtype="float32")
    if features.shape!=(len(rows),24,len(FEATURE_NAMES)):raise ValueError("feature mapping mismatch")
    # Temporal differences use suit-relative joints; box center remains explicitly
    # camera contaminated. Keep masks rather than interpolating invisible tracks.
    features=_camera_guard(features)
    differences=np.diff(features,axis=1,prepend=features[:,:1])
    x=torch.from_numpy(np.concatenate([features,differences],axis=2).reshape(len(rows),-1))
    y=torch.tensor([[float(label in r["labels"]) for label in LABELS] for r in rows])
    model=nn.Sequential(nn.Linear(x.shape[1],128),nn.ReLU(),nn.Dropout(.15),nn.Linear(128,64),nn.ReLU(),nn.Linear(64,len(LABELS))).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=3e-4,weight_decay=.01)
    criterion=nn.BCEWithLogitsLoss()
    train=[i for i,r in enumerate(rows) if r["shot_id"] in groups["train"]]
    val=[i for i,r in enumerate(rows) if r["shot_id"] in groups["validation"]]
    best=float("inf");history=[]
    for epoch in range(epochs):
        model.train();optimizer.zero_grad()
        loss=criterion(model(x[train].to(device)),y[train].to(device));loss.backward();optimizer.step()
        model.eval()
        with torch.no_grad():v=float(criterion(model(x[val].to(device)),y[val].to(device)))
        history.append(v)
        torch.save({"weights":model.state_dict(),"labels":LABELS,"feature_names":FEATURE_NAMES,
                    "dataset_sha16":signature,"epoch":epoch,"validation_loss":v},out/"last.pt")
        if v<best:
            best=v;torch.save({"weights":model.state_dict(),"labels":LABELS,"feature_names":FEATURE_NAMES,
                               "dataset_sha16":signature,"epoch":epoch,"validation_loss":v},out/"best.pt")
    (out/"metrics.json").write_text(json.dumps({"splits":count,"shot_groups":{k:sorted(v) for k,v in groups.items()},
                                           "best_val_loss":best,"epochs":epochs,"unseen_test":"NOT_EVALUATED"},indent=2))
    return {"status":"TRAINED_LOCAL","checkpoint":str(out/"best.pt"),"split":count,
            "validation_loss":best,"test":"NOT_EVALUATED"}


def classify_shots(root,digest,model_hash,checkpoint,path,window_frames=48,stride=24,device="cpu"):
    """Apply a trained model across all proposed shots, writing tentative windows."""
    import numpy as np
    import torch
    from torch import nn
    if not 24<=window_frames<=240 or stride<1:raise ValueError("invalid temporal window")
    ck=torch.load(checkpoint,map_location=device,weights_only=False)
    if tuple(ck["labels"])!=LABELS or tuple(ck["feature_names"])!=FEATURE_NAMES:
        raise ValueError("maneuver checkpoint schema mismatch")
    model=nn.Sequential(nn.Linear(24*len(FEATURE_NAMES)*2,128),nn.ReLU(),nn.Dropout(.15),
                        nn.Linear(128,64),nn.ReLU(),nn.Linear(64,len(LABELS))).to(device)
    model.load_state_dict(ck["weights"]);model.eval()
    db=connect(root)
    shots=list(db.execute("SELECT first_frame,last_frame FROM shots WHERE source_hash=? ORDER BY shot_id",(digest,)))
    output=Path(path);output.parent.mkdir(parents=True,exist_ok=True)
    count=0;skipped=0
    with output.open("w") as f:
        for shot in shots:
            end=shot["last_frame"]
            for first in range(shot["first_frame"],end-window_frames+2,stride):
                last=first+window_frames-1
                try:w=window(db,digest,model_hash,first,last)
                except ValueError:skipped+=1;continue
                x=_camera_guard(np.asarray(w["features"],dtype="float32")[None])[0]
                diff=np.diff(x,axis=0,prepend=x[:1])
                feature=torch.from_numpy(np.concatenate([x,diff],axis=1).reshape(1,-1)).to(device)
                with torch.no_grad():prob=torch.sigmoid(model(feature))[0].cpu().tolist()
                f.write(json.dumps({"source_hash":digest,"model_hash":model_hash,"first_frame":first,
                                    "last_frame":last,"shot_id":w["shot_id"],"track_id":w["track_id"],
                                    "duration_s":w["duration_s"],"probabilities":dict(zip(LABELS,prob)),
                                    "status":"UNVERIFIED_MANEUVER_PROPOSAL","camera_motion":"UNKNOWN"})+"\n")
                count+=1
    db.close()
    return {"path":str(output),"windows":count,"skipped":skipped,
            "status":"UNVERIFIED; manually review, never a physical motion measurement"}
