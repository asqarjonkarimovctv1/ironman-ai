import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from flightlab.evaluate import evaluate, hard_gates, stop_time
from flightlab.experiment import baseline
from flightlab.optimize import train
from flightlab.protocol import BACKEND, DEFAULT, Hello, SCHEMA_HASH, validate_config, validate_reply
from flightlab.registry import Registry
from flightlab.toy import run_episode
from flightlab.dashboard import LabState, BACKEND as DASHBOARD_BACKEND


class FlightLabTests(unittest.TestCase):
    def test_replay_and_bad_traces(self):
        one = run_episode("S11", DEFAULT, 42)
        self.assertEqual(one, run_episode("S11", DEFAULT, 42))
        self.assertEqual(evaluate(one)["status"], "PASS")
        self.assertEqual(one["backend"], BACKEND)
        for mutator, reason in (
            (lambda p: p["trace"][1].update(vx_mps=float("nan")), "non_finite_or_missing"),
            (lambda p: p["trace"][1].update(engine_mask=0, thrust_n=[1, 0, 0, 0, 0, 0]), "forbidden_thrust"),
            (lambda p: p["trace"].pop(), "incomplete_episode"),
            (lambda p: p["trace"][0].update(f_up_n=1), "cut_violation"),
        ):
            corrupted = copy.deepcopy(one)
            mutator(corrupted)
            self.assertIn(reason, hard_gates(corrupted))
            self.assertIsNone(evaluate(corrupted)["loss"])

    def test_stop_censoring_and_protocol(self):
        trace = [{"vx_mps": 1}] * 10 + [{"vx_mps": 0.2}] * 10
        self.assertAlmostEqual(stop_time(trace), 0.2)
        self.assertIsNone(stop_time(trace[:19]))
        self.assertRaises(ValueError, validate_config, {**DEFAULT, "mass": 0})
        self.assertRaises(ValueError, validate_reply, "run", "episode", {"run_id": "stale"})

    def test_registry_recovery_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = baseline(tmp)
            again = baseline(tmp)
            self.assertEqual(first["candidate_id"], again["candidate_id"])
            self.assertTrue(all(e["cached"] for e in again["evidence"]))
            db = Registry(tmp)
            try:
                db.verify()
                path = next((Path(tmp) / "traces").iterdir())
                path.write_text("{}")
                with self.assertRaises(ValueError):
                    db.verify()
            finally:
                db.close()

    def test_optimizer_real_episodes_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = train(tmp, 16, 42)
            self.assertLess(result["best_train_loss"], result["baseline_train_loss"])
            self.assertLess(result["best_validation_loss"], result["baseline_validation_loss"])
            repeated = train(tmp, 16, 42)
            self.assertEqual(result["best_config"], repeated["best_config"])
            self.assertEqual(result["trials"], repeated["trials"])
            self.assertTrue(Path(result["checkpoint"]).exists())
            self.assertEqual(len(result["trials"]), 16)

    def test_optimizer_across_seeds(self):
        for seed in (7, 19, 42):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as tmp:
                result = train(tmp, 24, seed)
                self.assertLess(result["best_train_loss"], result["baseline_train_loss"])
                self.assertLess(result["best_validation_loss"], result["baseline_validation_loss"])

    def test_pause_resume_and_checkpoint_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = 0
            def stop():
                nonlocal calls
                calls += 1
                return calls > 4
            paused = train(tmp, 12, 11, stop)
            self.assertEqual(paused["status"], "PAUSED")
            self.assertEqual(len(paused["trials"]), 4)
            finished = train(tmp, 12, 11)
            self.assertEqual(finished["status"], "COMPLETED")
            self.assertEqual(len(finished["trials"]), 12)
            registry = Registry(tmp)
            try:
                before = registry.db.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
            finally:
                registry.close()
            train(tmp, 12, 11)
            registry = Registry(tmp)
            try:
                self.assertEqual(registry.db.execute("SELECT COUNT(*) FROM episodes").fetchone()[0], before)
            finally:
                registry.close()
            path = Path(finished["checkpoint"])
            state = json.loads(path.read_text())
            state["best_candidate_id"] = "tampered"
            path.write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, "checkpoint corrupt"):
                train(tmp, 12, 11)

    def test_dashboard_reads_real_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = LabState(tmp)
            self.assertEqual(lab.snapshot()["episodes"], 0)
            self.assertEqual(lab.snapshot()["backend"], DASHBOARD_BACKEND)
            lab.start(42, 2)
            lab.thread.join(timeout=20)
            snapshot = lab.snapshot()
            self.assertEqual(snapshot["state"], "COMPLETED")
            self.assertEqual(len(snapshot["trials"]), 2)
            with sqlite3.connect(Path(tmp) / "flightlab.sqlite") as db:
                self.assertEqual(snapshot["episodes"], db.execute("SELECT COUNT(*) FROM episodes").fetchone()[0])
            with self.assertRaises(ValueError):
                lab.start(42, 0)


if __name__ == "__main__":
    unittest.main()
