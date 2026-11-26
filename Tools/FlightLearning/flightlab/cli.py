import argparse
import json
import platform
import shutil
import signal
import sys

from .experiment import baseline
from .protocol import BACKEND, Hello
from .registry import Registry


def main(argv=None):
    parser = argparse.ArgumentParser(prog="flightlab", description=BACKEND)
    parser.add_argument("--data-dir", default=None, help="local evidence folder, outside Git")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    sub.add_parser("baseline")
    command_train = sub.add_parser("train")
    command_train.add_argument("--budget-candidates", type=int, default=32)
    command_train.add_argument("--seed", type=int, default=42)
    command_cma = sub.add_parser("train-cmaes")
    command_cma.add_argument("--generations", type=int, default=8)
    command_cma.add_argument("--seed", type=int, default=42)
    sub.add_parser("verify")
    dashboard = sub.add_parser("dashboard")
    dashboard.add_argument("--host", default="127.0.0.1")
    dashboard.add_argument("--port", type=int, default=8765)
    references = sub.add_parser("references", help="local cinematic reference dataset")
    refs = references.add_subparsers(dest="refs_command", required=True)
    imp = refs.add_parser("import-video")
    imp.add_argument("video")
    cache = refs.add_parser("materialize-frames")
    cache.add_argument("source_hash")
    cache.add_argument("--disk-reserve-gb", type=int, default=4)
    infer = refs.add_parser("infer")
    infer.add_argument("source_hash")
    infer.add_argument("--detector", required=True, help="local suit-trained YOLO weight path")
    infer.add_argument("--pose", help="optional local pose weight path")
    infer.add_argument("--batch-size", type=int, default=4)
    infer.add_argument("--device", default="cpu")
    infer.add_argument("--gpu-fraction", type=float, default=.5)
    infer.add_argument("--person-candidate", action="store_true", help="generic person models only; never verified Iron Man")
    infer.add_argument("--pool-version",help="only selected review pool; separate inference identity")
    infer.add_argument("--conf",type=float,default=.2,help="threshold chosen on validation shots")
    infer.add_argument("--reuse-pose-predictions",help="complete same-film full-video pose model hash; avoids recomputing pose")
    retrack=refs.add_parser("retrack")
    retrack.add_argument("source_hash");retrack.add_argument("model_hash")
    pool = refs.add_parser("select-pool")
    pool.add_argument("source_hash")
    pool.add_argument("--size",type=int,default=400)
    pool.add_argument("--seed",type=int,default=42)
    pool_export = refs.add_parser("export-pool")
    pool_export.add_argument("source_hash")
    pool_export.add_argument("version")
    pool_export.add_argument("file")
    bench = refs.add_parser("benchmark")
    bench.add_argument("source_hash")
    bench.add_argument("--weights",nargs="+",required=True)
    bench.add_argument("--device",default="cpu")
    bench.add_argument("--output",required=True)
    bench.add_argument("--pool-version")
    bench.add_argument("--split",choices=("train","validation","test"))
    bench.add_argument("--conf",type=float,default=.2)
    queue = refs.add_parser("review-queue")
    queue.add_argument("source_hash")
    queue.add_argument("pool_version")
    queue.add_argument("--model-hash")
    queue.add_argument("--other-model-hash")
    queue.add_argument("--limit",type=int,default=300)
    queue.add_argument("--split",choices=("train","validation","test"))
    dataset = refs.add_parser("export-dataset")
    dataset.add_argument("source_hash")
    dataset.add_argument("pool_version")
    dataset.add_argument("--task",choices=("detect","pose"),required=True)
    train_model=refs.add_parser("train-model")
    train_model.add_argument("manifest")
    train_model.add_argument("--base-weights",help="required for a new run, not for resume")
    train_model.add_argument("--epochs",type=int,default=80)
    train_model.add_argument("--batch",type=int,default=4)
    train_model.add_argument("--device",default="0")
    train_model.add_argument("--resume")
    motion=refs.add_parser("motion-dataset")
    motion.add_argument("source_hash");motion.add_argument("model_hash");motion.add_argument("file")
    maneuver=refs.add_parser("train-maneuver")
    maneuver.add_argument("file");maneuver.add_argument("--epochs",type=int,default=60)
    maneuver.add_argument("--device",default="cpu")
    classify=refs.add_parser("classify-maneuvers")
    classify.add_argument("source_hash");classify.add_argument("model_hash")
    classify.add_argument("checkpoint");classify.add_argument("file")
    classify.add_argument("--device",default="cpu")
    lights=refs.add_parser("scan-emissions")
    lights.add_argument("source_hash");lights.add_argument("model_hash");lights.add_argument("file")
    audit=refs.add_parser("audit-inference")
    audit.add_argument("source_hash");audit.add_argument("pool_version");audit.add_argument("model_hash")
    for name in ("report", "review", "export", "import-annotations"):
        cmd = refs.add_parser(name)
        cmd.add_argument("source_hash")
        if name in ("export", "import-annotations"):
            cmd.add_argument("file")
        if name == "review":
            cmd.add_argument("--port", type=int, default=8766)
    args = parser.parse_args(argv)
    data_dir = args.data_dir or __import__("os").environ.get("FLIGHTLAB_DATA_DIR")
    if args.command != "doctor" and not data_dir:
        parser.error("--data-dir or FLIGHTLAB_DATA_DIR is required (outside Git)")
    if args.command == "dashboard":
        from .dashboard import serve
        serve(data_dir, args.host, args.port)
        return
    if args.command == "references":
        from . import references as film
        if args.refs_command == "import-video":
            result = film.import_video(data_dir, args.video)
        elif args.refs_command == "materialize-frames":
            result = film.materialize_frames(data_dir, args.source_hash, args.disk_reserve_gb)
        elif args.refs_command == "infer":
            from .inference import infer
            result = infer(data_dir,args.source_hash,args.detector,args.pose,args.batch_size,args.device,args.gpu_fraction,args.person_candidate,args.pool_version,args.conf,
                           pose_prediction_hash=args.reuse_pose_predictions)
        elif args.refs_command == "retrack":
            from .inference import retrack_predictions
            result=retrack_predictions(data_dir,args.source_hash,args.model_hash)
        elif args.refs_command == "select-pool":
            from .selection import select_pool
            result = select_pool(data_dir,args.source_hash,args.size,args.seed)
        elif args.refs_command == "export-pool":
            from .selection import export_pool
            result = export_pool(data_dir,args.source_hash,args.version,args.file)
        elif args.refs_command == "benchmark":
            from .benchmark import benchmark
            result = benchmark(data_dir,args.source_hash,args.weights,args.device,pool_version=args.pool_version,split=args.split,conf=args.conf)
            __import__("pathlib").Path(args.output).write_text(json.dumps(result,indent=2))
        elif args.refs_command == "review-queue":
            from .active import build_queue
            result=build_queue(data_dir,args.source_hash,args.pool_version,args.model_hash,args.other_model_hash,args.limit,args.split)
            result={k:v for k,v in result.items() if k!="items"}
        elif args.refs_command == "export-dataset":
            from .training import export_dataset
            result=export_dataset(data_dir,args.source_hash,args.pool_version,args.task)
        elif args.refs_command == "train-model":
            from .training import train_local
            result=train_local(data_dir,args.manifest,args.base_weights,args.epochs,args.batch,device=args.device,resume=args.resume)
        elif args.refs_command == "motion-dataset":
            from .maneuvers import export_motion
            result=export_motion(data_dir,args.source_hash,args.model_hash,args.file)
        elif args.refs_command == "train-maneuver":
            from .maneuvers import train_maneuver
            result=train_maneuver(data_dir,args.file,args.epochs,args.device)
        elif args.refs_command == "classify-maneuvers":
            from .maneuvers import classify_shots
            result=classify_shots(data_dir,args.source_hash,args.model_hash,args.checkpoint,args.file,device=args.device)
        elif args.refs_command == "scan-emissions":
            from .emission import scan_emissions
            result=scan_emissions(data_dir,args.source_hash,args.model_hash,args.file)
        elif args.refs_command == "audit-inference":
            from .lifecycle import audit_full
            result=audit_full(data_dir,args.source_hash,args.pool_version,args.model_hash)
        elif args.refs_command == "review":
            from .reference_ui import serve
            serve(data_dir, args.source_hash, port=args.port)
            return
        else:
            with film.connect(data_dir) as db:
                if args.refs_command == "report": result = film.summary(db,args.source_hash)
                elif args.refs_command == "export": result = film.export_annotations(db,args.source_hash,args.file)
                else: result = film.import_annotations(db,args.source_hash,args.file)
        print(json.dumps(result, indent=2, sort_keys=True))
        return
    if args.command == "doctor":
        result = {"backend": BACKEND, "python": sys.version.split()[0],
                  "platform": platform.platform(), "unity_worker": "UNAVAILABLE",
                  "v4_repo": "UNAVAILABLE", "protocol": Hello().__dict__,
                  "free_disk_bytes": shutil.disk_usage(data_dir or ".").free}
    elif args.command == "baseline":
        result = baseline(data_dir)
    elif args.command in ("train", "train-cmaes"):
        if args.command == "train-cmaes":
            from .cmaes import train
        else:
            from .optimize import train
        stopping = False
        old_handler = signal.getsignal(signal.SIGINT)
        def request_stop(signum, frame):
            nonlocal stopping
            stopping = True
        signal.signal(signal.SIGINT, request_stop)
        try:
            budget = args.generations if args.command == "train-cmaes" else args.budget_candidates
            result = train(data_dir, budget, args.seed, lambda: stopping)
        finally:
            signal.signal(signal.SIGINT, old_handler)
    else:
        registry = Registry(data_dir)
        try:
            registry.verify()
            result = {"evidence": "verified", "backend": BACKEND}
        finally:
            registry.close()
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
