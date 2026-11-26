"""Deterministic shot-diverse review pools; no automatic identity labels."""
import hashlib
import json
import math
import random
from pathlib import Path

from .motion import group_split
from .references import connect, frame_annotation


def _candidate_score(frame, selected_in_shot):
    # Coverage first; sampled image contrast/change/blur create visual variety.
    contrast = min(1, frame["quality"]/90)
    sharpness = min(1, frame["blur"]/15)
    change = min(1, frame["change"]/50)
    nearest = min((abs(frame["frame_id"]-fid) for fid in selected_in_shot), default=1000)
    return (3 if not selected_in_shot else 0) + \
           min(nearest/48,1)*.8 + .25*contrast + .2*sharpness + .2*change


def select_pool(root,digest,size=400,seed=42):
    if not 300<=size<=500: raise ValueError("initial review pool must be 300–500")
    db=connect(root)
    source=db.execute("SELECT * FROM sources WHERE hash=? AND state='COMPLETE'",(digest,)).fetchone()
    if source is None: raise ValueError("complete film index required")
    frames=list(db.execute("SELECT frame_id,pts,shot_id,quality,blur,change FROM frames WHERE source_hash=? ORDER BY frame_id",(digest,)))
    shots=list(db.execute("SELECT shot_id,first_frame,last_frame FROM shots WHERE source_hash=? ORDER BY shot_id",(digest,)))
    tasks=list(db.execute("SELECT * FROM tasks WHERE source_hash=? ORDER BY reference_id",(digest,)))
    by_id={f["frame_id"]:dict(f) for f in frames}
    selected={}
    def add(fid,reason):
        if fid not in selected: selected[fid]={**by_id[fid],"reason":reason}
    # Preserve every existing manual label, and give all 15 references dense coverage.
    for row in db.execute("SELECT DISTINCT frame_id FROM annotations WHERE source_hash=?",(digest,)):
        add(row[0],"existing_manual_review")
    for task in tasks:
        span=task["last_frame"]-task["first_frame"]
        for i in range(8):
            add(task["first_frame"]+round(span*i/7),f'{task["reference_id"]}_seed_review')
    if len(selected)>size: raise ValueError("existing anchors exceed pool size")
    # Ensure at least one representative per proposed shot. A median frame avoids
    # an edit boundary where content belongs to the previous shot.
    for shot in shots:
        if len(selected)>=size: break
        median=(shot["first_frame"]+shot["last_frame"])//2
        if not any(x["shot_id"]==shot["shot_id"] for x in selected.values()):
            add(median,"shot_coverage")
    # Fill remaining slots with varied within-shot quality/appearance, time and
    # motion proxies. These do not infer camera view or suit presence.
    rng=random.Random(seed)
    candidates=[]
    for shot in shots:
        rows=frames[shot["first_frame"]:shot["last_frame"]+1]
        if not rows: continue
        candidates.extend(dict(f) for f in (rows[0],rows[-1],
                          max(rows,key=lambda x:x["change"]),
                          min(rows,key=lambda x:x["quality"]),
                          max(rows,key=lambda x:x["quality"])))
        candidates.extend(dict(rows[i]) for i in range(0,len(rows),max(1,len(rows)//12)))
    rng.shuffle(candidates)
    while len(selected)<size:
        by_shot={}
        for item in selected.values():by_shot.setdefault(item["shot_id"],[]).append(item["frame_id"])
        options=[f for f in candidates if f["frame_id"] not in selected]
        if not options: raise ValueError("insufficient distinct frames")
        best=max(options,key=lambda f:(_candidate_score(f,by_shot.get(f["shot_id"],())),
                                       -f["frame_id"]))
        add(best["frame_id"],"visual_temporal_diversity")
    splits=group_split([x["shot_id"] for x in selected.values()],seed)
    version=hashlib.sha256(json.dumps([digest,size,seed,sorted(selected)],separators=(",", ":")).encode()).hexdigest()[:16]
    db.execute("""CREATE TABLE IF NOT EXISTS review_pool(source_hash TEXT,version TEXT,
        frame_id INTEGER,shot_id INTEGER,split TEXT,reason TEXT,status TEXT,
        PRIMARY KEY(source_hash,version,frame_id))""")
    for fid,item in sorted(selected.items()):
        split=next(k for k,v in splits.items() if item["shot_id"] in v)
        ann=frame_annotation(db,digest,fid)
        status="VERIFIED" if ann and ann.get("review_status")=="VERIFIED" else "NEEDS_REVIEW"
        db.execute("INSERT OR REPLACE INTO review_pool VALUES (?,?,?,?,?,?,?)",
                   (digest,version,fid,item["shot_id"],split,item["reason"],status))
    db.commit()
    counts={k:db.execute("SELECT COUNT(*) FROM review_pool WHERE source_hash=? AND version=? AND split=?",
                         (digest,version,k)).fetchone()[0] for k in splits}
    db.close()
    return {"source_hash":digest,"version":version,"selected_frames":len(selected),
            "reference_tasks":len(tasks),"shot_coverage":len({x["shot_id"] for x in selected.values()}),
            "splits":counts,"verified":sum(x["reason"]=="existing_manual_review" for x in selected.values()),
            "label_policy":"unreviewed presence/view/suit/pose UNKNOWN; negatives require human verification"}


def export_pool(root,digest,version,path):
    db=connect(root)
    rows=db.execute("""SELECT p.*,f.pts,f.quality,f.blur,f.change,f.presence
                       FROM review_pool p JOIN frames f USING(source_hash,frame_id)
                       WHERE p.source_hash=? AND p.version=? ORDER BY frame_id""",(digest,version))
    count=0
    with Path(path).open("w",encoding="utf-8") as out:
        for row in rows:
            item=dict(row)
            item["annotation"]=frame_annotation(db,digest,item["frame_id"])
            out.write(json.dumps(item,sort_keys=True)+"\n")
            count+=1
    db.close()
    return {"exported":count,"path":str(path),"version":version}
