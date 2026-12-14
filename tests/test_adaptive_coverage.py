"""Tests for focused views, evidence-based inspection groups and local changes."""

import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from cameras.audit_coverage import CoverageAudit, _regions
from PIL import Image
from audit_evidence import _part_changes
from inspection.coverage_plan import plan, zone_focus
from cameras.select_views import select
from inspection.target_views import load_projections
from cameras.view_coverage import inventory, load_tracks


class LocalTargetTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "working.json"
        self.config = dict(colmap=".", cell_size=.5, min_points=1, views=[
            dict(id="a", role="fit"), dict(id="b", role="review"),
            dict(id="held", role="test"), dict(id="weak", role="fit", registration="visual_only")])
        self.path.write_text(json.dumps(self.config))
        (self.root / "cameras.txt").write_text("7 SIMPLE_PINHOLE 100 100 100 50 50\n")
        (self.root / "images.txt").write_text(
            "1 1 0 0 0 1 0 0 7 a\n\n2 1 0 0 0 -1 0 0 7 b\n\n")
        (self.root / "points3D.txt").write_text("1 0 0 4 0 0 0 0 1 0 2 0\n")

    def prepare(self):
        data, active = inventory(self.path)
        space = load_tracks(self.path, data, active)
        space.projections = load_projections(self.path, data, active, space.ids)
        return active, space

    def test_projection_and_nearby_support(self):
        active, space = self.prepare()
        expected = [[0, 0, 4]]
        pair = select(active, space, 2, target=expected)[0]
        self.assertEqual(pair["views"], ["a", "b"])
        self.assertEqual(pair["reason"], "target_pair")
        self.assertEqual(select(active, space, 1, target=expected)[0]["reason"], "target_nearby")
        self.assertEqual(select(active, space, 2, target=[[0, 0, 8]])[0]["reason"], "framing_only")
        self.assertFalse(select(active, space, 0, target=expected))
        self.assertFalse(select(active, space, 2, target=[[0, 0, -2]]))
        self.assertFalse(select(active, space, 2, target=expected, margin=.3))
        both = select(active, space, 2, target=expected + [[1.1, 0, 4]])
        self.assertEqual([x["views"] for x in both], [["b"]])
        active["a"]["inspected"] = True
        self.assertEqual(select(active, space, 1, target=expected)[0]["views"], ["b"])

    def test_same_anchor_must_have_tracks_and_parallax(self):
        (self.root / "points3D.txt").write_text("1 0 0 20 0 0 0 0 1 0 2 0\n")
        active, space = self.prepare()
        choices = select(active, space, 2, target=[[0, 0, 20], [0, 0, 5]])
        self.assertFalse(any(b["reason"] == "target_pair" for b in choices))

    def test_mixed_lenses_only_selected_cameras_must_be_pinhole(self):
        with (self.root / "cameras.txt").open("a") as f:
            f.write("8 RADIAL 100 100 100 50 50 0 0\n")
        active, space = self.prepare()
        self.assertEqual(select(active, space, 2, target=[[0, 0, 4]])[0]["reason"], "target_pair")

    def test_projected_points_exclude_invalid_bundle_pixels(self):
        data = self.config
        data["views"][0]["camera_bundle"] = "a.json"
        self.path.write_text(json.dumps(data))
        pose = np.diag([1., -1., -1., 1.])
        pose[0, 3] = -1
        bundle = dict(schema=1, name="a", camera_to_world_blender=pose.tolist(),
                      size=[100, 100], intrinsics=[100, 100, 50, 50], lens_terms={"k1": .01})
        path = self.root / "a.json"
        path.write_text(json.dumps(bundle))
        with self.assertRaisesRegex(ValueError, "rectified"):
            self.prepare()
        mask = Image.new("L", (100, 100))
        mask.putpixel((75, 50), 255)
        mask.save(self.root / "mask.png")
        bundle.update(rectified=True, exclude="mask.png")
        path.write_text(json.dumps(bundle))
        active, space = self.prepare()
        choices = select(active, space, 2, target=[[0, 0, 4]])
        self.assertEqual([b["views"] for b in choices], [["b"]])

    def test_direct_coverage_rejects_reserved_bundle(self):
        audit = CoverageAudit(self.path)
        cam = self.root / "cam.json"
        cam.write_text(json.dumps(dict(name="a", photo="prepared.png", role="test")))
        view = dict(id="a", role="fit", photo="prepared.png", camera_bundle=cam.name)
        with self.assertRaisesRegex(ValueError, "reserved"):
            audit.bind(self.root, [view], None)

    def test_bind_requires_the_inventory_image(self):
        audit = CoverageAudit(self.path)
        view = dict(id="a", role="fit", photo="other.jpg")
        with self.assertRaisesRegex(ValueError, "photo"):
            audit.bind(self.root, [view], None)
        cam = self.root / "cam.json"
        view["camera_bundle"] = cam.name
        cam.write_text(json.dumps(dict(name="reserved", photo="other.jpg")))
        with self.assertRaisesRegex(ValueError, "image"):
            audit.bind(self.root, [view], None)
        cam.write_text(json.dumps(dict(name="a", photo="prepared.png")))
        with self.assertRaisesRegex(ValueError, "photo"):
            audit.bind(self.root, [view], None)
        view["photo"] = "prepared.png"
        audit.bind(self.root, [view], None)

    def test_unverified_geometry(self):
        active, space = self.prepare()
        with self.assertRaises(ValueError):
            select(active, space, 1, target=[[0, 0, np.nan]])
        with self.assertRaises(ValueError):
            select(active, space, 1, target=[[0, 0, 4]], zone="g0")
        space.centers[0, 0] += 1
        with self.assertRaisesRegex(ValueError, "coordinate frame"):
            select(active, space, 1, target=[[0, 0, 4]])
        (self.root / "cameras.txt").write_text("7 RADIAL 100 100 100 50 50 0 0\n")
        with self.assertRaisesRegex(ValueError, "rectified"):
            self.prepare()

    def test_binary_projection_matches_text(self):
        _, space = self.prepare()
        subdir = self.root / "binary"
        subdir.mkdir()
        (subdir / "images.bin").write_bytes(struct.pack("<Q", 2) + b"".join(
            struct.pack("<I7dI2sQ", i, 1, 0, 0, 0, t, 0, 0, 7, name, 0)
            for i, name, t in ((1, b"a", 1), (2, b"b", -1))))
        (subdir / "cameras.bin").write_bytes(
            struct.pack("<QIiQQ5d", 2, 6, 3, 100, 100, 100, 50, 50, 0, 0)
            + struct.pack("<IiQQ4d", 7, 1, 100, 100, 100, 100, 50, 50))
        data, active = inventory(self.path)
        data["colmap"] = "binary"
        actual = load_projections(self.path, data, active, space.ids)
        np.testing.assert_allclose(actual, space.projections)

    def test_external_bundles_and_scale(self):
        data = self.config
        data.pop("colmap")
        data["tracks"] = "observations.jsonl"
        for scale in (.001, 1000):
            data["cell_size"] = scale
            for v, x in zip(data["views"], (-1, 1)):
                pose = np.diag([1., -1., -1., 1.])
                pose[0, 3] = x * scale
                v["camera_bundle"] = v["id"] + ".json"
                (self.root / v["camera_bundle"]).write_text(json.dumps(dict(
                    camera_to_world_blender=pose.tolist(), size=[100, 100], intrinsics=[100, 100, 50, 50])))
            self.path.write_text(json.dumps(data))
            pt = [0, 0, 4*scale]
            (self.root / data["tracks"]).write_text(json.dumps([pt, ["a", "b", "held", "weak"]]))
            active, space = self.prepare()
            self.assertEqual(select(active, space, 2, target=[pt])[0]["pair"], ["a", "b"])


