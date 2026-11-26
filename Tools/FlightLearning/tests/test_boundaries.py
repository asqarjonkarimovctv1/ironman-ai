import tempfile
import unittest

from flightlab.preferences import connect,record_vote,train
from flightlab.unity_adapter import validate_hello,validate_trace


class BoundaryTests(unittest.TestCase):
    def test_preference_revision_does_not_train_on_two_votes(self):
        with tempfile.TemporaryDirectory() as root:
            with connect(root) as db:
                self.assertEqual(record_vote(db,"pair-1","shot-1","build-1",{"smooth":.8},{"smooth":.5},"A"),1)
                self.assertEqual(record_vote(db,"pair-1","shot-1","build-1",{"smooth":.8},{"smooth":.5},"B"),2)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM votes").fetchone()[0],2)
            self.assertEqual(train(root)["status"],"DISABLED")

    def test_mock_unity_contract_rejects_stale_and_incomplete(self):
        hello={"protocol_version":1,"build_sha":"abc","controller_sha":"controller",
               "rig_hash":"rig","physics_hash":"physics","parameter_schema_hash":"params",
               "dt":.02,"capabilities":["trace"]}
        validate_hello(hello)
        sample={"time_s":0.,"body_orientation":[0,0,0,1],"head_orientation":[0,0,0,1],
                "joint_transforms":{},"individual_thrust":{},"nozzle_directions":{},
                "velocity":[0,0,0],"angular_velocity":[0,0,0],"acceleration":[0,0,0],
                "maneuver_state":"idle","contact_events":[],"armor_state":{}}
        trace={"source_kind":"UNITY","build_sha":"abc","samples":[sample,{**sample,"time_s":.02}]}
        self.assertEqual(validate_trace(hello,trace)["samples"],2)
        with self.assertRaisesRegex(ValueError,"stale"):
            validate_trace(hello,{**trace,"build_sha":"old"})
        with self.assertRaisesRegex(ValueError,"missing"):
            validate_trace(hello,{**trace,"samples":[sample,{**sample,"time_s":.02,"individual_thrust":None}]})


if __name__ == "__main__":
    unittest.main()
