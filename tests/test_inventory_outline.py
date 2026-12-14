"""Exercise optional numeric display paths in sealed research registers."""
import csv
from pathlib import Path
import runpy
import tempfile
import unittest

from skill_paths import SKILL_SCRIPTS

helper = runpy.run_path(str(SKILL_SCRIPTS / "research" / "check_research.py"))


class InventoryOutlineTest(unittest.TestCase):
    def setUp(self):
        self.inv = {
            "desk": dict(outline="1"),
            "folder": dict(outline="1-10", parent_id="desk", relation="on"),
            "drawer": dict(outline="1-2", parent_id="desk", relation="part_of"),
            "key": dict(outline="1-2-1", parent_id="drawer", relation="inside"),
            "cabinet": dict(outline="2"),
        }

    def test_research_priority_remains_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "register"
            helper["init"](root)
            path = root / "inventory.csv"
            with path.open(encoding="utf-8-sig", newline="") as stream:
                header = next(csv.reader(stream))
            with path.open("a", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=header)
                for key, record in reversed(self.inv.items()):
                    writer.writerow(dict(record, object_id=key, name=key, area="office", variant="shape",
                                         research_required="product", priority="1" if key == "key" else "2"))
            helper["seal"](root)
            report = helper["check"](root)
            self.assertEqual([r["object_id"] for r in report["items"]],
                             ["desk", "drawer", "key", "folder", "cabinet"])
            self.assertEqual(report["next"], "key")
            self.assertEqual(report["items"][2]["parent_id"], "drawer")
            self.assertEqual(report["items"][2]["relation"], "inside")

    def test_invalid_links(self):
        for k, change in [
            ("desk", dict(parent_id="key")), ("drawer", dict(parent_id="drawer")),
            ("key", dict(parent_id="desk")), ("drawer", dict(relation="")),
            ("drawer", dict(outline="1-10")), ("key", dict(outline="1-9-2")),
            ("key", dict(outline="1-02-1")), ("key", dict(outline="")),
        ]:
            with self.subTest(k=k, change=change), self.assertRaises(ValueError):
                helper["outline_order"]({**self.inv, k: {**self.inv[k], **change}})

    def test_flat_register(self):
        self.assertEqual(helper["outline_order"]({"box": {}, "tray": {"outline": ""}}), {})
