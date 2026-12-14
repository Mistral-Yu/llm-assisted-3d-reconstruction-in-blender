"""Working photo coverage is evidence for follow-up, never a completion gate."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from cameras.audit_coverage import CoverageAudit
from audit_evidence import position_key
from inspection.audit_parts import audit
from cameras.select_views import select


class ViewCoverageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "views.json"
        self.views = [dict(id=k, role="fit", center=[x, 0, 0]) for k, x in
                      zip("abcd", (-1, 1, 1.01, 1.5))]
        self.views += [dict(id="hold", role="test"), dict(id="x", role="unused")]
        self.views[0]["inspected"] = True
        self.data = dict(views=self.views, cell_size=1, min_points=1, region_cells=2)
        self.lines = [[[-.1, 0, 4], ["a", "b", "hold"]], [[.1, 0, 4], ["b", "c"]],
                      [[8, 0, 4], ["x", "a", "hold"]]]

    def setup_inventory(self, tracks=True):
        if tracks:
            self.data["tracks"] = "points.jsonl"
            (self.root / "points.jsonl").write_text("".join(json.dumps(v)+"\n" for v in self.lines))
        self.path.write_text(json.dumps(self.data))
        return CoverageAudit(self.path)

    def test_shared_track_and_border(self):
        obj = self.setup_inventory()
        info = obj.report(add=1)
        self.assertEqual(info["next_views"][0]["views"], ["b"])
        s = info["spatial"]
        self.assertEqual((s["cells"], s["inspected"], s["possible_pairs"]), (2, 1, 1))
        self.assertEqual(s["boundaries"][0]["shared_views"], ["b"])
        self.assertEqual(sum(r["cells"] for r in s["regions"]), 2)
        self.assertEqual(s["unscored"], 2)
        self.assertEqual(s["no_position_hit"], 0)
        self.assertEqual(select(obj.active, obj.space, 0), [])
        self.assertEqual(select(obj.active, obj.space, 1, "shape", [-1, 0, 0])[0]["views"], ["b"])
        with self.assertRaises(ValueError):
            select(obj.active, obj.space, 1, "shape", [100, 0, 0])

    def test_separate_points_in_same_cell_do_not_establish_pair(self):
        self.lines = [[[0, 0, 4], ["a", "b"]], [[0, 0, 4], ["c", "d"]]]
        obj = self.setup_inventory()
        self.assertEqual(obj.space.support({"a", "d"}), ({0}, set()))
        self.assertEqual(obj.space.support({"a", "b"}), ({0}, {0}))

    def test_photo_only_and_weak_tracks(self):
        self.views[1].update(registration="visual_only", subjects=["sign"])
        self.views[4].update(subjects=["hidden"], inspected=True)
        self.data["subjects"] = {"sign": {"modeled": False}}
        info = self.setup_inventory(False).report()
        self.assertIsNone(info["spatial"])
        self.assertEqual(info["next_views"], [dict(views=["b"], reason="visual_inventory")])
        self.assertEqual(info["subjects"]["sign"]["flags"], ["uninspected", "unmodeled", "unverified"])
        self.assertNotIn("hidden", info["subjects"])
        self.assertIsNone(self.setup_inventory().space)
        self.views[1].pop("registration")
        self.data["min_points"] = 5
        weak = self.setup_inventory().report()["spatial"]
        self.assertEqual((weak["cells"], weak["weak_cells"]), (0, 2))
        self.data["subjects"]["sign"]["verified_by"] = ["hold"]
        with self.assertRaises(ValueError):
            self.setup_inventory().report()

    def test_scale_and_camera_budget(self):
        self.data.pop("cell_size")
        self.views[0]["inspected"] = False
        before = self.setup_inventory().report(add=2)
        self.assertEqual(before["next_views"][0]["views"], ["a", "b"])
        for v in self.views[:4]:
            v["center"] = [v["center"][0]*1000, 0, 0]
        for xyz, _ in self.lines:
            xyz[:] = [x * 1000 for x in xyz]
        after = self.setup_inventory().report(add=2)
        self.assertEqual(before["next_views"], after["next_views"])
        self.assertAlmostEqual(before["spatial"]["cell_size"]*1000, after["spatial"]["cell_size"])
        self.views[3].update(subjects=["rare"], registration="visual_only")
        self.assertEqual(self.setup_inventory().report(add=3)["next_views"][0]["views"], ["d"])

    def test_invalid_inventory_and_budget(self):
        with self.assertRaises(ValueError):
            self.setup_inventory().report(add=-1)
        for bad in (dict(expected_views=["a"]), dict(max_points=0), dict(angles=[0, 30])):
            self.data.update(bad)
            with self.assertRaises(ValueError):
                self.setup_inventory()
            self.data.pop(next(iter(bad)))
        self.views[1]["image"] = "a"
        with self.assertRaises(ValueError):
            self.setup_inventory()

    def test_colmap_readers(self):
        self.data.update(views=self.views[:2], colmap=".")
        names = ["a", "b"]
        poses = [(i, 1, 0, 0, 0, 3-2*i, 0, 0, 1) for i in (1, 2)]
        (self.root / "images.bin").write_bytes(struct.pack("<Q", 2) + b"".join(
            struct.pack("<I7dI", *pose) + name.encode() + b"\0" + struct.pack("<Q", 0)
            for pose, name in zip(poses, names)))
        (self.root / "points3D.bin").write_bytes(
            struct.pack("<QQ3d3BdQ4I", 1, 77, 0, 0, 4, 0, 0, 0, 1., 2, 1, 0, 2, 0))
        before = self.setup_inventory(False).report()
        self.assertEqual(before["spatial"]["possible_pairs"], 1)
        (self.root / "images.txt").write_text("".join(
            " ".join(map(str, pose))+" "+name+"\n\n" for pose, name in zip(poses, names)))
        (self.root / "points3D.txt").write_text("77 0 0 4 0 0 0 1 1 0 2 0\n")
        self.assertEqual(before, self.setup_inventory(False).report())
        output = subprocess.check_output([sys.executable, str(SKILL_SCRIPTS / "cameras" / "view_coverage.py"), str(self.root)])
        self.assertEqual([v["role"] for v in json.loads(output)["views"]], ["unused"]*2)

    def test_position_evidence_and_missing_part(self):
        self.views[1]["photo"] = "a.png"
        parts = {"wall": {"index": 1}, "door": {"index": 2}}
        v = dict(id="b", role="fit", photo="a.png", render="a.png", render_ids="id.png",
                 render_positions="pos.npz", masks={"door": "a.png"})
        Image.new("L", (48, 32), 255).save(self.root / "a.png")
        Image.new("L", (48, 32), 1).save(self.root / "id.png")
        manifest = self.root / "audit.json"
        frame = [[2, 0, 0, 3], [0, 2, 0, 0], [0, 0, 2, 0], [0, 0, 0, 1]]
        (self.root / "frame.json").write_text(json.dumps(dict(world_from_source=frame)))
        for alignment in [None, "frame.json"]:
            manifest.write_text(json.dumps(dict(parts=parts, views=[v], alignment=alignment)))
            ids = np.ones((32, 48), "<u2")
            np.savez(self.root / "pos.npz", xyz=np.tile([2.8, 0, 8], (ids.size, 1)),
                     ids_sha256=hashlib.sha256(ids).hexdigest(),
                     view_key=position_key(self.root, v, alignment, ids.shape))
            obj = self.setup_inventory()
            scores = audit(manifest, coverage=obj)
            self.assertEqual(scores, audit(manifest))
            info = obj.report(scores)
            self.assertIn("no_mask_overlap", info["subjects"]["door"]["flags"])
            s = info["spatial"]
            self.assertEqual(s["position_hits"], int(bool(alignment)))
            self.assertEqual(s["no_position_hit"], int(bool(alignment)))
        self.data["same_frame"] = True
        with self.assertRaises(ValueError):
            audit(manifest, coverage=self.setup_inventory())
        with self.assertRaises(ValueError):
            obj.bind(self.root, [dict(id="hold", role="test")], None)
        v.update(role="test")
        manifest.write_text(json.dumps(dict(parts=parts, views=[v])))
        result = subprocess.run([sys.executable, str(SKILL_SCRIPTS / "inspection" / "audit_parts.py"),
                                 str(manifest), "--coverage", str(self.path)], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"fit/review-only", result.stderr)
