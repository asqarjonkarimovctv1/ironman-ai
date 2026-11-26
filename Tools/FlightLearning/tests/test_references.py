import json
from pathlib import Path
import tempfile
import unittest

from flightlab.cinematic import compare, pose_cost
from flightlab.inference import assign_tracks
from flightlab.motion import group_split, measured_motion
from flightlab.references import connect, export_annotations, import_annotations, save_annotation, save_segment


class FilmEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = connect(self.temp.name)
        self.db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
                        ("hash", "/private/video.mp4", 1.0, 1280, 720, 4, 4, "COMPLETE", 1.0))
        for frame, shot in enumerate((0, 0, 1, 1)):
            self.db.execute("INSERT INTO frames(source_hash,frame_id,pts,shot_id,width,height) VALUES (?,?,?,?,?,?)",
                            ("hash", frame, frame/24, shot, 1280, 720))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def test_manual_correction_is_versioned_and_export_roundtrip(self):
        a = {"review_status":"VERIFIED", "camera_view":"FRONT", "presence":"VISIBLE",
             "pose_2d":{"left_knee":{"x":.4,"y":.5,"confidence":1.0}},
             "repulsors":{"left_palm":"VISIBLE_EMISSION"}}
        self.assertEqual(save_annotation(self.db,"hash",0,a),1)
        a["pose_2d"]["left_knee"]["x"] = .44
        self.assertEqual(save_annotation(self.db,"hash",0,a),2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM annotations").fetchone()[0],2)
        path = Path(self.temp.name)/"annotations.jsonl"
        self.assertEqual(export_annotations(self.db,"hash",path)["exported"],1)
        self.assertEqual(json.loads(path.read_text())["pose_2d"]["left_knee"]["x"],.44)
        self.assertEqual(import_annotations(self.db,"hash",path)["imported"],1)
        self.assertEqual(self.db.execute("SELECT MAX(revision) FROM annotations").fetchone()[0],3)

    def test_cut_prevents_cross_shot_segment(self):
        with self.assertRaisesRegex(ValueError,"cross a cut"):
            save_segment(self.db,"hash","turn",1,2,["banked_turn"])
        self.assertEqual(save_segment(self.db,"hash","turn",0,1,["banked_turn","boost"],"entry"),1)

    def test_unknown_joint_not_invented(self):
        a = {"review_status":"VERIFIED", "pose_2d":{"left_knee":None}}
        save_annotation(self.db,"hash",0,a)
        self.assertIn('"left_knee": null',self.db.execute("SELECT payload FROM annotations").fetchone()[0])

    def test_temporal_window_never_crosses_cut_or_fills_missing_pose(self):
        with self.assertRaisesRegex(ValueError,"camera cut"):
            measured_motion(self.db,"hash",0,3)
        result=measured_motion(self.db,"hash",0,1)
        self.assertIsNone(result["relative_joint_2d"])
        self.assertEqual(result["coverage"],0)

    def test_tracking_reset_and_group_split(self):
        previous=[{"bbox":[0,0,10,10],"track_id":9}]
        current,_=assign_tracks(previous,[{"bbox":[1,1,11,11]}],10,True)
        self.assertEqual(current[0]["track_id"],9)
        current,_=assign_tracks(previous,[{"bbox":[1,1,11,11]}],10,False)
        self.assertEqual(current[0]["track_id"],10)
        split=group_split([1,1,2,2,3,3,4,4,5,5,6,6])
        self.assertEqual(set.union(*split.values()),set(range(1,7)))
        self.assertFalse(split["train"] & split["test"])


def points(scale=1, knee=.2):
    return {k:{"x":x*scale+.1,"y":y*scale+.1,"confidence":1}
            for k,x,y in (("pelvis",.3,.3),("neck",.3,.1),("left_shoulder",.2,.1),
                          ("right_shoulder",.4,.1),("left_hip",.25,.3),
                          ("right_hip",.35,.3),("left_knee",knee,.5))}


class CinematicTests(unittest.TestCase):
    def test_size_and_translation_invariant_pose(self):
        self.assertAlmostEqual(pose_cost(points(),points(.6)),0,places=8)
        self.assertGreater(pose_cost(points(),points(knee=.55)),0.01)

    def test_unverified_and_missing_are_not_scores(self):
        ref = {"source_kind":"FILM","maneuver":"brake","camera_view":"FRONT","shot_id":1,
               "frames":[{"shot_id":1,"review_status":"NEEDS_REVIEW","pose_2d":points()}],"duration_s":1}
        sim = {"source_kind":"MOCK_PROJECTION","maneuver":"brake","camera_view":"FRONT",
               "frames":[{"pose_2d":points()}],"duration_s":1}
        self.assertIsNone(compare(ref,sim)["cinematic_score"])
        ref["frames"][0]["review_status"]="VERIFIED"
        result=compare(ref,sim)
        self.assertIsNone(result["cinematic_score"])
        self.assertGreater(result["coverage"],0)
        self.assertEqual(result["component_costs"]["pose_motion_dtw"],0)
        sim["duration_s"]=1.8
        self.assertGreater(compare(ref,sim)["component_costs"]["timing"],.5)
        with self.assertRaises(ValueError):
            compare(ref,{**sim,"source_kind":"FILM"})


if __name__ == "__main__":
    unittest.main()
