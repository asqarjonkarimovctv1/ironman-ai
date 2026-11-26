import json
from pathlib import Path
import tempfile
import unittest

from flightlab.cmaes import train


class CMAESTests(unittest.TestCase):
    def test_generation_checkpoint_resume_and_integrity(self):
        with tempfile.TemporaryDirectory() as root:
            one=train(root,generations=1,seed=3)
            self.assertEqual(one["generations"],1)
            two=train(root,generations=2,seed=3)
            self.assertEqual(two["generations"],2)
            self.assertEqual(two["history"][0],one["history"][0])
            path=Path(two["checkpoint"])
            state=json.loads(path.read_text())
            state["mean"][0]=.999
            path.write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError,"checkpoint corrupt"):
                train(root,generations=3,seed=3)


if __name__ == "__main__":
    unittest.main()
