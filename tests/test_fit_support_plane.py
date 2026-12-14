import sys
import unittest

import numpy as np

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from alignment.fit_support_plane import fit_plane


class SupportPlaneTest(unittest.TestCase):
    def test_refines_a_tilted_plane_across_batches_in_the_presence_of_outliers(self):
        rng = np.random.default_rng(18)
        xy = rng.uniform(-4, 4, (24000, 2))
        z = 2 + 0.2 * xy[:, 0] - 0.3 * xy[:, 1] + rng.normal(0, 0.001, len(xy))
        points = np.c_[xy, z]
        points[:8000] = rng.uniform(-20, 20, (8000, 3))
        expected = np.array([-0.2, 0.3, 1])
        expected /= np.linalg.norm(expected)
        result = fit_plane(points, 0.008, batch_size=2000)
        self.assertEqual(result["status"], "visual_review_required")
        self.assertGreater(result["inlier_count"], 15990)
        self.assertLess(result["inlier_count"], 16100)
        self.assertLess(result["inlier_rms"], 0.0012)
        np.testing.assert_allclose(result["normal"], expected, atol=0.0001)
        self.assertAlmostEqual(np.dot(result["origin"], expected), 2 / np.sqrt(1.13), places=4)

    def test_rejects_collinear_points(self):
        line = np.arange(128, dtype=float)
        with self.assertRaisesRegex(ValueError, "non-collinear"):
            fit_plane(np.c_[line, 2 * line, -3 * line], 0.01)
