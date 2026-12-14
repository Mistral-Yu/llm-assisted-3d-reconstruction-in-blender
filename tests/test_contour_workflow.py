"""Exercise the optional registered contour workflow without a proprietary asset."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

from skill_paths import SKILL_SCRIPTS

TOOLS = SKILL_SCRIPTS / "contours"
sys.path.insert(0, str(SKILL_SCRIPTS))
from contours.check_camera import check
from contours.constraints import WeakEvidence, exclude_cuts, local_mesh, observable_axes
from contours.contour_solver import Observation, cross_validate, project, solve
from contours.deformation import local_positions, taper
from contours.plane_points import estimate
from contours.portable_raster import raster_coverage
from contours.visual_hull import hull


def camera(yaw=0, pitch=0):
    rotation = Rotation.from_euler("yx", [yaw, pitch], degrees=True).as_matrix()
    pos = np.eye(4)
    pos[:3, :3] = rotation.T @ np.diag([1., -1., -1.])
    pos[:3, 3] = -rotation.T @ [0., 0., 3.5]
    return dict(schema=1, size=[100, 100], intrinsics=[140, 145, 49, 51],
                camera_to_world_blender=pos.tolist())


def projection(bundle):
    fx, fy, cx, cy = bundle["intrinsics"]
    return np.array([[fx, 0, -cx], [0, -fy, -cy], [0, 0, -1]]) @ np.linalg.inv(
        bundle["camera_to_world_blender"])[:3]


def projected_points():
    pts = np.random.default_rng(13).uniform(-.7, .7, (60, 3))
    xy = project(pts, projection(camera()))[:, :2]
    marks = np.column_stack([pts, xy]).tolist()
    return dict(fit=marks[:40], check=marks[40:])


def shape():
    xyz = np.random.default_rng(3).normal(size=(96, 3))
    xyz = xyz / np.linalg.norm(xyz, axis=1)[:, None] * [.7, .46, .53]
    return xyz, ConvexHull(xyz).simplices


def observations(angles):
    v, f = shape()
    views = []
    for i, angle in enumerate(angles):
        p = projection(camera(*angle))
        mask = raster_coverage(project(v, p), f, (100, 100))
        views.append(Observation(str(i), p, mask, np.ones_like(mask)))
    return views


WIDE = [(0, 5), (65, -20), (125, 20), (187, 15), (240, -25), (313, 50)]


class CameraTest(unittest.TestCase):
    def test_pose_focal_and_unchanged(self):
        marks = projected_points()
        good, info = check(camera(), marks)
        self.assertEqual("unchanged", info["status"])
        wrong = camera(4, -2)
        wrong["intrinsics"][:2] = [154, 159.5]
        recovered, info = check(wrong, marks, focal=True)
        self.assertEqual("refined", info["status"])
        np.testing.assert_allclose(projection(recovered), projection(good), atol=1.e-6)
        self.assertEqual(154, wrong["intrinsics"][0])

    def test_no_reuse_or_contradictory_checks(self):
        marks = projected_points()
        marks["check"][0] = marks["fit"][0]
        self.assertIsNone(check(camera(), marks)[0])
        marks = projected_points()
        for row in marks["check"]:
            row[3] += 9
        self.assertIsNone(check(camera(3), marks)[0])
        for field in ({"role": "test"}, {"registration": "visual_only"}):
            with self.assertRaises(ValueError):
                check(dict(camera(), **field), marks)

    def test_plane_is_local_and_requires_a_check(self):
        marks = dict(fit=[[0, 0, 5, 10], [1, 0, 55, 10], [0, 2, 5, 50], [1, 2, 55, 50]],
                     pixels=[[30, 30], [60, 30]])
        self.assertEqual(estimate(marks)["status"], "hold")
        result = estimate(dict(marks, check=[[.5, 1.5, 30, 40]]))
        self.assertEqual(result["status"], "plane_only")
        np.testing.assert_allclose(result["xy"][0], [.5, 1.])
        self.assertIsNone(result["xy"][1])
        self.assertEqual(estimate(dict(marks, check=[[.5, 1.5, 45, 40]]))["status"], "hold")

    def test_degenerate_plane(self):
        with self.assertRaises(ValueError):
            estimate(dict(fit=[[i, i, i*5, i*5] for i in range(5)]))


class ContourTest(unittest.TestCase):
    def test_motion_subspace_and_strain(self):
        v, f = shape()
        source = v + [.065, 0., 0.]
        views = observations(WIDE)
        for constraint in (dict(axis=[1, 0, 0]), dict(tangent_normal=[0, 1, 0])):
            params, trace = solve(source, f, views, iterations=3, **constraint)
            self.assertGreater(trace["steps"][-1]["iou"], trace["steps"][0]["iou"])
            dest = local_positions(source, params)
            np.testing.assert_allclose(dest[:, 1], source[:, 1], atol=1.e-12)
        with self.assertRaises(WeakEvidence):
            observable_axes(np.diag([1., 1., .001]), axis=[0, 0, 1])

    def test_empty_and_nearby_views(self):
        v, f = shape()
        self.assertEqual(cross_validate([], [], [])["status"], "insufficient_views")
        rows = observations([(0, 1), (4, 1), (8, 1)])
        params, _ = solve(v, f, rows, nodes=0, iterations=1)
        self.assertLess(np.asarray(params["motion_basis"]).shape[1], 3)
        self.assertEqual(cross_validate(v, f, rows)["status"], "insufficient_views")

    def test_local_replay_is_frozen_beyond_overlap(self):
        y = np.arange(-7., 8.)
        pts = np.array([[x, i, 0.] for i in y for x in [-1., 1.]])
        faces = np.array([[0, 1, 2], [2, 1, 3]])[None] + 2*np.arange(14)[:, None, None]
        box = [-2, -1, -1, 2, 1, 1]
        pv, _, cuts = local_mesh(pts, faces.reshape(-1, 3), box, 2.)
        self.assertEqual(len(cuts), 2)
        view = observations([(0, 0)])[0]
        xy = pv*5+50
        masked = exclude_cuts(view, xy, cuts)
        self.assertFalse(masked.valid[round(xy[cuts[0, 0], 1]), 50])
        field = dict(model="contour-rbf-v1", center=[0]*3, nodes=[], scale=1., radius=1.,
                     controls=[[.1, 0., 0.]]+[[0.]*3]*3, region=box, feather=2.)
        result = local_positions(pts, field)
        np.testing.assert_allclose((result-pts)[:, 0], .1*taper(pts, box, 2.))
        fixed = abs(pts[:, 1]) >= 3
        np.testing.assert_array_equal(pts[fixed], result[fixed])

    def test_hull_warns_on_one_sided_views(self):
        arc = observations([(a, 4) for a in (1, 9, 17, 25, 33, 41)])
        self.assertEqual(hull(arc, resolution=20)[2]["status"], "hold")
        self.assertEqual(hull(observations(WIDE), resolution=20)[2]["status"], "reference_only")

    def test_standalone_commands_ignore_non_fit_and_unverified_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            pts, tri = shape()
            np.savez(dest/"in.npz", vertices=pts, triangles=tri, cameras="{}", object_names=["part"])
            (dest/"camera.json").write_text(json.dumps(camera()))
            Image.fromarray(observations([(0, 0)])[0].mask).save(dest/"s.png")
            row = dict(id="a", role="fit", registration="verified", camera_bundle="camera.json",
                       masks=dict(subject="s.png"))
            rows = [row, dict(row, id="b", role="test", camera_bundle="absent"),
                    dict(row, id="c", registration="visual_only", camera_bundle="absent"),
                    dict(row, id="d", camera_bundle="absent")]
            rows[-1].pop("registration")
            manifest = dict(views=rows, parts=dict(subject=dict(index=1, objects=["part"])))
            (dest/"m.json").write_text(json.dumps(manifest))
            for name, args in [("fit_registered.py", ["in.npz", "m.json", "subject", "fit.json"]),
                               ("visual_hull.py", ["m.json", "subject", "proxy"])]:
                subprocess.run([sys.executable, str(TOOLS/name), *args], cwd=dest,
                               capture_output=True, check=True)
            fit = json.loads((dest/"fit.json").read_bytes())
            self.assertEqual(fit["usable"], ["a"])
            self.assertFalse((dest/"proxy/silhouette-reference.ply").exists())
            self.assertEqual(json.loads((dest/"proxy/report.json").read_bytes())["status"], "hold")


class AuditTrialsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        pts, tri = shape()
        source = pts * [1.22, .8, 1.1]
        np.savez(self.root / "mesh.npz", vertices=source, triangles=tri, cameras="{}", object_names=["part"])
        self.parts = {"body": dict(index=1, objects=["part"], contour_trial=dict(mesh="mesh.npz", size=96))}
        self.rows = []
        for i, angle in enumerate(WIDE):
            key = str(i)
            cam = camera(*angle)
            cam["exclude"] = f"{i}-exclude.png"
            (self.root / f"{i}.json").write_text(json.dumps(cam))
            for suffix, verts in [("mask", pts), ("ids", source)]:
                mask = raster_coverage(project(verts, projection(cam)), tri, (100, 100))
                Image.fromarray(mask.astype("uint8") * (255 if suffix == "mask" else 1)).save(
                    self.root / f"{i}-{suffix}.png")
            Image.new("L", (100, 100)).save(self.root / f"{i}-exclude.png")
            self.rows.append(dict(id=key, role="fit", registration="verified", group=key,
                                  camera_bundle=f"{i}.json", masks={"body":f"{i}-mask.png"},
                                  photo=f"{i}-mask.png", render=f"{i}-mask.png", render_ids=f"{i}-ids.png",
                                  part_visibility={"body":"clear"}))

    def run_audit(self, rows, error=None):
        manifest = self.root / "audit.json"
        manifest.write_text(json.dumps(dict(parts=self.parts, views=rows)))
        run = subprocess.run([sys.executable, str(SKILL_SCRIPTS / "inspection" / "audit_parts.py"), "audit.json",
                              "--contour-trials", "trials"], cwd=self.root, capture_output=True, text=True)
        if error:
            self.assertEqual(run.returncode, 2)
            self.assertIn(error, run.stderr)
            return
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)["contour_trials"]["body"]

    def test_rigid_trial_preserves_lengths_and_reports_each_check(self):
        pts, tri = shape()
        source = pts @ Rotation.from_euler("xyz", [7, -10, 9], degrees=True).as_matrix() + [.11, .09, -.09]
        np.savez(self.root/"pose.npz", vertices=source, triangles=tri, cameras="{}", object_names=["part"])
        (self.root/"m.json").write_text(json.dumps(dict(parts=self.parts, views=self.rows)))
        cmd = [sys.executable, str(TOOLS/"fit_registered.py"), "pose.npz", "m.json", "body", "out.json", "--rigid"]
        for opt in (["--nodes", "2"], ["--axis", "1", "0", "0"]):
            self.assertEqual(subprocess.run(cmd+opt, cwd=self.root, capture_output=True).returncode, 2)
        subprocess.run(cmd, cwd=self.root, capture_output=True, check=True)
        result = json.loads((self.root/"out.json").read_bytes())
        trial = local_positions(source, result)
        self.assertEqual(result["validation"]["status"], "supported")
        self.assertLess(np.linalg.norm(trial-pts), .25 * np.linalg.norm(source-pts))
        for fold in result["validation"]["folds"]:
            gains = fold["iou_gain_by_view"]
            self.assertEqual(set(gains), set(fold["check"]))
            self.assertAlmostEqual(np.mean(list(gains.values())), fold["gain"])
        def lengths(x):
            return np.linalg.norm(x[:, None]-x, axis=2)
        np.testing.assert_allclose(lengths(source), lengths(trial), atol=1e-12)

    def test_auto_trial_and_reuse(self):
        first = self.run_audit(self.rows)
        self.assertFalse(first["reused"])
        self.assertEqual(first["status"], "supported")
        candidate = json.loads((self.root / "trials" / first["report"]).read_bytes())
        self.assertGreater(candidate["validation"]["mean_gain"], 0)
        self.assertEqual(candidate["model"], "contour-rbf-v1")
        self.rows[0]["photo"] = "0-exclude.png"
        self.assertTrue(self.run_audit(self.rows)["reused"])
        Image.new("L", (100, 100), 255).save(self.root / "0-exclude.png")
        second = self.run_audit(self.rows)
        self.assertNotEqual(first["report"], second["report"])
        self.assertFalse(second["reused"])

    def test_trial_requires_distinct_verified_views(self):
        self.assertEqual(self.run_audit(self.rows[:2])["status"], "insufficient_views")
        self.assertEqual(self.run_audit([dict(v, group="same") for v in self.rows])["status"],
                         "insufficient_views")
        self.assertEqual(self.run_audit([dict(v, camera_bundle="0.json") for v in self.rows])["status"],
                         "insufficient_directions")
        for extra in (dict(role="review"), dict(registration="visual_only"),
                      dict(part_visibility={"body":"occluded"})):
            trial = self.run_audit(self.rows[:2] + [dict(v, **extra) for v in self.rows[2:]])
            self.assertEqual(trial["eligible_views"], ["0", "1"])
        self.run_audit([dict(self.rows[0], role="test", photo="absent")], "fit/review-only")
        self.assertFalse((self.root / "trials").exists())

    def test_trial_rejects_held_bundle_and_ignores_isolated_change(self):
        p = self.root / "0.json"
        p.write_text(json.dumps(dict(camera(), role="review")))
        self.run_audit([dict(self.rows[0], photo="absent")], "non-fit camera")
        p.write_text(json.dumps(camera()))
        pts, tri = shape()
        np.savez(self.root / "mesh.npz", vertices=pts, triangles=tri, cameras="{}", object_names=["part"])
        mask = Image.open(self.root / "0-mask.png")
        with mask:
            Image.fromarray(np.roll(np.array(mask), 8, axis=1)).save(self.root / "offset.png")
        self.rows[0]["masks"]["body"] = "offset.png"
        for i in range(1, len(self.rows)):
            with Image.open(self.root / f"{i}-mask.png") as im:
                im.point(lambda x: int(x > 0)).save(self.root / f"{i}-ids.png")
        self.assertEqual(self.run_audit(self.rows)["status"], "no_repeated_offset")
        self.assertFalse((self.root / "trials").exists())


if __name__ == "__main__":
    unittest.main()
