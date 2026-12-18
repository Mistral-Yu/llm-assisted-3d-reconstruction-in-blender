"""Calibrated synthetic plates with shared dimensions and spacing."""

from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from contours.constraints import WeakEvidence
from contours.deformation import local_positions
from contours.fit_edge import propose


class GroupedEdges(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cameras = {}
        self.spec = dict(window_px=12, uncertainty_px=1., structure_confirmed=True,
                         relations_confirmed=True, groups=[], axes=[
                             dict(direction=[1, 0, 0], fit=["shift", "size", "spacing"]),
                             dict(direction=[0, 1, 0], fit=["size"])])
        square = np.array([[-1., -1., 0.], [1., -1., 0.], [1., 1., 0.], [-1., 1., 0.]])
        vs, ts, target = [], [], []
        for k, sign in enumerate((-1, 1)):
            plate = square * [.55, .75, 1.] + [1.44*sign+.02, 0, -4]
            vs.extend(plate)
            ts.extend(np.array([[0, 1, 2], [2, 3, 0]])+4*k)
            target.extend(square * [.6, .8, 1.] + [1.5*sign, 0, -4])
            self.spec["groups"].append(dict(
                region=np.r_[plate.min(0)-.02, plate.max(0)+.02].tolist(), feather=.08,
                edges=[dict(edge=[4*k+j, 4*k+(j+1)%4], views=[]) for j in range(4)]))
        self.v = np.array(vs + [[0., 0., -4.], [0., .1, -4.], [.1, .1, -4.]])
        self.faces = np.array(ts + [[8, 9, 10]])
        self.target = np.array(target)
        for i, x in enumerate((-.4, .4, 0.)):
            pose = np.eye(4)
            pose[0, 3] = -x
            self.cameras[str(i)] = dict(
                size=[400, 240], world_to_camera=pose.tolist(),
                projection=[[1, 0, 0, 0], [0, 400/240, 0, 0], [0, 0, -1, -1], [0, 0, -1, 0]])
            uv = self.target[:, :2]*[50, -50] + [200-x*50, 120]
            rgb = np.full((240, 400), 40, np.uint8)
            for group in self.spec["groups"]:
                a, b = group["edges"][0]["edge"]
                rgb[80:160, round(uv[a, 0]):round(uv[b, 0])] = 210
                for row in group["edges"]:
                    view = dict(camera=str(i), visible=True, registration="verified")
                    if i < 2:
                        view.update(role="fit", photo=f"{i}.png")
                    else:
                        view.update(role="review", line=uv[row["edge"]].tolist())
                    row["views"].append(view)
            if i < 2:
                Image.fromarray(rgb).save(self.root/f"{i}.png")

    def trial(self):
        return propose(self.v, self.faces, self.cameras, self.spec, self.root)

    def test_two_plates_and_fixed_outside(self):
        self.spec["groups"][0]["edges"][0]["views"].append(dict(role="test"))
        trial = self.trial()
        self.assertEqual(trial["validation"]["status"], "preview")
        fitted = local_positions(self.v, trial)
        np.testing.assert_allclose(fitted[:8], self.target, atol=.012)
        np.testing.assert_array_equal(fitted[8:], self.v[8:])

    def test_measured_limit_is_applied_before_review(self):
        # Translate each part up by 4 px. Allow at most 3 px of correction.
        self.spec["axes"][1].update(fit=["shift"], shift_limits=[-.06, 0])
        self.v[:8, 1] = self.target[:, 1]+.08
        for part in self.spec["groups"]:
            part["region"][1] = -.8 + .08 - .02
            part["region"][4] = .8 + .08 + .02
        result = self.trial()
        self.assertTrue(result["limited"])
        self.assertAlmostEqual(result["values"][-1], -.06)
        self.spec["axes"][1]["shift_limits"] = [0, 0]
        with self.assertRaisesRegex(WeakEvidence, "limits"):
            self.trial()

    def test_travel_limit_does_not_constrain_size(self):
        self.spec["axes"][0]["shift_limits"] = [-.2, .2]
        with self.assertRaisesRegex(ValueError, "shift-only"):
            self.trial()

    def test_conflicting_working_review(self):
        review = self.spec["groups"][1]["edges"][1]["views"][-1]
        review["line"] = (np.array(review["line"])+[6, 0]).tolist()
        self.assertEqual(self.trial()["validation"]["status"], "hold")

    def test_group_leak_across_different_edges(self):
        self.spec["groups"][0]["edges"][0]["views"][-1]["group"] = "other"
        self.spec["groups"][1]["edges"][2]["views"][0]["group"] = "other"
        with self.assertRaisesRegex(WeakEvidence, "Separate"):
            self.trial()

    def test_unobservable_dimension(self):
        self.spec["axes"].append(dict(direction=[0, 0, 1], fit=["size"]))
        with self.assertRaisesRegex(WeakEvidence, "dimension"):
            self.trial()

    def test_no_assumed_regular_spacing(self):
        self.spec.pop("relations_confirmed")
        with self.assertRaises(WeakEvidence):
            self.trial()

    def test_overlapping_influences_rejected(self):
        self.spec["groups"][0]["feather"] = 3.
        with self.assertRaisesRegex(ValueError, "Separate the regions"):
            self.trial()
