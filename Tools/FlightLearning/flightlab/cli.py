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
    sub.add_parser("verify")
    dashboard = sub.add_parser("dashboard")
    dashboard.add_argument("--host", default="127.0.0.1")
    dashboard.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    data_dir = args.data_dir or __import__("os").environ.get("FLIGHTLAB_DATA_DIR")
    if args.command != "doctor" and not data_dir:
        parser.error("--data-dir or FLIGHTLAB_DATA_DIR is required (outside Git)")
    if args.command == "dashboard":
        from .dashboard import serve
        serve(data_dir, args.host, args.port)
        return
    if args.command == "doctor":
        result = {"backend": BACKEND, "python": sys.version.split()[0],
                  "platform": platform.platform(), "unity_worker": "UNAVAILABLE",
                  "v4_repo": "UNAVAILABLE", "protocol": Hello().__dict__,
                  "free_disk_bytes": shutil.disk_usage(data_dir or ".").free}
    elif args.command == "baseline":
        result = baseline(data_dir)
    elif args.command == "train":
        from .optimize import train
        stopping = False
        old_handler = signal.getsignal(signal.SIGINT)
        def request_stop(signum, frame):
            nonlocal stopping
            stopping = True
        signal.signal(signal.SIGINT, request_stop)
        try:
            result = train(data_dir, args.budget_candidates, args.seed, lambda: stopping)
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
