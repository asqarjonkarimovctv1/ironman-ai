"""Local film evidence. Images and the movie stay outside the Git worktree."""
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import time

LANDMARKS = ("head", "neck", "chest", "spine", "pelvis", "left_shoulder",
             "right_shoulder", "left_elbow", "right_elbow", "left_wrist",
             "right_wrist", "left_palm", "right_palm", "left_hip", "right_hip",
             "left_knee", "right_knee", "left_ankle", "right_ankle",
             "left_foot", "right_foot")
EMITTERS = ("left_palm", "right_palm", "left_foot", "right_foot",
            "left_back", "right_back")
VIEWS = ("FRONT", "REAR", "SIDE_LEFT", "SIDE_RIGHT", "TOP", "BOTTOM",
         "THREE_QUARTER", "POV", "UNKNOWN")
SEEDS = (("R01", 116.283, 118.160, "emergency_braking"),
         ("R02", 66.692, 69.200, "heavy_landing"),
         ("R03", 381.715, 384.200, "body_orientation"),
         ("R04", 409.409, 412.100, "brake_climb"),
         ("R05", 700.617, 702.452, "asymmetric_braking"),
         ("R06", 725.391, 726.351, "turn_boost"),
         ("R07", 39.700, 42.500, "loss_of_control"),
         ("R08", 69.100, 70.500, "palm_lift"),
         ("R09", 86.000, 88.300, "body_roll"),
         ("R10", 111.000, 114.500, "sideways_flight"),
         ("R11", 299.700, 303.600, "hover_to_cruise"),
         ("R12", 370.400, 373.000, "confined_maneuver"),
         ("R13", 439.000, 442.000, "payload_flight"),
         ("R14", 713.000, 715.000, "air_recovery"),
         ("R15", 731.500, 734.000, "asymmetric_landing"))


def _run(args):
    return subprocess.run(args, check=True, capture_output=True).stdout