class InspectionPlanTest(unittest.TestCase):
    def space(self, views, tracks, **options):
        return SimpleNamespace(ids=list(map(str, range(len(views)))), views=views, pairs={},
                               keys=np.array([[i, 0, 0] for i in range(32)]),
                               tracks=tracks, planning=options)

    def test_shared_coordinates_do_not_merge_disconnected_observations(self):
        s = self.space([set(range(32))]*5, [[0, 1], [2, 3]]*5)
        report = plan(s, {"0"})
        self.assertEqual([n["uninspected"] for n in report["zones"]], [0, 32])
        self.assertEqual(report["ungrouped"], ["4"])
        self.assertEqual(zone_focus(s, "g2")[0], {2, 3})
        with self.assertRaises(ValueError):
            zone_focus(s, "g1")

    def test_dense_repeat_cameras_do_not_trigger_split(self):
        for n in (2, 60):
            s = self.space([set(range(32))]*n, [list(range(n))]*10)
            self.assertEqual(plan(s, set())["zones"][0]["status"], "probe_target_met")

    def test_growth_subdivides_route_and_records_local_join(self):
        s = self.space([set(range(max(0, i-1), min(i+4, 32))) for i in range(0, 32, 4)],
                       [[i, i+1] for i in range(7)]*5, probe_views=2, max_depth=1)
        report = plan(s, {"4"}, {"3"})
        parent, a, b = report["zones"]
        self.assertEqual(parent["cells"], a["cells"] + b["cells"])
        self.assertEqual(parent["adjacent_inspected"], ["4"])
        self.assertFalse(parent["adjacent_scored"])
        self.assertFalse(a["children"])
        self.assertTrue(zone_focus(s, "g0.0")[1].isdisjoint(zone_focus(s, "g0.1")[1]))

    def test_strip_overlap_alone_is_not_a_local_join(self):
        s = self.space([{0, 1}, {0, 2}], [])
        s.block = 8
        s.keys = np.array([[7, 0, 2], [8, 7, 2], [8, 1, 2]])
        _, seams = _regions(s, {"0"}, {"1"}, {})
        self.assertEqual(seams[0]["shared_views"], ["0", "1"])
        self.assertEqual(seams[0]["adjacent_views"], ["1"])
        self.assertFalse(seams[0]["adjacent_inspected"])

    def test_regressions_survive_aggregate_gain(self):
        rows = [dict(id=k, parts={"rim": dict(iou_delta=n, delta_e_ok_change=n)})
                for k, n in zip("abcd", (.2, -.01, 0., None))]
        result = _part_changes(rows)["rim"]
        self.assertTrue(result["mixed"])
        self.assertEqual(result["iou_delta"]["regressed"], ["b"])
        self.assertEqual(result["delta_e_ok_change"]["regressed"], ["a"])
        self.assertEqual(result["iou_delta"]["unpaired"], ["d"])
        self.assertEqual(result["iou_delta"]["unchanged"], ["c"])

    def test_propagation_cannot_chain_through_unchecked_views(self):
        s = self.space([{0}, {0, 1}, {1, 2}, {3}, {3, 4}], [[0, 1], [1, 2], [3, 4]]*5)
        s.support = lambda names: (set().union(*(s.views[int(k)] for k in names)), set())
        active = {k: {} for k in s.ids}
        with self.assertRaisesRegex(ValueError, "overview"):
            select(active, s, 2, propagate=True)
        active["0"]["inspected"] = True
        first = select(active, s, 4, propagate=True)
        self.assertEqual([b["views"] for b in first], [["1"]])
        self.assertEqual(first[0]["anchors"]["1"]["anchor"], "0")
        active["1"]["inspected"] = True
        second = select(active, s, 2, propagate=True)
        self.assertEqual(second[0]["anchors"]["2"]["anchor"], "1")
        active["2"]["inspected"] = True
        self.assertFalse(select(active, s, 2, propagate=True))

    def test_overview_is_global_and_does_not_claim_inspection(self):
        s = self.space([set(range(20))]*2 + [set(range(20, 32))]*2 + [{0, 1}]*2,
                       [[0, 1], [2, 3], [4, 5]]*5, probe_views=2)
        report = plan(s, set(), subjects={"handle": {"source_views": ["4"]}})
        overview = report["overview"]
        self.assertEqual(overview["views"], ["0", "2"])
        self.assertEqual(overview["gains"], [20/32, 12/32])
        self.assertEqual(overview["missed_groups"], ["g4"])
        self.assertEqual(overview["missed_subjects"], ["handle"])
        self.assertTrue(all(n["uninspected"] == n["cells"] for n in report["zones"]))

    def test_overview_target_determines_count_and_batches(self):
        # Sixteen complementary cameras, two cells per camera.
        s = self.space([{2*i, 2*i+1} for i in range(16)], [[0, 1]]*5)
        info = plan(s, set())["overview"]
        self.assertEqual(info["stop_reason"], "target_met")
        self.assertEqual(len(info["views"]), 14)
        self.assertEqual(list(map(len, info["batches"])), [8, 6])
        self.assertLess(info["coverage"][-2], .85)
        self.assertEqual(info["coverage"][-1], 28/32)
        self.assertEqual(info["shape_budget"], 4)
        self.assertEqual(info["shape_views"], [])
        s.planning.update(overview_target=.25, probe_views=2)
        self.assertEqual(plan(s, set())["overview"]["views"], ["0", "1", "2", "3"])

    def test_supplement_adds_parallax_and_tracks_combined_gaps(self):
        s = self.space([set(range(28)), {0, 1, 28}, {2, 3, 29}, {28, 29, 30, 31}],
                       [[0, 1], [0, 2]]*5, shape_ratio=1.)
        s.pairs = {(0, 1): {0, 1}, (0, 2): {2}, (1, 3): {28}}
        subjects = {"part": {"source_views": ["1"]}}
        info = plan(s, set(), subjects=subjects)["overview"]
        self.assertEqual(info["views"], ["0"])
        self.assertEqual(info["shape_views"], ["1"])
        self.assertEqual(info["batches"], [["0", "1"]])
        self.assertEqual(info["paired_coverage"], 2/32)
        self.assertEqual(info["combined_coverage"], 29/32)
        self.assertFalse(info["missed_subjects"])
        s.planning.update(shape_ratio=0)
        no_extra = plan(s, set(), subjects=subjects)["overview"]
        self.assertEqual(no_extra["missed_subjects"], ["part"])
        self.assertEqual(no_extra["paired_coverage"], 0)

    def test_small_gains_can_stop_or_reach_target(self):
        s = self.space([set(range(26))]+[{i} for i in range(26, 32)], [[0, 1]]*5)
        info = plan(s, set())["overview"]
        self.assertEqual(info["stop_reason"], "low_gain")
        self.assertEqual(info["coverage"], [26/32])
        s.planning.update(overview_target=27/32)
        self.assertEqual(plan(s, set())["overview"]["stop_reason"], "target_met")
        s.planning.update(overview_target=1, min_gain_ratio=0)
        self.assertEqual(len(plan(s, set())["overview"]["views"]), 7)

    def test_no_supported_cells_and_invalid_settings(self):
        s = self.space([set(), set()], [[0, 1]]*5)
        s.keys = np.empty((0, 3), dtype=int)
        info = plan(s, set())["overview"]
        self.assertEqual(info["stop_reason"], "no_support")
        self.assertEqual(info["batches"], [])
        self.assertIsNone(info["combined_coverage"])
        self.assertIsNone(info["paired_coverage"])
        for key, value in (("overview_target", 0), ("shape_ratio", -1), ("shape_ratio", True),
                           ("min_gain_ratio", float("nan")), ("overview_target", "85%")):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                s.planning = {key: value}
                plan(s, set())

    def test_percentage_budget_exact_integer(self):
        s = self.space([{i // 2} for i in range(200)], [[0, 1]]*5,
                       overview_target=1, shape_ratio=.07)
        s.keys = np.array([[i, 0, 0] for i in range(100)])
        s.pairs = {(i, i+1): {i // 2} for i in range(0, 200, 2)}
        overview = plan(s, set())["overview"]
        self.assertEqual(len(overview["views"]), 100)
        self.assertEqual(len(overview["shape_views"]), 7)

    def test_percentage_equal_to_gain_floor_is_accepted(self):
        s = self.space([set(range(100)), set(range(100, 107)), {107}], [[0, 1]]*5,
                       overview_target=1, min_gain_ratio=.07)
        s.keys = np.array([[i, 0, 0] for i in range(108)])
        self.assertEqual(plan(s, set())["overview"]["views"], ["0", "1", "2"])

    def test_shape_anchor_and_snapshot_isolation(self):
        import io
        from inspection.coverage_plan import comparison_anchors
        from cameras.select_views import inspection_rounds
        s = self.space([{0, 1, 2}]*3, [[0, 2]]*10 + [[1, 2]]*5)
        s.pairs = {(0, 2): {0}, (1, 2): {1, 2}}
        row = comparison_anchors(s, {"0", "1"}, ["2"])["2"]
        self.assertEqual((row["anchor"], row["shape_anchor"], row["new_paired_cells"]), ("0", "1", 2))
        local = comparison_anchors(s, {"0", "1"}, ["2"], focus={0})["2"]
        self.assertNotIn("shape_anchor", local)
        self.assertEqual(local["new_paired_cells"], 1)
        s.planning["shared_tracks"] = 11
        row = comparison_anchors(s, {"0", "1"}, ["2"])["2"]
        self.assertTrue(row["weak_shape_link"])
        self.assertNotIn("anchor", row)
        active = {"a": {}, "b": {}}
        a, b = inspection_rounds(active, io.StringIO('["a"]\n["b"]\n'))
        self.assertTrue(a["a"]["inspected"])
        self.assertFalse(b["a"]["inspected"])
        self.assertNotIn("inspected", active["a"])
        with self.assertRaises(ValueError):
            list(inspection_rounds(active, ['["test"]']))
