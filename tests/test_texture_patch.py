import sys
import unittest

import numpy as np
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from appearance.check_texture_patch import screen


class TextureCheckTest(unittest.TestCase):
    def test_equal_luminance_color_edge_and_peer(self):
        a = np.full((32, 32, 3), [255, 0, 0], np.uint8)
        a[:, 16:] = [0, 76, 0]
        report = screen(a, peer=a)
        self.assertIn("strong_internal_edge", report["review"])
        self.assertAlmostEqual(report["peer_correlation"], 1.)
        self.assertIn("check_alignment_or_pattern", screen(a, peer=a[:, ::-1])["review"])

    def test_compact_flecks_do_not_flag_the_whole_surface(self):
        a = np.zeros((300, 300, 3), np.uint8)
        a[20:38, 30:48] = 255
        self.assertEqual(screen(a)["review"], [])

    def test_depth_and_mask(self):
        a = np.full((30, 30, 3), 40, np.uint8)
        depth = np.ones((30, 30))
        self.assertEqual(screen(a, depth=depth)["review"], [])
        depth[:5] = 2
        depth[6, 6] = np.nan
        flags = screen(a, mask=depth == 1, depth=depth)["review"]
        self.assertEqual(set(flags), {"outside_target", "missing_depth", "depth_discontinuity"})
        with self.assertRaises(ValueError):
            screen(a, depth=depth[:10])
