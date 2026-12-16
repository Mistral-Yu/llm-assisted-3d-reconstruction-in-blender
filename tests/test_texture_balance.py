"""Regression checks for optional, relative photo correction and visibility consensus."""

import sys
import unittest

import numpy as np
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from appearance.texture_balance import linear, recover, relative_gain


def srgb(x):
    return np.where(x <= .0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - .055)


class TextureBalanceTest(unittest.TestCase):
    def setUp(self):
        self.source = np.random.default_rng(17).uniform(.18, .62, (400, 3))
        self.gain = np.array([1.5, 1.3, 1.1])
        self.anchor = srgb(linear(self.source) * self.gain)

    def test_gain_direction_with_glare_and_holes(self):
        self.anchor[:45] = .85
        self.anchor[100:110] = np.nan
        self.source[130:140] = .99
        result = relative_gain(self.anchor, self.source)
        self.assertEqual(result["samples"], 380)
        np.testing.assert_allclose(result["gain"], self.gain)
        np.testing.assert_allclose(np.exp2(result["relative_ev"]) * np.array(result["wb"]), self.gain)

    def test_skip_ambiguous_or_unnecessary_changes(self):
        a, b = self.anchor, self.source
        for x, y, reason in [
            (a[:63], b[:63], "low_overlap"),
            (a, a, "unverified_gain"),
            (a[::-1], b, "inconsistent"),
            (np.full_like(a, .35), np.full_like(b, .2), "low_contrast"),
            (srgb(linear(b) * [.5, 1, 1.5]), b, "outside_limits"),
        ]:
            result = relative_gain(x, y)
            self.assertEqual(result["status"], reason)
            self.assertEqual(result["gain"], [1., 1., 1.])

    def test_validation_can_veto_fit(self):
        self.anchor[::4] = self.source[::4]
        self.assertEqual(relative_gain(self.anchor, self.source)["status"], "unverified_gain")

    @staticmethod
    def resolve(values, angles=None):
        if angles is None:
            angles = np.arange(len(values)) * 13
        t = np.deg2rad(angles)
        rays = np.stack((np.sin(t), np.zeros_like(t), np.cos(t)), axis=1)
        rgb = np.array([np.broadcast_to(v, (3,)) for v in values])
        return recover(rgb[:, None], rays[:, None], np.cos(np.deg2rad(5)), .08)[0]

    def test_glare_and_dark_outlier(self):
        for outlier in [.85, .1]:
            for values in [[outlier, .4, .39, .41], [.4, .39, .41, outlier]]:
                np.testing.assert_allclose(self.resolve(values), .4)

    def test_unresolved_and_masked(self):
        for values in [[[.95, .53, .53], .4, .4, .4], [.8, .4, .4], [.8, .8, .4, .4], [np.nan, .4, .4, .4, .8],
                       [.4, .4, .4, [.8, .4, .4]], [.4, .4, .4, .1, .9],
                       [.4, .4, .4, .45], [.4, .4, .4, .4]]:
            self.assertTrue(np.isnan(self.resolve(values)).all())
        self.assertTrue(np.isnan(self.resolve([.4, .4, .4, .8], [0, 1, 10, 30])).all())


class BlenderTransferTest(unittest.TestCase):
    def test_manual_clipping_and_masked_source(self):
        import os
        import subprocess
        import tempfile
        from pathlib import Path
        from textwrap import dedent

        if not os.environ.get("BLENDER_BIN"):
            self.skipTest("set BLENDER_BIN to test UV projection")
        script = dedent("""
            import numpy as np
            import sys
            sys.path.insert(0, sys.argv[-1])
            from appearance.blender_texrecon import bake

            def view(x, gain=1., visible=True):
                center = np.array([x, 0, 4])
                rotation = np.diag([1, -1, -1])
                return (dict(name=str(x), intrinsics=[48, 48, 48, 48], size=[96, 96]),
                        rotation, -rotation @ center, center, np.full((96, 96, 3), .4),
                        np.full((96, 96), visible), np.full(3, gain))

            points = np.array([[-1., -1., 0.], [1., -1., 0.], [-1., 1., 0.]])
            uv = np.array([[[0., 0.], [1., 0.], [0., 1.]]])
            for preferred in [view(0), view(0, visible=False)]:
                stats = {}
                patch, covered, conflicts = bake(
                    points, [(0, 1, 2)], uv, [1], [preferred, view(-1), view(1), view(2, 10)],
                    24, .08, 5, auto_balance=True, reject_outliers=True, manual={'2'}, diagnostics=stats)
                assert not patch[:, :, 3].any() and conflicts.sum() == covered
                assert stats['balance']['2']['status'] == 'manual'
                assert stats['clipped_pixels'] == covered
            patch, _, _ = bake(points, [(0, 1, 2)], uv, [1],
                               [view(0, visible=False), view(-1), view(1), view(2)],
                               24, .08, 5, reject_outliers=True)
            assert not patch[:, :, 3].any()
        """)
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "probe.py"
            source.write_text(script, encoding="utf-8")
            run = subprocess.run([os.environ["BLENDER_BIN"], "-b", "--factory-startup", "--disable-autoexec",
                                  "--python-exit-code", "1", "-P", str(source), "--", str(SKILL_SCRIPTS)],
                                 timeout=90, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
