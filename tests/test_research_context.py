"""Exercise the installed-form CLI in isolated, synthetic reconstruction projects."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
from skill_paths import SKILL_SCRIPTS
from test_check_research import seed, write

CLI = SKILL_SCRIPTS / "research" / "research_context.py"


class ContextTest(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name).resolve()
        self.project = self.root/"試作"
        self.project.mkdir()
        self.register = self.project/"research/register"
        self.data = seed()
        self.show = ["--item", "box-a", "--task", "revise"]

    def cli(self, *args, code=0):
        c = subprocess.run([sys.executable, "-B", str(CLI), "--project", str(self.project), *args],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(c.returncode, code, (c.stdout[:400], c.stderr[:400]))
        self.assertNotIn("Traceback", c.stderr)
        return json.loads(c.stdout) if c.stdout else None

    def setup_project(self, extended=False):
        self.cli("init")
        for name, rows in self.data.items():
            if extended and name == "inventory.csv":
                with (self.register/name).open("w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=list(rows[0]))
                    w.writeheader()
                    w.writerows(rows)
            else:
                write(self.register, name, rows)
        subprocess.run([sys.executable, "-B", str(SKILL_SCRIPTS / "research" / "check_research.py"), "--root",
                        str(self.register), "--seal"], check=True, capture_output=True)

    def entry(self, code=0):
        self.cli(*self.show, "--out", "trial", code=code)
        e = json.loads((self.project/"trial/entry.json").read_text(encoding="utf-8"))
        return dict(e, before="missing cutout", change="cut front", model_version="candidate-v2",
                    reason="visible notch", result="matched two views", remaining="back hidden",
                    decision="accepted", observation_ids=["obs-1","obs-2"], source_ids=["S1"])

    def record(self, e, code=0):
        dest = self.project/"review.json"
        dest.write_text(json.dumps(e), encoding="utf-8")
        self.cli("record", "--entry", str(dest), code=code)

    def test_scoped_history_round_trip(self):
        self.setup_project()
        probe = dict(cause="illumination", region="left", setup="rig1-cam1", light_id="lamp")
        path = self.project/"scope.json"
        path.write_text(json.dumps(probe))
        args = self.show + ["--probe", str(path)]
        entry = self.entry()
        self.cli(*args, "--out", "scoped")
        scoped = json.loads((self.project/"scoped/entry.json").read_bytes())
        self.assertEqual(scoped["probe"], probe)
        row = dict(entry, probe=probe, context_hash=scoped["context_hash"], decision="rejected")
        self.record(dict(row, probe=dict(probe, setup="another")), code=2)
        self.record(row)
        for i in range(4):
            cur = self.cli(*self.show)
            self.record(dict(entry, model_version=f"v{i}", context_hash=cur["context_hash"]))
        check = self.cli(*args)
        self.assertEqual(check["matching_outcomes"]["rejected"]["model_version"], "candidate-v2")
        self.assertNotIn("matching_outcomes", self.cli(*self.show))
        for field in probe:
            path.write_text(json.dumps(dict(probe, **{field:"other"})))
            self.assertFalse(self.cli(*args)["matching_outcomes"])
        path.write_text("{}")
        self.cli(*args, code=2)

    def test_init_preserves_existing_instructions_and_notes(self):
        for name in ["AGENTS.override.md", "progress/current.md", "research/README.md"]:
            path = self.project/name
            path.parent.mkdir(exist_ok=True)
            path.write_text("mine", encoding="utf-8")
        self.assertEqual(self.cli("init")["instructions"], "preserved")
        self.assertFalse((self.project/"AGENTS.md").exists())
        self.assertEqual(self.cli("init")["created"], [])
        for name in ["AGENTS.override.md", "progress/current.md", "research/README.md"]:
            self.assertEqual((self.project/name).read_text(encoding="utf-8"), "mine")

    def test_index_and_fresh_context(self):
        self.setup_project()
        guide = (self.project / "AGENTS.md").read_text(encoding="utf-8")
        command = CLI.relative_to(SKILL_SCRIPTS.parent).as_posix()
        self.assertIn(f'python -B "$SKILL_DIR/{command}" --item ID --task STAGE', guide)
        self.assertEqual(self.cli("index")["blocked"], 0)
        self.data["decisions.csv"][0]["conflict"] = "side mismatch"
        write(self.register, "decisions.csv", self.data["decisions.csv"])
        self.assertFalse(self.cli(*self.show, code=1)["check"]["ready"])
        self.assertEqual(self.cli("index")["blocked"], 1)
        path = self.project/"research/index.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["custom"] = True
        path.write_text(json.dumps(data), encoding="utf-8")
        self.cli("index", code=2)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), data)

    def test_hierarchy_and_variant_links(self):
        rows = self.data["inventory.csv"]
        rows[0].update(outline="1-1", parent_id="desk", relation="on", related_ids="box-b")
        rows.extend([dict(rows[0], object_id="desk", outline="1", parent_id="", relation="", related_ids=""),
                     dict(rows[0], object_id="box-b", outline="2", parent_id="", relation="", related_ids="box-a")])
        self.setup_project(True)
        self.assertEqual(set(self.cli(*self.show)["linked"]), {"desk","box-b"})
        self.cli("index")
        idx = json.loads((self.project/"research/index.json").read_text(encoding="utf-8"))
        self.assertEqual(idx["items"]["desk"]["children"], ["box-a"])

    def test_reserved_mixed_measurement(self):
        self.data["data/cameras.csv"].append(dict(self.data["data/cameras.csv"][0], view="secret",
                                                role="heldout", source="secret.png", group="reserved"))
        self.data["data/photo-points.csv"].append(dict(self.data["data/photo-points.csv"][0],
            observation_id="secret-pt", view="secret", role="heldout", source="secret.png", group="reserved"))
        self.data["data/landmarks.csv"][0].update(method="T", x_m=2, y_m=3, z_m=4,
            max_error_px=1, best_acute_angle_deg=40, rms_if_2px_mm=2)
        self.setup_project()
        result = self.cli(*self.show, code=1)
        self.assertNotIn("secret", json.dumps(result))
        self.assertFalse(result["landmarks"])
        self.assertEqual(self.cli("index")["blocked"], 1)

    def test_history_and_duplicate(self):
        self.setup_project()
        e = self.entry()
        for patch in [dict(source_ids=[]), dict(observation_ids=["obs-1"]), dict(source_ids=["bogus"]), dict(observation_ids=["bogus"]), dict(observation_ids=[]),
                      dict(decision="hold"), dict(reason=""), dict(decision="ok"), dict(task="rig"), dict(object_id="unknown")]:
            self.record(dict(e, **patch), 2)
        self.record(e)
        self.record(e, 2)
        result = self.cli(*self.show)
        self.assertEqual(result["history_count"], 1)
        self.assertEqual(result["recent_trials"][0]["result"], "matched two views")

    def test_hold_and_rejected_log(self):
        self.data["decisions.csv"][0]["status"] = "revisit"
        self.setup_project()
        e = self.entry(code=1)
        self.record(e, 2)
        self.record(dict(e, decision="hold"))
        self.assertEqual(self.cli(*self.show, code=1)["recent_trials"][-1]["decision"], "hold")

    def test_reject_stale_evidence(self):
        self.setup_project()
        e = self.entry()
        self.data["sources.csv"][0]["locator"] = "Appendix 3"
        write(self.register, "sources.csv", self.data["sources.csv"])
        self.record(dict(e, decision="rejected"), 2)

    def test_photo_crops_and_output_guard(self):
        self.setup_project()
        for i in [1, 2]:
            Image.new("RGB", (720,480), "green").save(self.root/f"{i}.jpg")
        args = [*self.show, "--photos", str(self.root), "--out", "trial"]
        self.cli(*args)
        with Image.open(self.project/"trial/crops.png") as im:
            self.assertGreater(im.width, 0)
        self.cli(*args, code=2)
        Image.new("RGB", (72,48)).save(self.root/"2.jpg")
        self.cli(*args[:-1], "new", code=2)
        self.assertFalse((self.project/"new").exists())
        self.cli(*self.show, "--out", "../outside", code=2)

    def test_photo_traversal(self):
        for name in ["data/cameras.csv", "data/photo-points.csv"]:
            self.data[name][0]["source"] = "../1.jpg"
        self.setup_project()
        Image.new("RGB", (720,480)).save(self.root/"1.jpg")
        Image.new("RGB", (720,480)).save(self.project/"2.jpg")
        self.cli(*self.show, "--photos", str(self.project), "--out", "trial", code=2)

    def test_linked_paths(self):
        try:
            (self.project/"progress").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        self.cli("init", code=2)
        self.assertFalse((self.root/"current.md").exists())


    def test_hold_without_any_observation(self):
        self.data["data/photo-points.csv"] = []
        self.setup_project()
        self.cli(*self.show, "--photos", str(self.root), "--out", "zero", code=1)
        self.assertTrue((self.project/"zero/context.json").is_file())
        self.assertTrue((self.project/"zero/entry.json").is_file())
        self.assertFalse((self.project/"zero/crops.png").exists())

    def test_split_by_capture_or_file_alias(self):
        self.data["data/cameras.csv"].extend([
            dict(self.data["data/cameras.csv"][0], view="a", role="test", source="other.jpg"),
            dict(self.data["data/cameras.csv"][1], view="b", role="heldout", source="./2.JPG", group="new")])
        self.setup_project()
        result = self.cli(*self.show, code=1)
        self.assertEqual(result["observations"], {})
        self.assertFalse(result["check"]["ready"])
