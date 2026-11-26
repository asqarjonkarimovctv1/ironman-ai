import json
import tempfile
import unittest
from pathlib import Path

from flightlab.active import priority
from flightlab.inference import assign_tracks, map_keypoints, recover_progress
from flightlab.maneuvers import FEATURE_NAMES, frame_features, train_maneuver
from flightlab.references import LANDMARKS, connect, save_annotation
from flightlab.training import export_dataset


class VideoLearningTests(unittest.TestCase):
    def test_checkpoint_prefix_and_unique_track_at_cut(self):
        rows=[(1,0),(2,0),(3,1)]
        self.assertEqual(recover_progress(rows,lambda f:{"detections":[]} if f<3 else None)[0],2)
        with self.assertRaisesRegex(ValueError,"noncontiguous"):
            recover_progress(rows,lambda f:{"detections":[]} if f!=2 else None)
        tracked,next_id=assign_tracks([{"bbox":[0,0,10,10],"track_id":7}],
                                     [{"bbox":[0,0,10,10]},{"bbox":[0,0,10,10]}],8,True)
        self.assertEqual({t["track_id"] for t in tracked},{7,8})
        at_cut,_=assign_tracks(tracked,[{"bbox":[0,0,10,10]}],next_id,False)
        self.assertEqual(at_cut[0]["track_id"],9)

    def test_explicit_keypoint_mapping_and_no_invented_limbs(self):
        points,schema=map_keypoints([[50,50,.8]]*17,100,100)
        self.assertEqual(schema,"COCO17")
        self.assertNotIn("left_palm",points)
        self.assertNotIn("spine",points)
        custom,schema=map_keypoints([[50,50,.8]]*len(LANDMARKS),100,100)
        self.assertEqual(schema,"SUIT21")
        self.assertIn("left_palm",custom)
        with self.assertRaises(ValueError):map_keypoints([[50,50,.8]]*18,100,100)

    def test_active_error_priority(self):
        negative={"presence":"NOT_VISIBLE","review_status":"VERIFIED"}
        score,reasons=priority(negative,{"detections":[{"raw_model_confidence":.5}]})
        self.assertGreaterEqual(score,8)
        self.assertIn("verified_negative_model_false_positive",reasons)
        positive={"presence":"VISIBLE","bbox":[.1,.1,.3,.3],"review_status":"VERIFIED"}
        score,reasons=priority(positive,{"detections":[]})
        self.assertIn("verified_suit_model_miss",reasons)

    def test_verified_gate_and_negative_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            digest="film";db=connect(tmp)
            db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",(digest,"local",1,100,100,4,4,"COMPLETE",0))
            db.execute("CREATE TABLE review_pool(source_hash TEXT,version TEXT,frame_id INTEGER,shot_id INTEGER,split TEXT,reason TEXT,status TEXT)")
            folder=Path(tmp)/"references"/"frames"/digest;folder.mkdir(parents=True)
            for fid,(shot,split) in enumerate([(0,"train"),(1,"validation"),(2,"test"),(3,"train")]):
                db.execute("INSERT INTO frames(source_hash,frame_id,pts,shot_id,width,height) VALUES (?,?,?,?,?,?)",
                           (digest,fid,fid/24,shot,100,100))
                db.execute("INSERT INTO review_pool VALUES (?,?,?,?,?,?,?)",(digest,"v",fid,shot,split,"test","NEEDS_REVIEW"))
                (folder/f"{fid:06d}.jpg").write_bytes(b"JPEG")
            db.commit()
            for fid in range(3):
                save_annotation(db,digest,fid,{"presence":"NOT_VISIBLE","review_status":"VERIFIED","pose_2d":{}})
            save_annotation(db,digest,3,{"presence":"VISIBLE","review_status":"VERIFIED","bbox":[.1,.2,.5,.8],"pose_2d":{}})
            with self.assertRaisesRegex(ValueError,"insufficient verified"):
                export_dataset(tmp,digest,"v")
            manifest=export_dataset(tmp,digest,"v",min_positive=1,min_negative=3)
            self.assertEqual(manifest["negative"],3)
            self.assertEqual((Path(manifest["path"])/"val/labels/000001.txt").read_text(),"")
            self.assertEqual(json.loads((Path(manifest["path"])/"manifest.json").read_text())["version"],manifest["version"])
            self.assertEqual(db.execute("SELECT status FROM review_pool WHERE frame_id=3").fetchone()[0],"VERIFIED")

    def test_maneuver_features_and_training_gate(self):
        values=frame_features({"bbox_norm":[.2,.2,.6,.8],"raw_model_confidence":.6,
                               "pose_2d":{"head":{"x":.4,"y":.3,"confidence":.9}}},100,100)
        self.assertEqual(len(values),len(FEATURE_NAMES))
        self.assertEqual(values[-1],0.)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"empty.jsonl";path.write_text("")
            with self.assertRaisesRegex(ValueError,"need >=30"):
                train_maneuver(tmp,path)


if __name__=="__main__":unittest.main()
