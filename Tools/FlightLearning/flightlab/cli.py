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
            result = infer(data_dir,args.source_hash,args.detector,args.pose,args.batch_size,args.device,args.gpu_fraction)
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
