"""Check physical source counts, fixture research and optional rig records."""
import csv
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

from test_check_research import CHECK, seed

helper = runpy.run_path(str(CHECK))
LIGHTING = helper["LIGHTING"]


def put(path, rows):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        header = next(csv.reader(stream))
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)


class LightingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "調査" / "register"
        self.folder = self.root.parent / "lighting"
        helper["init"](self.root)
        helper["init"](self.folder, lighting=True)
        self.rows = seed()
        self.rows["inventory.csv"][0].update(name="ceiling panels", light_ids="A B")
        mark = self.rows["data/landmarks.csv"][0]
        self.rows["data/landmarks.csv"].append(dict(mark, landmark_id="east"))
        photos = self.rows["data/photo-points.csv"]
        photos.extend([dict(m, landmark_id="east", observation_id="east-"+m["view"],
                            px=310, x0=300, x1=330) for m in photos])
        for name, rows in self.rows.items():
            put(self.root/name, rows)
        helper["seal"](self.root)
        self.sources = [
            dict(light_id=lid, landmark_id=pid, state="on", state_basis="floor highlights",
                 orientation="down", extent="40 cm", confidence="likely")
            for lid, pid in zip("AB", ("corner", "east"))
        ]
        self.spec = dict(object_id="box-a", kind="fixture", count=2, count_basis="v1 and v2",
                         search="checked vendor index", profile="unavailable",
                         distribution="broad", basis="shadow edges, no nominal values")
        self.controls = [
            dict(light_id=lid, mode="individual", control=lid, objects=lid+" main + spill",
                 settings="Area 4 W", basis="fixed exposure", validation="v3 wall gradient")
            for lid in "AB"
        ]

    def check(self, stage="rig"):
        for name, rows in zip(LIGHTING, [self.sources, [self.spec], self.controls]):
            put(self.folder/name, rows)
        return helper["check"](self.root, stage=stage)["items"][0]["issues"]

    def test_legacy_console_and_create_once(self):
        self.assertEqual(self.check(), [])
        def run(*args):
            proc = subprocess.run([sys.executable, "-B", str(CHECK), "--root", str(self.root),
                                   "--json", *args], capture_output=True,
                                  env={**os.environ, "PYTHONIOENCODING": "cp1252"})
            return proc.returncode, json.loads(proc.stderr or proc.stdout)
        self.assertEqual(run("--init-lighting", str(self.folder))[0], 2)
        self.assertEqual(run("--stage", "rig")[0], 0)
        fresh = self.folder.parent/"別案"
        self.assertEqual(run("--init-lighting", str(fresh))[0], 0)
        rc, data = run("--next", "--lighting", str(fresh))
        self.assertEqual((rc, data["next"]), (1, "box-a"))

    def test_counts_and_seal(self):
        self.spec["count"] = 3
        self.assertIn("count", str(self.check()))
        self.spec["count"] = 2
        self.sources.pop()
        self.assertIn("B: missing physical source", self.check("blockout"))
        self.rows["inventory.csv"][0]["light_ids"] = "A"
        put(self.root/"inventory.csv", self.rows["inventory.csv"])
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            self.check()

    def test_sources_must_be_distinct(self):
        self.sources[1]["landmark_id"] = "corner"
        self.assertIn("distinct landmark", str(self.check("blockout")))
        self.sources[1]["light_id"] = "C"
        with self.assertRaisesRegex(ValueError, "unlisted"):
            self.check()
        with self.assertRaisesRegex(ValueError, "duplicate"):
            helper["light_owners"]({"a": {"light_ids": "A B"}, "b": {"light_ids": "B"}})

    def test_renaming_marks_does_not_add_a_fixture(self):
        photos = self.rows["data/photo-points.csv"]
        for m in photos[2:]:
            m.update(px="160.0", x0=140, x1=180)
        put(self.root/"data/photo-points.csv", photos)
        self.assertIn("identical photo evidence", str(self.check()))

    def test_one_group_cannot_support_two_view_detail(self):
        put(self.root/"data/photo-points.csv", self.rows["data/photo-points.csv"][:-1])
        self.assertFalse(self.check("blockout"))
        self.assertIn("B: insufficient working groups", str(self.check("detail")))
        self.assertIn("B: insufficient working groups", str(self.check("rig")))

    def test_profile_must_match_identified_variant(self):
        self.spec.update(profile="matched", source_id="S1")
        self.assertIn("identified variant", str(self.check()))
        self.rows["decisions.csv"][0].update(status="identified", identity_proof="model plate")
        put(self.root/"decisions.csv", self.rows["decisions.csv"])
        self.assertFalse(self.check())
        self.spec["source_id"] = "missing"
        self.assertIn("identified variant", str(self.check()))

    def test_missing_search_and_impossible_units(self):
        self.spec.update(search="", flux_lm="nan", cct_k="-3")
        errors = str(self.check("blockout"))
        for issue in ("search", "flux_lm", "cct_k"):
            self.assertIn(issue, errors)

    def test_daylight_does_not_need_product_photometry(self):
        self.spec = dict(object_id="box-a", kind="daylight", count=2, count_basis="two openings")
        self.assertFalse(self.check())

    def test_switches_and_helpers(self):
        self.sources[1]["state"] = "off"
        self.assertIn("off state", str(self.check()))
        self.controls[1].update(mode="off", settings="emission and helper disabled")
        self.assertFalse(self.check())
        self.controls.clear()
        self.assertFalse(self.check("detail"))
        self.assertIn("missing rig", str(self.check()))

    def test_individual_and_group_power(self):
        self.controls[1]["control"] = "A"
        self.assertIn("shared", str(self.check()))
        for item in self.controls:
            item["mode"] = "group"
        self.assertFalse(self.check())

    def test_missing_tables_leave_records_open(self):
        (self.folder/"specifications.csv").unlink()
        self.assertEqual(helper["check"](self.root)["blocked"], 1)