def _hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def connect(root):
    path = Path(root) / "references" / "references.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS sources(hash TEXT PRIMARY KEY, local_path TEXT NOT NULL,
       duration REAL NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
       declared_frames INTEGER NOT NULL, decoded_frames INTEGER NOT NULL DEFAULT 0,
       state TEXT NOT NULL, imported_at REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS frames(source_hash TEXT NOT NULL, frame_id INTEGER NOT NULL,
       pts REAL NOT NULL, shot_id INTEGER, scene_id INTEGER, width INTEGER NOT NULL,
       height INTEGER NOT NULL, quality REAL, blur REAL, change REAL,
       presence TEXT NOT NULL DEFAULT 'UNKNOWN', visible_body_ratio REAL,
       annotation_status TEXT NOT NULL DEFAULT 'UNREVIEWED',
       PRIMARY KEY(source_hash,frame_id));
    CREATE TABLE IF NOT EXISTS shots(source_hash TEXT NOT NULL, shot_id INTEGER NOT NULL,
       first_frame INTEGER NOT NULL, last_frame INTEGER NOT NULL,
       boundary_kind TEXT NOT NULL, camera_view TEXT NOT NULL DEFAULT 'UNKNOWN',
       camera_motion TEXT NOT NULL DEFAULT 'UNKNOWN',
       PRIMARY KEY(source_hash,shot_id));
    CREATE TABLE IF NOT EXISTS tasks(source_hash TEXT NOT NULL, reference_id TEXT NOT NULL,
       first_frame INTEGER NOT NULL, last_frame INTEGER NOT NULL, suggested_label TEXT NOT NULL,
       status TEXT NOT NULL DEFAULT 'NEEDS_REVIEW',
       PRIMARY KEY(source_hash,reference_id));
    CREATE TABLE IF NOT EXISTS annotations(source_hash TEXT NOT NULL, frame_id INTEGER NOT NULL,
       revision INTEGER NOT NULL, payload TEXT NOT NULL, author TEXT NOT NULL,
       created_at REAL NOT NULL, PRIMARY KEY(source_hash,frame_id,revision));
    CREATE TABLE IF NOT EXISTS segments(source_hash TEXT NOT NULL, segment_id TEXT NOT NULL,
       revision INTEGER NOT NULL, first_frame INTEGER NOT NULL, last_frame INTEGER NOT NULL,
       labels TEXT NOT NULL, phase TEXT, status TEXT NOT NULL,
       PRIMARY KEY(source_hash,segment_id,revision));
    """)
    return db


def probe(path):
    data = json.loads(_run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height,nb_frames,duration,r_frame_rate",
                            "-of", "json", str(path)]))
    stream = data["streams"][0]
    return {"width": int(stream["width"]), "height": int(stream["height"]),
            "declared_frames": int(stream["nb_frames"]), "duration": float(stream["duration"])}


def pts_list(path):
    data = json.loads(_run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_frames", "-show_entries", "frame=best_effort_timestamp_time",
                            "-of", "json", str(path)]))
    return [float(f["best_effort_timestamp_time"]) for f in data["frames"]]


def _features(frame, previous):
    import numpy as np
    pixels = np.frombuffer(frame, dtype=np.uint8).reshape(90, 160)
    contrast = float(pixels.std())
    sharpness = float(np.abs(np.diff(pixels.astype(np.int16), axis=0)).mean())
    if previous is None:
        return contrast, sharpness, 0.0, None
    change = float(np.abs(pixels.astype(np.int16) - previous.astype(np.int16)).mean())
    return contrast, sharpness, change, pixels.copy()


def import_video(root, video, progress=None):
    """Decode every frame once; checkpoint every 250 frames. Resume recreates incomplete import."""
    video = Path(video).resolve(strict=True)
    metadata = probe(video)
    digest = _hash(video)
    db = connect(root)
    old = db.execute("SELECT * FROM sources WHERE hash=?", (digest,)).fetchone()
    if old and old["state"] == "COMPLETE" and old["decoded_frames"] == metadata["declared_frames"]:
        db.execute("UPDATE sources SET local_path=? WHERE hash=?", (str(video),digest))
        db.commit()
        db.close()
        return {"source_hash": digest, "decoded_frames": old["decoded_frames"], "cached": True}
    timestamps = pts_list(video)
    if len(timestamps) != metadata["declared_frames"] or any(b <= a for a, b in zip(timestamps, timestamps[1:])):
        raise ValueError("frame PTS count/order differs from declared frame count")
    db.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
               (digest, str(video), metadata["duration"], metadata["width"], metadata["height"],
                len(timestamps), 0, "IMPORTING", time.time()))
    for table in ("frames", "shots", "tasks"):
        db.execute(f"DELETE FROM {table} WHERE source_hash=?", (digest,))
    db.commit()
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v:0", "-an", "-sn",
           "-vf", "scale=160:90:flags=fast_bilinear,format=gray", "-vsync", "0",
           "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    previous = None
    shot = 0
    last_start = 0
    frame_count = 0
    size = 160 * 90
    try:
        while True:
            block = proc.stdout.read(size)
            if not block:
                break
            if len(block) != size or frame_count >= len(timestamps):
                raise ValueError("truncated/extra decoded frame")
            quality, blur, change, _ = _features(block, previous)
            # High pixel change is an unverified hard-cut proposal. Motion-heavy
            # shots can trigger it; manual review can correct boundaries.
            cut = previous is not None and change >= 43.0 and frame_count - last_start >= 3
            if cut:
                db.execute("UPDATE shots SET last_frame=? WHERE source_hash=? AND shot_id=?",
                           (frame_count - 1, digest, shot))
                shot += 1
                last_start = frame_count
            if frame_count == 0 or cut:
                db.execute("INSERT INTO shots(source_hash,shot_id,first_frame,last_frame,boundary_kind) VALUES (?,?,?,?,?)",
                           (digest, shot, frame_count, frame_count, "START" if frame_count == 0 else "CUT_CANDIDATE"))
            db.execute("INSERT INTO frames(source_hash,frame_id,pts,shot_id,scene_id,width,height,quality,blur,change) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (digest, frame_count, timestamps[frame_count], shot, None,
                        metadata["width"], metadata["height"], quality, blur, change))
            previous = __import__("numpy").frombuffer(block, dtype="uint8").reshape(90, 160).copy()
            frame_count += 1
            if frame_count % 250 == 0:
                db.execute("UPDATE sources SET decoded_frames=? WHERE hash=?", (frame_count, digest))
                db.commit()
                if progress:
                    progress(frame_count, len(timestamps))
        if proc.wait() or frame_count != len(timestamps):
            raise ValueError(f"decode count mismatch: {frame_count}/{len(timestamps)}; {proc.stderr.read().decode()[-400:]}")
        db.execute("UPDATE shots SET last_frame=? WHERE source_hash=? AND shot_id=?",
                   (frame_count - 1, digest, shot))
        for ref, start, end, label in SEEDS:
            first = min(range(frame_count), key=lambda i: abs(timestamps[i] - start))
            last = min(range(first, frame_count), key=lambda i: abs(timestamps[i] - end))
            db.execute("INSERT INTO tasks VALUES (?,?,?,?,?,'NEEDS_REVIEW')",
                       (digest, ref, first, last, label))
        db.execute("UPDATE sources SET decoded_frames=?,state='COMPLETE' WHERE hash=?", (frame_count, digest))
        db.commit()
        count = db.execute("SELECT COUNT(*) FROM shots WHERE source_hash=?", (digest,)).fetchone()[0]
        return {"source_hash": digest, "decoded_frames": frame_count, "shot_candidates": count,
                "semantically_reviewed_frames": 0, "detection_model": "UNAVAILABLE"}
    finally:
        if proc.poll() is None:
            proc.kill()
        db.close()


def frame_annotation(db, digest, frame_id):
    row = db.execute("SELECT payload FROM annotations WHERE source_hash=? AND frame_id=? "
                     "ORDER BY revision DESC LIMIT 1", (digest, frame_id)).fetchone()
    return json.loads(row[0]) if row else None


def save_annotation(db, digest, frame_id, payload, author="human"):
    if not db.execute("SELECT 1 FROM frames WHERE source_hash=? AND frame_id=?", (digest, frame_id)).fetchone():
        raise ValueError("unknown source/frame")
    if not isinstance(payload, dict) or payload.get("review_status") not in ("VERIFIED", "NEEDS_REVIEW"):
        raise ValueError("review status required")
    if payload.get("camera_view", "UNKNOWN") not in VIEWS:
        raise ValueError("invalid camera view")
    if payload.get("presence", "UNKNOWN") not in ("VISIBLE", "NOT_VISIBLE", "UNKNOWN"):
        raise ValueError("invalid presence")
    box = payload.get("bbox")
    if box is not None and (not isinstance(box,list) or len(box)!=4 or
            any(isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x) or not 0<=x<=1 for x in box) or
            box[0]>=box[2] or box[1]>=box[3] or payload.get("presence")!="VISIBLE"):
        raise ValueError("invalid normalized suit bbox")
    points = payload.get("pose_2d", {})
    if not isinstance(points, dict) or set(points) - set(LANDMARKS):
        raise ValueError("invalid keypoints")
    for point in points.values():
        if point is not None and (not isinstance(point, dict) or
           any(k not in point for k in ("x", "y", "confidence")) or
           any(not isinstance(point[k], (float, int)) or not math.isfinite(point[k]) for k in ("x", "y", "confidence")) or
           not (0 <= point["x"] <= 1 and 0 <= point["y"] <= 1 and 0 <= point["confidence"] <= 1)):
            raise ValueError("invalid normalized landmark")
    for status in payload.get("repulsors", {}).values():
        if status not in ("VISIBLE_EMISSION", "NO_VISIBLE_EMISSION", "OCCLUDED", "UNKNOWN", "NOT_PRESENT_ON_SUIT"):
            raise ValueError("invalid emitter state")
    if set(payload.get("repulsors", {})) - set(EMITTERS):
        raise ValueError("invalid emitter")
    revision = db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM annotations WHERE source_hash=? AND frame_id=?",
                          (digest, frame_id)).fetchone()[0]
    db.execute("INSERT INTO annotations VALUES (?,?,?,?,?,?)",
               (digest, frame_id, revision, json.dumps(payload, sort_keys=True), author, time.time()))
    db.execute("UPDATE frames SET presence=?,annotation_status=? WHERE source_hash=? AND frame_id=?",
               (payload.get("presence", "UNKNOWN"), payload["review_status"], digest, frame_id))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_pool'").fetchone():
        db.execute("UPDATE review_pool SET status=? WHERE source_hash=? AND frame_id=?",
                   (payload["review_status"],digest,frame_id))
    db.commit()
    return revision


def save_segment(db, digest, segment_id, first, last, labels, phase=None):
    if first > last or not labels or not all(isinstance(x, str) and x for x in labels):
        raise ValueError("invalid segment")
    rows = db.execute("SELECT frame_id,shot_id FROM frames WHERE source_hash=? AND frame_id IN (?,?) ORDER BY frame_id",
                      (digest, first, last)).fetchall()
    if len(rows) != (1 if first == last else 2) or rows[0]["shot_id"] != rows[-1]["shot_id"]:
        raise ValueError("segment cannot cross a cut or missing frames")
    revision = db.execute("SELECT COALESCE(MAX(revision),0)+1 FROM segments WHERE source_hash=? AND segment_id=?",
                          (digest, segment_id)).fetchone()[0]
    db.execute("INSERT INTO segments VALUES (?,?,?,?,?,?,?,'HUMAN_REVIEWED')",
               (digest, segment_id, revision, first, last, json.dumps(labels), phase))
    db.commit()
    return revision


def summary(db, digest):
    source = db.execute("SELECT hash,duration,declared_frames,decoded_frames,state FROM sources WHERE hash=?", (digest,)).fetchone()
    if not source:
        raise ValueError("source absent")
    counts = db.execute("SELECT COUNT(*) total, SUM(presence='VISIBLE' AND annotation_status='VERIFIED') visible, "
                        "SUM(presence='NOT_VISIBLE' AND annotation_status='VERIFIED') negative, "
                        "SUM(annotation_status='VERIFIED') verified "
                        "FROM frames WHERE source_hash=?", (digest,)).fetchone()
    shots = db.execute("SELECT COUNT(*) FROM shots WHERE source_hash=?", (digest,)).fetchone()[0]
    segments=db.execute("SELECT COUNT(DISTINCT segment_id) FROM segments WHERE source_hash=? AND status='HUMAN_REVIEWED'",(digest,)).fetchone()[0]
    predicted=[]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='predictions'").fetchone():
        predicted=[{"model_hash":x[0],"frames":x[1]} for x in db.execute(
                   "SELECT model_hash,COUNT(*) FROM predictions WHERE source_hash=? GROUP BY model_hash",(digest,))]
    return {**dict(source), "frames_indexed": counts["total"], "human_visible": counts["visible"],
            "human_not_visible":counts["negative"],"human_verified": counts["verified"],
            "human_visual_segments":segments,"shot_candidates": shots,
            "inference_models":predicted,"pose_model": "NO_SUIT_TRAINED_POSE_MODEL",
            "camera_views_inferred": 0}


def materialize_frames(root, digest, max_gb=4):
    """Exact frame-id JPEG cache for human review; stays under the evidence root."""
    db = connect(root)
    source = db.execute("SELECT * FROM sources WHERE hash=? AND state='COMPLETE'", (digest,)).fetchone()
    if source is None or _hash(source["local_path"]) != digest:
        raise ValueError("complete source and matching local video required")
    folder = Path(root) / "references" / "frames" / digest
    folder.mkdir(parents=True, exist_ok=True)
    expected = source["declared_frames"]
    if len(list(folder.glob("*.jpg"))) == expected:
        return {"frames": expected, "cached": True, "local_path": str(folder)}
    # Avoid silently exhausting user disk. Cache is disposable and rebuilt in one pass.
    import shutil
    if shutil.disk_usage(folder).free < max_gb * 1024**3:
        raise ValueError("insufficient free disk reserve for JPEG frame cache")
    for file in folder.glob("*.jpg"):
        file.unlink()
    cmd = ["ffmpeg", "-v", "error", "-i", source["local_path"], "-map", "0:v:0",
           "-an", "-sn", "-vsync", "0", "-q:v", "6", "-start_number", "0",
           str(folder / "%06d.jpg")]
    subprocess.run(cmd, check=True)
    count = len(list(folder.glob("*.jpg")))
    if count != expected or not (folder / f"{expected-1:06d}.jpg").exists():
        raise ValueError(f"frame cache incomplete: {count}/{expected}")
    return {"frames": count, "cached": False, "local_path": str(folder)}


def export_annotations(db, digest, path):
    """JSONL with latest revisions; preserves source and exact PTS provenance."""
    path = Path(path)
    count = 0
    with path.open("w", encoding="utf-8") as out:
        rows = db.execute("""SELECT a.frame_id,a.revision,a.payload,f.pts,f.shot_id
            FROM annotations a JOIN frames f USING(source_hash,frame_id)
            WHERE a.source_hash=? AND a.revision=(SELECT MAX(revision) FROM annotations
            WHERE source_hash=a.source_hash AND frame_id=a.frame_id) ORDER BY a.frame_id""", (digest,))
        for row in rows:
            out.write(json.dumps({"source_hash":digest, "frame_id":row["frame_id"],
                                  "pts_seconds":row["pts"], "shot_id":row["shot_id"],
                                  "revision":row["revision"], **json.loads(row["payload"])},
                                 sort_keys=True)+"\n")
            count += 1
    return {"exported":count, "path":str(path)}


def import_annotations(db, digest, path):
    count = 0
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        frame = db.execute("SELECT pts,shot_id FROM frames WHERE source_hash=? AND frame_id=?",
                           (digest,record["frame_id"])).fetchone()
        if record["source_hash"] != digest or frame is None or frame["pts"] != record["pts_seconds"] or frame["shot_id"] != record["shot_id"]:
            raise ValueError("annotation source, PTS or shot mismatch")
        payload = {k:v for k,v in record.items() if k not in
                   ("source_hash","frame_id","pts_seconds","shot_id","revision")}
        save_annotation(db,digest,record["frame_id"],payload,"import")
        count += 1
    return {"imported":count}
