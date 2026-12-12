import unittest

import numpy as np

from tron2_pose_studio import assets, client, prepare, self_collision


class CollisionGeometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            _, xml = assets.full_model(assets.CACHE)
        except FileNotFoundError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        cls.model = self_collision.Tron2MoveJCollisionCheck(client.PROTOCOL_JOINT_NAMES, xml)
        cls.start = np.r_[prepare.PARK_RAD, 0.0, 0.0]

    def test_prepare_reference_segments(self):
        for path in prepare.PREPARE_PATHS.values():
            for a, b in zip(path.arms, path.arms[1:]):
                self.model.check(np.r_[a, 0.0, 0.0], np.asarray(b), (0.0, 0.0))

    def test_intermediate_contact_despite_clear_endpoints(self):
        goal = self.start.copy()
        goal[:4] = np.deg2rad([0, -10, -160, -140])
        self.model.check(goal, goal[:14], (0.0, 0.0))
        with self.assertRaises(self_collision.Tron2SelfCollision) as error:
            self.model.check(self.start, goal[:14], (0.0, 0.0))
        self.assertTrue(0 < error.exception.fraction < 1)
        self.assertGreater(error.exception.penetration_m, 0)

    def test_target_and_start_overlap(self):
        goal = self.start.copy()
        goal[:4] = np.deg2rad([0, -14, 0, -2])
        for a, b, fraction in ((self.start, goal, 1), (goal, self.start, 0)):
            with self.assertRaises(self_collision.Tron2SelfCollision) as error:
                self.model.check(a, b[:14], (0.0, 0.0))
            self.assertEqual(error.exception.fraction, fraction)
