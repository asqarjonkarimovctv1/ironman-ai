import json
import tempfile
import unittest
from pathlib import Path

from flightlab.active import priority
from flightlab.benchmark import benchmark
from flightlab.emission import brightness_candidate
from flightlab.inference import assign_tracks, map_keypoints, match_reused_poses, recent_candidates, recover_progress, retrack_predictions
from flightlab.maneuvers import FEATURE_NAMES, _camera_guard, frame_features, train_maneuver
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
        shrunk,_=assign_tracks([{"bbox":[0,0,100,100],"track_id":7}],
                               [{"bbox":[40,20,60,80]}],8,True)
        self.assertEqual(shrunk[0]["track_id"],7)
        kept=recent_candidates([{"bbox":[0,0,100,100],"track_id":7,"frame_id":10,"shot_id":1}],13,1)
        self.assertEqual(len(kept),1)
        self.assertEqual(recent_candidates(kept,14,1),[])
        self.assertEqual(recent_candidates(kept,13,2),[])

    def test_explicit_keypoint_mapping_and_no_invented_limbs(self):
        points,schema=map_keypoints([[50,50,.8]]*17,100,100)
        self.assertEqual(schema,"COCO17")
        self.assertNotIn("left_palm",points)
        self.assertNotIn("spine",points)
        custom,schema=map_keypoints([[50,50,.8]]*len(LANDMARKS),100,100)
        self.assertEqual(schema,"SUIT21")
        self.assertIn("left_palm",custom)
        with self.assertRaises(ValueError):map_keypoints([[50,50,.8]]*18,100,100)
        original=[{"bbox":[0,0,50,50],"pose_2d":{"head":{"x":.2,"y":.2}},"keypoint_schema":"COCO17"}]
        target=[{"bbox":[0,0,50,50],"pose_2d":{}},{"bbox":[0,0,50,50],"pose_2d":{}}]
        matched=match_reused_poses(target,original,"model-a")
        self.assertEqual(sum(bool(x["pose_2d"]) for x in matched),1)
        self.assertEqual(matched[0].get("pose_reused_from") or matched[1].get("pose_reused_from"),"model-a")

    def test_active_error_priority(self):
        negative={"presence":"NOT_VISIBLE","review_status":"VERIFIED"}
        score,reasons=priority(negative,{"detections":[{"raw_model_confidence":.5}]})
        self.assertGreaterEqual(score,8)
        self.assertIn("verified_negative_model_false_positive",reasons)
        positive={"presence":"VISIBLE","bbox":[.1,.1,.3,.3],"review_status":"VERIFIED"}
        score,reasons=priority(positive,{"detections":[]})
        self.assertIn("verified_suit_model_miss",reasons)
        with self.assertRaisesRegex(ValueError,"confidence threshold"):
            benchmark("absent","film",[],conf=1.1)

    def test_retrack_preserves_raw_and_bridges_missing_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=connect(tmp)
            db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",("film","local",1,100,100,5,5,"COMPLETE",0))
            db.execute("CREATE TABLE predictions(source_hash TEXT,frame_id INTEGER,model_hash TEXT,shot_id INTEGER,payload TEXT,PRIMARY KEY(source_hash,frame_id,model_hash))")
            for fid in range(5):
                detections=([{"bbox":[0,0,100,100],"track_id":1}] if fid==0 else
                            [{"bbox":[40,20,60,80],"track_id":2}] if fid==3 else [])
                db.execute("INSERT INTO predictions VALUES (?,?,?,?,?)",("film",fid,"old",0,json.dumps({"detections":detections,"model_hash":"old"})))
            db.commit();db.close()
            result=retrack_predictions(tmp,"film","old")
            self.assertEqual(retrack_predictions(tmp,"film","old")["model_hash"],result["model_hash"])
            db=connect(tmp)
            old=json.loads(db.execute("SELECT payload FROM predictions WHERE model_hash='old' AND frame_id=3").fetchone()[0])
            new=json.loads(db.execute("SELECT payload FROM predictions WHERE model_hash=? AND frame_id=3",(result["model_hash"],)).fetchone()[0])
            self.assertEqual(old["detections"][0]["track_id"],2)
            self.assertEqual(new["detections"][0]["track_id"],1)
            db.close()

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
        import numpy as np
        values=frame_features({"bbox_norm":[.2,.2,.6,.8],"raw_model_confidence":.6,
                               "pose_2d":{"head":{"x":.4,"y":.3,"confidence":.9}}},100,100)
        self.assertEqual(len(values),len(FEATURE_NAMES))
        self.assertEqual(values[-1],0.)
        guarded=_camera_guard(np.asarray([[values]],dtype="float32"))
        self.assertEqual(guarded[0,0,:4].tolist(),[0,0,0,0])
        self.assertGreater(guarded[0,0,5],0)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"empty.jsonl";path.write_text("")
            with self.assertRaisesRegex(ValueError,"need >=30"):
                train_maneuver(tmp,path)

    def test_visual_light_is_local_candidate_not_thrust(self):
        import numpy as np
        pixels=np.full((100,100),50,dtype="uint8")
        pixels[47:54,47:54]=250
        point={"x":.5,"y":.5,"confidence":.9}
        result=brightness_candidate(pixels,point,[20,20,80,80])
        self.assertEqual(result["state"],"BRIGHT_PATCH_CANDIDATE")
        self.assertIn("reflections",result["warning"])
        self.assertEqual(brightness_candidate(pixels,{**point,"confidence":.1},[20,20,80,80])["state"],"UNKNOWN")
        self.assertEqual(brightness_candidate(np.full((100,100),220,dtype="uint8"),point,[20,20,80,80])["state"],"NO_BRIGHT_PATCH")


if __name__=="__main__":unittest.main()
