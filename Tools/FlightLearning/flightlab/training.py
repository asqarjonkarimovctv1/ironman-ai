"""Versioned, shot-grouped YOLO datasets and local RTX training lifecycle."""
import hashlib
import json
from pathlib import Path
import shutil

from .references import LANDMARKS, connect, frame_annotation


def _bbox_line(box):
    x1,y1,x2,y2=box
    return [0,(x1+x2)/2,(y1+y2)/2,x2-x1,y2-y1]


def _pose_line(annotation):
    values=_bbox_line(annotation["bbox"])
    for name in LANDMARKS:
        point=annotation.get("pose_2d",{}).get(name)
        if point and point.get("manuallyVerified") and point.get("confidence",0)>=.5:
            values.extend((point["x"],point["y"],2))
        else:
            values.extend((0,0,0))
    return values


def _render(values):
    return " ".join(str(x) if isinstance(x,int) else f"{x:.8f}" for x in values)+"\n"


def export_dataset(root,digest,pool_version,task="detect",min_positive=30,min_negative=20,
                   min_pose_frames=20):
    if task not in ("detect","pose"): raise ValueError("task must be detect or pose")
    db=connect(root)
    rows=list(db.execute("SELECT frame_id,shot_id,split FROM review_pool WHERE source_hash=? AND version=? ORDER BY frame_id",
                         (digest,pool_version)))
    if not rows: raise ValueError("selected review pool missing")
    labels=[]
    for row in rows:
        annotation=frame_annotation(db,digest,row["frame_id"])
        if not annotation or annotation.get("review_status")!="VERIFIED":continue
        presence=annotation.get("presence")
        if presence=="NOT_VISIBLE":
            if task=="detect": labels.append((row,annotation,""))
        elif presence=="VISIBLE" and annotation.get("bbox"):
            if task=="detect": labels.append((row,annotation,_render(_bbox_line(annotation["bbox"]))))
            else:
                num=sum(bool(p and p.get("manuallyVerified") and p.get("confidence",0)>=.5)
                        for p in annotation.get("pose_2d",{}).values())
                if num>=8: labels.append((row,annotation,_render(_pose_line(annotation))))
    positives=sum(a["presence"]=="VISIBLE" for _,a,_ in labels)
    negatives=sum(a["presence"]=="NOT_VISIBLE" for _,a,_ in labels)
    if task=="detect" and (positives<min_positive or negatives<min_negative):
        raise ValueError(f"insufficient verified detect data: {positives} positives/{negatives} negatives; "
                         f"need {min_positive}/{min_negative}")
    if task=="pose" and positives<min_pose_frames:
        raise ValueError(f"insufficient verified full pose data: {positives}; need {min_pose_frames}")
    splits={k:{r["shot_id"] for r,a,l in labels if r["split"]==k} for k in ("train","validation","test")}
    if any(not v for v in splits.values()) or any(splits[a]&splits[b] for a,b in
       (("train","validation"),("train","test"),("validation","test"))):
        raise ValueError("empty split or shot leakage")
    provenance=[(r["frame_id"],r["shot_id"],r["split"],a["presence"],l) for r,a,l in labels]
    version=hashlib.sha256(json.dumps([digest,pool_version,task,provenance],sort_keys=True).encode()).hexdigest()[:16]
    output=Path(root)/"datasets"/f"{task}-{version}"
    folder=Path(root)/"references"/"frames"/digest
    if output.exists():
        manifest=json.loads((output/"manifest.json").read_text())
        if manifest["version"]!=version:raise ValueError("dataset version collision")
        return manifest
    for row,annotation,line in labels:
        split="val" if row["split"]=="validation" else row["split"]
        im=folder/f'{row["frame_id"]:06d}.jpg'
        if not im.is_file(): raise ValueError(f"exact frame absent: {im}")
        image_dir=output/split/"images"; label_dir=output/split/"labels"
        image_dir.mkdir(parents=True,exist_ok=True);label_dir.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(im,image_dir/im.name)
        (label_dir/f'{row["frame_id"]:06d}.txt').write_text(line)
    yaml=f"path: '{output.as_posix()}'\ntrain: train/images\nval: val/images\ntest: test/images\nnames:\n  0: ironman\n"
    if task=="pose":yaml+=f"kpt_shape: [{len(LANDMARKS)}, 3]\n"
    (output/"dataset.yaml").write_text(yaml)
    counts={k:sum(r["split"]==k for r,a,l in labels) for k in ("train","validation","test")}
    manifest={"version":version,"task":task,"source_hash":digest,"pool_version":pool_version,
              "positive":positives,"negative":negatives,"counts":counts,
              "shot_groups":{k:sorted(v) for k,v in splits.items()},
              "landmark_order":LANDMARKS if task=="pose" else None,
              "yaml":str(output/"dataset.yaml"),"path":str(output),
              "label_policy":"human verified only; unknown frames excluded; no 3D physics"}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2))
    db.close()
    return manifest


