"""Local immutable episode evidence and atomic experiment checkpoints."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from .protocol import canonical_hash

DDL = """
CREATE TABLE IF NOT EXISTS experiments (
 id TEXT PRIMARY KEY, algorithm TEXT NOT NULL, backend TEXT NOT NULL,
 schema_hash TEXT NOT NULL, seed INTEGER NOT NULL, status TEXT NOT NULL,
 created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS candidates (
 id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL REFERENCES experiments(id),
 config_json TEXT NOT NULL, config_hash TEXT NOT NULL, origin TEXT NOT NULL,
 UNIQUE(experiment_id,config_hash));
CREATE TABLE IF NOT EXISTS episodes (
 id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL REFERENCES candidates(id),
 scenario_id TEXT NOT NULL, seed INTEGER NOT NULL, status TEXT NOT NULL,
 termination TEXT NOT NULL, trace_path TEXT NOT NULL, trace_hash TEXT NOT NULL,
 result_json TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(candidate_id,scenario_id,seed));
CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY);
INSERT OR IGNORE INTO schema_migrations(version) VALUES (1);
"""


class Registry:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "flightlab.sqlite")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(DDL)

    def close(self):
        self.db.close()

    def experiment(self, experiment_id, algorithm, backend, schema_hash, seed):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO experiments VALUES (?,?,?,?,?,?,?)",
                            (experiment_id, algorithm, backend, schema_hash, seed, "running", datetime.now(timezone.utc).isoformat()))
            row = self.db.execute("SELECT algorithm,backend,schema_hash,seed FROM experiments WHERE id=?", (experiment_id,)).fetchone()
            if row != (algorithm, backend, schema_hash, seed):
                raise ValueError("experiment ID collision")

    def candidate(self, experiment_id, config, origin):
        h = canonical_hash(config)
        candidate_id = canonical_hash([experiment_id, h])[:24]
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO candidates VALUES (?,?,?,?,?)",
                            (candidate_id, experiment_id, json.dumps(config, sort_keys=True), h, origin))
            row = self.db.execute("SELECT config_json FROM candidates WHERE id=?", (candidate_id,)).fetchone()
            if json.loads(row[0]) != config:
                raise ValueError("candidate hash collision")
        return candidate_id

    def get_episode(self, candidate_id, scenario, seed):
        return self.db.execute("SELECT result_json,trace_path,trace_hash FROM episodes WHERE candidate_id=? AND scenario_id=? AND seed=?",
                               (candidate_id, scenario, seed)).fetchone()

    def episode(self, candidate_id, scenario, seed, payload, result):
        episode_id = canonical_hash([candidate_id, scenario, seed])[:24]
        trace = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"))
        trace_hash = canonical_hash(payload)
        path = (self.root / "traces" / (episode_id + ".json")).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("trace outside data root")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and canonical_hash(json.loads(path.read_text())) != trace_hash:
            raise ValueError("corrupt/duplicate trace evidence")
        if not path.exists():
            atomic_write(path, trace)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO episodes VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (episode_id, candidate_id, scenario, seed, result["status"], payload["termination"],
                             str(path.relative_to(self.root)), trace_hash, json.dumps(result, sort_keys=True),
                             datetime.now(timezone.utc).isoformat()))
            previous = self.get_episode(candidate_id, scenario, seed)
            if previous[2] != trace_hash or json.loads(previous[0]) != result:
                raise ValueError("duplicate episode evidence changed")
        return episode_id, path

    def verify(self):
        for eid, relpath, expected in self.db.execute("SELECT id,trace_path,trace_hash FROM episodes"):
            path = (self.root / relpath).resolve()
            if not path.is_relative_to(self.root) or not path.is_file() or canonical_hash(json.loads(path.read_text())) != expected:
                raise ValueError(f"corrupt or missing trace: {eid}")


def atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as tmp:
        tmp.write(content)
        tmp.flush()
        os.fsync(tmp.fileno())
        tmp_path = tmp.name
    os.replace(tmp_path, path)
