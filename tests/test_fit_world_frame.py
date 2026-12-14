import sys
import unittest

import numpy as np

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from alignment.fit_world_frame import fit_frame


class FrameTests(unittest.TestCase):
    def setUp(self):
        self.xyz = np.array([[0.0, 0, 0], [2, 0, 0], [0, 3, 0], [1, 2, 4], [1, 1, 1]])
        target = 3 * self.xyz[:, [1, 2, 0]] + [12, -7, 4]
        self.data = np.column_stack((self.xyz, target))

    def test_heldout_height_checks_planar_fit(self):
        controls = {"fit": self.data[:3], "check": self.data[3:].copy()}
        frame = fit_frame(controls)
        self.assertAlmostEqual(frame["scale"], 3)
        np.testing.assert_allclose(frame["check_errors"], 0, atol=1e-12)
        controls["check"][:, 3] += 1
        np.testing.assert_allclose(fit_frame(controls)["check_errors"], 1, atol=1e-12)

    def test_tilted_floor_and_elevated_camera(self):
        # Three identified floor controls set origin, up, heading, and metric scale.
        # The contact, camera and a point above the floor stay out of the fit.
        working = np.array(
            [
                [0.0, 0, 0],
                [4.0, 0, 0],
                [0, 3, 0],
                [1.4, 1.2, 0],
                [2.0, 0.5, 1.65],
                [1, 2, 0.8],
            ]
        )
        c, s = np.cos(0.61), np.sin(0.61)
        rot = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
        source = (working @ rot.T) * 100 + [153.0, -210.0, 37.0]
        pairs = np.column_stack((source, working))
        frame = fit_frame({"fit": pairs[:3], "check": pairs[3:]})
        M = np.array(frame["world_from_source"])
        mapped = source @ M[:3, :3].T + M[:3, 3]
        np.testing.assert_allclose(mapped[3:, 2], [0.0, 1.65, 0.8], atol=1e-12)
        self.assertAlmostEqual(frame["scale"], 0.01)
        normal = np.cross(mapped[1] - mapped[0], mapped[2] - mapped[0])
        np.testing.assert_allclose(
            normal / np.linalg.norm(normal), [0.0, 0.0, 1.0], atol=1e-12
        )

    def test_degenerate_or_reused_controls(self):
        for source in [np.zeros((4, 6)), np.arange(24).reshape(4, 6)]:
            with self.assertRaisesRegex(ValueError, "directions"):
                fit_frame({"fit": source, "check": self.data[3:]})
        with self.assertRaisesRegex(ValueError, "held out"):
            fit_frame({"fit": self.data, "check": self.data[:1]})

    def test_mirror_keeps_proper_rotation_and_exposes_holdout_error(self):
        mirrored = self.data.copy()
        mirrored[:, 3:] = self.xyz * [1, 1, -1]
        frame = fit_frame({"fit": mirrored[:3], "check": mirrored[3:]})
        self.assertGreater(
            np.linalg.det(np.array(frame["world_from_source"])[:3, :3]), 0
        )
        self.assertAlmostEqual(max(frame["check_errors"]), 8)


if __name__ == "__main__":
    unittest.main()