def train_local(root,manifest_path,base_weights=None,epochs=80,batch=4,imgsz=640,device="0",resume=None):
    if not 1<=epochs<=500 or not 1<=batch<=16 or imgsz not in (512,640,768):
        raise ValueError("training budget outside supported RTX 3060 range")
    manifest=json.loads(Path(manifest_path).read_text())
    dataset=Path(manifest["yaml"])
    if not dataset.is_file() or Path(manifest["path"]).resolve()!=Path(manifest_path).parent.resolve():
        raise ValueError("dataset manifest/path mismatch")
    try:
        from ultralytics import YOLO
        import torch
    except ImportError as exc:
        raise RuntimeError("install local CUDA PyTorch and ultralytics") from exc
    if str(device).startswith("0") and not torch.cuda.is_available():
        raise ValueError("CUDA unavailable; choose CPU explicitly for a smoke test")
    root=Path(root).resolve()
    runs=root/"models"/manifest["task"]
    runs.mkdir(parents=True,exist_ok=True)
    if resume:
        checkpoint=Path(resume).resolve(strict=True)
        if not checkpoint.is_relative_to(runs) or checkpoint.name!="last.pt":
            raise ValueError("resume requires this lab's last.pt")
        lineage=json.loads((checkpoint.parent.parent/"lineage.json").read_text())
        if lineage["dataset_version"]!=manifest["version"]:
            raise ValueError("cannot resume on a different dataset version")
        model=YOLO(str(checkpoint))
        result=model.train(resume=True)
        run_path=checkpoint.parent.parent
    else:
        if not base_weights:raise ValueError("new training run requires local pretrained base weights")
        weights=Path(base_weights).resolve(strict=True)
        run_name=f'{manifest["task"]}-{manifest["version"]}'
        run_path=runs/run_name
        if run_path.exists():raise ValueError("run already exists; use explicit resume or a new dataset version")
        run_path.mkdir()
        from .inference import _digest
        lineage={"dataset_version":manifest["version"],"source_hash":manifest["source_hash"],
                 "base_weight":str(weights),"base_weight_sha256":_digest(weights),
                 "task":manifest["task"],"seed":42,"image_size":imgsz}
        (run_path/"lineage.json").write_text(json.dumps(lineage,indent=2))
        model=YOLO(str(weights))
        result=model.train(data=str(dataset),epochs=epochs,batch=batch,imgsz=imgsz,
                           device=device,workers=2,project=str(runs),name=run_name,
                           exist_ok=True,save=True,save_period=5,amp=str(device)!="cpu",cache=False)
    best=run_path/"weights"/"best.pt"
    if not best.exists(): raise ValueError("training produced no best checkpoint")
    return {"status":"TRAINED_LOCAL","dataset_version":manifest["version"],
            "checkpoint":str(best),"last":str(run_path/"weights"/"last.pt"),
            "validation":"Ultralytics training validation; independent test pending"}
