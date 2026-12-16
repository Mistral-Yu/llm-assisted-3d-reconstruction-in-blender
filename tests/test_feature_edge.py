"""Local, reversible structural edge trials on a folded panel."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from contours.constraints import WeakEvidence
from contours.deformation import local_positions
from contours.fit_edge import propose


class EdgeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.v = np.array(
            [
                [-1.0, 0.1, -4],
                [1.0, 0.14, -4],
                [-1.0, 1, -4],
                [1.0, 1, -4],
                [-1.0, -1, -4.6],
                [1.0, -1, -4.6],
            ]
        )
        self.faces = np.array([[0, 1, 3], [0, 3, 2], [1, 0, 4], [1, 4, 5]])
        self.cams = {}
        self.spec = {
            "edge": [0, 1],
            "region": [-1.1, -0.3, -4.2, 1.1, 0.3, -3.8],
            "feather": 0.3,
            "window_px": 10,
            "uncertainty_px": 1.5,
            "structure_confirmed": True,
            "views": [],
        }
        for i, y in enumerate((-0.6, 0.6, 0.2)):
            pose = np.eye(4)
            pose[1, 3] = -y
            self.cams[str(i)] = {
                "world_to_camera": pose.tolist(),
                "size": [240, 200],
                "projection": [[1.5, 0, 0, 0], [0, 1.8, 0, 0], [0, 0, -1, -1], [0, 0, -1, 0]],
            }
            v = round(100 + 45 * y)
            view = {"camera": str(i), "registration": "verified", "visible": True}
            if i < 2:
                view.update(role="fit", photo=f"{i}.png")
                photo = np.full((200, 240), 40, np.uint8)
                photo[v:] = 205
                Image.fromarray(photo).save(self.root / view["photo"])
            else:
                view.update(role="review", line=[[75, v], [165, v]])
            self.spec["views"].append(view)

    def run_fit(self):
        return propose(self.v, self.faces, self.cams, self.spec, self.root)

    def test_replay_and_sealed_view(self):
        self.spec["views"].append({"role": "test", "registration": "verified", "camera": "missing"})
        trial = self.run_fit()
        self.assertEqual(trial["validation"]["status"], "preview")
        new = local_positions(self.v, trial)
        np.testing.assert_array_equal(new[2:], self.v[2:])
        self.assertLess(np.max(abs(new[:2, 1])), 0.025)
        self.assertLess(np.max(abs(new[:2, 2] + 4)), 0.1)
        self.assertLess(trial["scores"]["2"]["after_px"], 1.0)

    def test_false_stripe_and_nonstructural_edge(self):
        self.spec["views"][-1]["line"] = [[75, 103], [165, 103]]
        out = self.run_fit()
        self.assertEqual(out["validation"]["status"], "hold")
        self.assertNotIn("controls", out)
        self.spec["structure_confirmed"] = False
        self.assertRaises(WeakEvidence, self.run_fit)

    def test_flat_diagonal_and_occlusion(self):
        self.spec["edge"] = [0, 3]
        self.assertRaises(WeakEvidence, self.run_fit)
        self.spec["edge"] = [0, 1]
        self.v = np.vstack((self.v, [[-2, -1, -3], [2, -1, -3], [0, 2, -3]]))
        self.faces = np.vstack((self.faces, [6, 7, 8]))
        self.assertRaisesRegex(WeakEvidence, "occluded", self.run_fit)

    def test_visibility_and_ambiguity(self):
        image = Image.new("L", (240, 200), 255)
        image.save(self.root / "exclude.png")
        self.spec["views"][0]["motion_exclude"] = "exclude.png"
        self.assertRaises(WeakEvidence, self.run_fit)
        del self.spec["views"][0]["motion_exclude"]
        stripe = np.full((200, 240), 40, np.uint8)
        stripe[63:73] = 205
        Image.fromarray(stripe).save(self.root / "0.png")
        self.assertRaises(WeakEvidence, self.run_fit)

    def test_missing_review_and_repeated_pose(self):
        self.spec["views"][-1]["registration"] = "visual_only"
        self.assertRaises(WeakEvidence, self.run_fit)
        self.cams["1"] = self.cams["0"]
        self.assertRaisesRegex(WeakEvidence, "Repeated", self.run_fit)

    def test_copy_only_cli(self):
        np.savez(
            self.root / "part.npz",
            vertices=self.v,
            triangles=self.faces,
            cameras=json.dumps(self.cams),
            object_names=["Fold"],
        )
        (self.root / "line.json").write_text(json.dumps(self.spec), encoding="utf-8")
        cmd = [
            sys.executable,
            "-B",
            str(SKILL_SCRIPTS / "contours/fit_edge.py"),
            "part.npz",
            "line.json",
            "report.json",
        ]
        subprocess.run(cmd, check=True, cwd=self.root)
        path = self.root / "report.json"
        saved = path.read_bytes()
        self.assertEqual(json.loads(saved)["objects"], ["Fold"])
        self.assertNotEqual(
            subprocess.run(cmd, cwd=self.root, check=False, capture_output=True).returncode, 0
        )
        self.assertEqual(path.read_bytes(), saved)

    def test_duplicate_group_and_fixed_ring(self):
        for view in self.spec["views"]:
            view["group"] = "one"
        self.assertRaisesRegex(WeakEvidence, "distinct group", self.run_fit)
        for view in self.spec["views"]:
            del view["group"]
        self.spec["region"] = [-2, -2, -6, 2, 2, -2]
        self.assertRaisesRegex(WeakEvidence, "fixed vertices", self.run_fit)

    def test_axis_and_scale(self):
        self.spec["axis"] = [1, 0, 0]
        self.assertRaises(ValueError, self.run_fit)
        self.spec["axis"] = [0, 1, 0]
        self.v *= 1000
        self.spec["region"] = (np.asarray(self.spec["region"]) * 1000).tolist()
        self.spec["feather"] *= 1000
        for camera in self.cams.values():
            camera["world_to_camera"][1][3] *= 1000
        trial = self.run_fit()
        new = local_positions(self.v, trial)
        np.testing.assert_allclose(new[:, [0, 2]], self.v[:, [0, 2]])
        self.assertLess(np.max(abs(new[:2, 1])), 25)

    def test_reserved_camera_and_no_evidence(self):
        self.cams["0"]["role"] = "test"
        self.assertRaisesRegex(ValueError, "reserved", self.run_fit)
        del self.cams["0"]["role"]
        Image.new("RGB", (240, 200), "gray").save(self.root / "0.png")
        self.assertRaises(WeakEvidence, self.run_fit)
