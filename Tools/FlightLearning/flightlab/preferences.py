"""Versioned pairwise votes and conservative Bradley–Terry training."""
import json
import math
from pathlib import Path
import sqlite3
import time

from .protocol import canonical_hash
from .registry import atomic_write


def connect(root):
    path=Path(root)/"preferences.sqlite"
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""CREATE TABLE IF NOT EXISTS votes(
       id INTEGER PRIMARY KEY AUTOINCREMENT, pair_id TEXT NOT NULL, revision INTEGER NOT NULL,
       group_id TEXT NOT NULL, build_hash TEXT NOT NULL, feature_a TEXT NOT NULL,
       feature_b TEXT NOT NULL, choice TEXT NOT NULL, tags TEXT NOT NULL,
       note TEXT NOT NULL, created_at REAL NOT NULL, UNIQUE(pair_id,revision));""")
    return db


def record_vote(db,pair_id,group_id,build_hash,features_a,features_b,choice,tags=(),note=""):
    if choice not in ("A","B","EQUAL","NEITHER","SKIP"):
        raise ValueError("invalid vote")
    if not pair_id or not group_id or not build_hash or set(features_a)!=set(features_b) or not features_a:
        raise ValueError("incompatible replay pair")
    for value in list(features_a.values())+list(features_b.values()):
        if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value):
            raise ValueError("features must be measured finite numbers")
    revision=db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM votes WHERE pair_id=?",(pair_id,)).fetchone()[0]
    db.execute("INSERT INTO votes(pair_id,revision,group_id,build_hash,feature_a,feature_b,choice,tags,note,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
               (pair_id,revision,group_id,build_hash,json.dumps(features_a,sort_keys=True),
                json.dumps(features_b,sort_keys=True),choice,json.dumps(list(tags)),note,time.time()))
    db.commit()
    return revision


def train(root,min_votes=50):
    import numpy as np
    from .motion import group_split
    with connect(root) as db:
        rows=list(db.execute("""SELECT * FROM votes v WHERE revision=(SELECT MAX(revision) FROM votes
                         WHERE pair_id=v.pair_id) AND choice IN ('A','B')"""))
    if len(rows)<min_votes:
        return {"status":"DISABLED","usable_votes":len(rows),"reason":f"requires {min_votes} A/B votes"}
    groups=group_split([r["group_id"] for r in rows])
    if min(len(s) for s in groups.values())<1:
        return {"status":"DISABLED","usable_votes":len(rows),"reason":"insufficient distinct scenario groups"}
    names=sorted(json.loads(rows[0]["feature_a"]))
    if any(sorted(json.loads(r["feature_a"]))!=names or sorted(json.loads(r["feature_b"]))!=names for r in rows):
        raise ValueError("feature schemas differ")
    x=np.array([[json.loads(r["feature_a"])[k]-json.loads(r["feature_b"])[k] for k in names] for r in rows])
    y=np.array([1.0 if r["choice"]=="A" else 0.0 for r in rows])
    partition=np.array(["train" if r["group_id"] in groups["train"] else
                        "validation" if r["group_id"] in groups["validation"] else "test" for r in rows])
    if min(sum(partition==p) for p in ("train","validation","test"))<5:
        return {"status":"DISABLED","usable_votes":len(rows),"reason":"too few votes in a grouped split"}
    scale=np.std(x[partition=="train"],axis=0)
    scale=np.where(scale<1e-8,1.0,scale)
    x=x/scale
    w=np.zeros(len(names)); regularization=.05
    for _ in range(1000):
        logits=np.clip(x[partition=="train"]@w,-30,30)
        prob=1/(1+np.exp(-logits))
        grad=x[partition=="train"].T@(prob-y[partition=="train"])/sum(partition=="train")+regularization*w
        w-=.05*grad
    def accuracy(split):
        mask=partition==split
        return float(np.mean(((x[mask]@w)>0)==(y[mask]>.5)))
    source_hash=canonical_hash([(r["pair_id"],r["revision"],r["choice"]) for r in rows])
    model={"model":"regularized_bradley_terry_v1","feature_names":names,
           "weights":w.tolist(),"scale":scale.tolist(),"source_vote_hash":source_hash,
           "counts":{k:int(sum(partition==k)) for k in ("train","validation","test")},
           "validation_accuracy":accuracy("validation"),"test_accuracy":accuracy("test"),
           "regularization":regularization,"grouped_by":"scenario/clip group"}
    path=Path(root)/"models"/("preference-"+source_hash[:12]+".json")
    atomic_write(path,json.dumps(model,indent=2))
    return {"status":"TRAINED","model_path":str(path),**model}
