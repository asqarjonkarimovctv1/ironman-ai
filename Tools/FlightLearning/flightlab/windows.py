"""Local Windows workflow: evidence, review, dataset revisions and training."""
import argparse
import json
import os
from pathlib import Path

from . import references
from .active import build_queue
from .inference import infer
from .selection import select_pool
from .training import export_dataset, train_local


def base_weight(data,task):
    from ultralytics import YOLO
    folder=Path(data)/"models"/"pretrained"
    folder.mkdir(parents=True,exist_ok=True)
    name="yolo11n-pose.pt" if task=="pose" else "yolo11n.pt"
    old=Path.cwd()
    try:
        os.chdir(folder)
        YOLO(name) # official Ultralytics release asset; always outside Git
    finally:os.chdir(old)
    return str((folder/name).resolve(strict=True))


def main(argv=None):
    p=argparse.ArgumentParser(description="Local film AI workflow; evidence outside Git")
    p.add_argument("--data-dir",default=os.environ.get("FLIGHTLAB_DATA_DIR") or str(Path(os.environ.get("LOCALAPPDATA",Path.home()))/"IronManFlightLab"))
    sub=p.add_subparsers(dest="action",required=True)
    a=sub.add_parser("analyze");a.add_argument("video");a.add_argument("--detector");a.add_argument("--pose")
    a.add_argument("--batch",type=int,default=4);a.add_argument("--full-generic",action="store_true")
    a.add_argument("--conf",type=float,default=.2)
    t=sub.add_parser("train");t.add_argument("source_hash");t.add_argument("pool_version");t.add_argument("task",choices=("detect","pose","all"))
    t.add_argument("--weights");t.add_argument("--resume");t.add_argument("--epochs",type=int,default=80)
    q=sub.add_parser("requeue");q.add_argument("source_hash");q.add_argument("pool_version")
    q.add_argument("model_hash");q.add_argument("--other-model-hash")
    args=p.parse_args(argv);data=Path(args.data_dir).resolve();data.mkdir(parents=True,exist_ok=True)
    if args.action=="analyze":
        imported=references.import_video(data,args.video)
        digest=imported["source_hash"]
        references.materialize_frames(data,digest)
        pool=select_pool(data,digest)
        detector=args.detector or base_weight(data,"detect")
        pose=args.pose or (base_weight(data,"pose") if not args.detector else None)
        import torch
        device="0" if torch.cuda.is_available() else "cpu"
        screened=infer(data,digest,detector,pose,args.batch,device,.5,
                       person_candidate=not bool(args.detector),
                       pool_version=None if args.detector or args.full_generic else pool["version"],conf=args.conf)
        queue=build_queue(data,digest,pool["version"],screened["model_hash"])
        audit=None
        if args.detector and screened["complete"]:
            from .lifecycle import audit_full
            audit=audit_full(data,digest,pool["version"],screened["model_hash"])
        print(json.dumps({"source_hash":digest,"pool_version":pool["version"],"inference":screened,
                          "queue_version":queue["version"],"review":"flightlab --data-dir DATA references review HASH",
                          "audit":audit,
                          "model_status":audit["status"] if audit else "GENERIC_PERSON_CANDIDATES_ONLY"},indent=2))
    elif args.action=="train":
        if args.task=="all" and (args.weights or args.resume):
            p.error("all uses task-specific base weights and new dataset versions; resume one task explicitly")
        import torch
        device="0" if torch.cuda.is_available() else "cpu"
        reports={}
        for task in (("detect","pose") if args.task=="all" else (args.task,)):
            try:
                manifest=export_dataset(data,args.source_hash,args.pool_version,task)
                weights=args.weights or (base_weight(data,task) if not args.resume else None)
                trained=train_local(data,Path(manifest["path"])/"manifest.json",weights,epochs=args.epochs,
                                    device=device,resume=args.resume if args.task!="all" else None)
                from .benchmark import benchmark
                try:
                    validation=benchmark(data,args.source_hash,[trained["checkpoint"]],device,
                                         pool_version=args.pool_version,split="validation")
                    trained["validation_sample"]={k:v for k,v in validation["models"][0].items() if k!="per_frame"}
                except ValueError as exc:trained["validation_sample"]={"status":"INSUFFICIENT_VALIDATION_LABELS","reason":str(exc)}
                if task=="detect":
                    from .lifecycle import select_detector
                    try:trained["selection"]=select_detector(data,args.source_hash,args.pool_version,trained["checkpoint"],device)
                    except ValueError as exc:trained["selection"]={"promoted":False,"reason":str(exc)}
                reports[task]=trained
            except ValueError as exc:
                if args.task!="all":raise
                reports[task]={"status":"WAITING_FOR_VERIFIED_LABELS_OR_NEW_DATASET","reason":str(exc)}
        if args.task=="all" and reports.get("detect",{}).get("selection",{}).get("promoted"):
            screened=infer(data,args.source_hash,reports["detect"]["checkpoint"],
                           reports.get("pose",{}).get("checkpoint"),4,device,.5,
                           pool_version=args.pool_version)
            queue=build_queue(data,args.source_hash,args.pool_version,screened["model_hash"],split="train")
            reports["next_review_queue"]={"version":queue["version"],"queued":queue["queued"]}
        print(json.dumps(reports,indent=2))
    else:
        result=build_queue(data,args.source_hash,args.pool_version,args.model_hash,args.other_model_hash)
        print(json.dumps({k:v for k,v in result.items() if k!="items"},indent=2))


if __name__=="__main__":main()
