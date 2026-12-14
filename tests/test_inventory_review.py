"""End-to-end checks for the optional photographic inventory review."""
import csv
import os
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from skill_paths import SKILL_SCRIPTS
from test_check_research import seed, write


class InventoryReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base/"register"
        self.run_tool("check_research", "--init", self.root)
        self.data = seed()
        for name, rows in self.data.items():
            write(self.root, name, rows)
        self.run_tool("check_research", "--root", self.root, "--seal")
        self.observation = dict(view="v1", box=[100, 70, 230, 310], label="box", id="box-a")

    def run_tool(self, script, *args, code=0):
        result = subprocess.run([sys.executable, "-B", str(SKILL_SCRIPTS / "research" / (script + ".py")), *args],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def review(self, name, sweep, *args, code=0):
        out = self.base/name
        items = self.base/"leads.json"
        items.write_text(json.dumps(sweep), encoding="utf-8")
        self.run_tool("inventory_review", "--root", self.root, "--out", out, "audit", items, *args, code=code)
        if code != 2:
            return json.loads((out/"report.json").read_text(encoding="utf-8"))

    def scene(self, names, mapping):
        paths = self.base/"scene.json", self.base/"mapping.json"
        for p, data in zip(paths, [names, mapping]):
            p.write_text(json.dumps(data), encoding="utf-8")
        return "--scene", paths[0], "--parts", paths[1]

    def test_audit_both_directions_and_unregistered_lead(self):
        scene = self.scene(["Box", "Loose"], {"box-a": ["Box", "Lid"], "absent": ["Loose"]})
        report = self.review("out", [self.observation, dict(view="v2", label="cup", box=[1,2,8,9])],
                             *scene, code=1)
        self.assertEqual(report["scene"]["missing_names"], {"box-a":["Lid"]})
        self.assertEqual(report["scene"]["unassigned"], ["Loose"])
        self.assertEqual(report["scene"]["missing_targets"], ["box-a"])
        self.assertEqual(report["linked_targets"], 0)
        self.assertEqual(report["unmatched"][0]["label"], "cup")
        self.assertIn("青い箱", (self.base/"out/inventory.md").read_text(encoding="utf-8"))
        self.assertIn("cup", (self.base/"out/unmatched.csv").read_text(encoding="utf-8-sig"))

    def test_supported_mapping_and_incomplete_input(self):
        scene = self.scene(["Box"], {"parts":{"box-a":{"index":1,"objects":["Box"]}}})
        report = self.review("out", [self.observation], *scene)
        self.assertEqual(report["linked_targets"], 1)
        self.assertEqual(report["multiple_groups"], 1)
        self.assertIsNone(self.review("before", [self.observation])["linked_targets"])
        self.review("partial", [], *scene, code=1)
        self.review("bad", [self.observation], *scene[:2], code=2)
        self.review("bad2", [dict(self.observation, box=[0,0,721,480])], code=2)
        self.review("bad3", [self.observation], *self.scene(["Box"], {"a":["Box"],"b":["Box"]}), code=2)

    def test_seal_and_revisions(self):
        self.review("self", [self.observation], "--previous", self.root, code=2)
        old = self.base/"previous"
        self.run_tool("check_research", "--init", old)
        write(old, "inventory.csv", self.data["inventory.csv"] + [dict(self.data["inventory.csv"][0],object_id="copy")])
        self.run_tool("check_research", "--root", old, "--seal")
        self.review("missing", [self.observation], "--previous", old, code=2)
        merges = self.base/"merges.json"
        merges.write_text(json.dumps({"copy":dict(into="box-a", reason="same tear")}), encoding="utf-8")
        report = self.review("ok", [self.observation], "--previous", old, "--merges", merges)
        self.assertIn("copy", report["revision"]["merged"])
        with (self.root/"inventory.csv").open("a") as f:
            f.write("\n")
        self.review("changed", [self.observation], code=2)

    def test_working_tiles_and_reserved_sources(self):
        Image.new("RGB",(720,480)).save(self.base/"1.jpg")
        args = ["inventory_review","--root", self.root, "--out"]
        self.run_tool(*args, self.base/"tiles", "tiles", "v1", self.base, "--size","256")
        boxes = json.loads((self.base/"tiles/tiles.json").read_text())["boxes"]
        canvas = Image.new("L",(720,480))
        for b in boxes.values():
            canvas.paste(255,tuple(b))
        self.assertEqual(canvas.getextrema(), (255,255))
        for k, source in enumerate(["./1.jpg", "1.JPG"]):
            cams = self.data["data/cameras.csv"]
            write(self.root,"data/cameras.csv",cams+[dict(cams[0],view="hold",source=source,role="test",group="test")])
            self.run_tool(*args, self.base/"blocked", "tiles", "v1", self.base, code=2)
            self.review("bad", [self.observation], code=2)
        self.assertFalse((self.base/"blocked").exists())

    def test_no_false_green_on_null_json_or_unchecked_view(self):
        self.review("null", [self.observation], *self.scene(None, None), code=2)
        report = self.review("subset", dict(checked_views=["v1"], leads=[self.observation]), code=1)
        self.assertEqual(report["unchecked_views"], ["v2"])
        self.review("all", dict(checked_views=["v1","v2"], leads=[self.observation]))
        cams = self.data["data/cameras.csv"]
        write(self.root,"data/cameras.csv",[cams[0],dict(cams[1],source="./1.jpg")])
        self.review("alias", [self.observation], code=2)

    def test_exclusion_and_distinct_children(self):
        parent = dict(self.data["inventory.csv"][0], kind="item", exclude_reason="", outline="1", parent_id="", relation="")
        child = dict(parent, object_id="b", name="cup", parent_id="box-a", relation="on", outline="1-1")
        for i, why in enumerate(["TBD", "outside requested area"]):
            self.root = self.base/("reg"+str(i))
            self.run_tool("check_research", "--init", self.root)
            with (self.root/"inventory.csv").open("w", encoding="utf-8", newline="") as f:
                w=csv.DictWriter(f, fieldnames=list(parent))
                w.writeheader()
                w.writerows([parent,dict(child, exclude_reason=why)])
            write(self.root, "data/cameras.csv", self.data["data/cameras.csv"])
            self.run_tool("check_research","--root", self.root, "--seal")
            result = self.review("check"+str(i), [self.observation,dict(self.observation,id="b")], code=2 if not i else 1)
        self.assertEqual(result["targets"], 1)
        self.assertEqual(result["counts"], {"item":2})
        self.assertEqual(len(result["possible_duplicates"]), 1)

    @unittest.skipUnless(os.environ.get("BLENDER_BIN"), "set BLENDER_BIN for scene export")
    def test_scene_assembly_empty_and_unmapped_geometry(self):
        out = self.base/"export"
        setup = self.base/"setup.py"
        setup.write_text("""import bpy
for name in ('assembly','marker'):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
bpy.data.objects['Cube'].parent = bpy.data.objects['assembly']
bpy.data.objects['assembly']['inventory_id'] = 'box-a'
""", encoding="utf-8")
        subprocess.run([os.environ["BLENDER_BIN"], "--background", "--factory-startup", "--disable-autoexec",
                        "--python-exit-code", "2", "--python", str(setup), "--python",
                        str(SKILL_SCRIPTS / "research" / "blender_inventory.py"), "--", str(out)],
                       check=True, capture_output=True)
        report = self.review("reopened", [self.observation], "--scene", out/"scene.json",
                             "--parts", out/"mapping.json", code=1)
        self.assertEqual(report["linked_targets"], 1)
        self.assertEqual(report["scene"]["unassigned"], ["Cube","Light"])
        self.assertTrue((self.base/"reopened/report.md").is_file())

    def test_sightings_without_marks_use_each_camera(self):
        write(self.root, "data/photo-points.csv", [])
        result = self.review("two", [self.observation,dict(self.observation,view="v2")])
        self.assertEqual(result["multiple_groups"], 1)
        result = self.review("one", [self.observation])
        self.assertEqual(result["rows"][0]["groups"], 1)

    def test_draft_is_additive_and_rounds_count_only_once(self):
        orig = self.root
        before = (orig/"inventory.csv").read_bytes()
        addition = dict(self.data["inventory.csv"][0], object_id="cup", kind="item", name="Cup")
        candidate = self.base/"add.json"
        candidate.write_text(json.dumps([dict(view="v1", box=[10,10,50,50], item=addition)]))
        self.root = self.base/"next"
        self.run_tool("inventory_review","--root",orig,"--out",self.root,"draft",candidate)
        self.assertEqual((orig/"inventory.csv").read_bytes(), before)
        self.assertFalse((self.root/"inventory.sha256").exists())
        self.run_tool("check_research","--root",self.root,"--seal")
        self.run_tool("inventory_review","--root",self.root,"--out",self.base/"dup","draft",candidate,code=2)
        def batch(view, stage, x, leads):
            return dict(stage=stage, checked=[dict(view=view,box=[x,0,x+200,200])], leads=leads)
        cup = dict(view="v1", box=[10,10,50,50], label="blue cup", id="cup")
        rounds = [batch("layout","test",0,[])]  # intentionally unknown camera
        data = dict(checked_views=["v1","v2"], rounds=rounds, open_areas=[])
        self.review("bad", data, "--previous", orig, code=2)
        rounds[:] = [batch("v1","layout",0,[cup]),batch("v2","geometry",0,[dict(cup,view="v2")]),
                     batch("v1","lighting",300,[])]
        result = self.review("ok", data, "--previous", orig)
        self.assertEqual(result["revision"]["changed"], [])
        self.assertEqual([x["new_ids"] for x in result["discovery"]["rounds"]], [["cup"],[],[]])
        self.assertEqual(result["discovery"]["cadence"], "consider_spacing")
        self.assertEqual(result["discovery"]["rounds"][0]["confirmed_discoveries"], [])
        cup["origin"] = "split"
        self.assertEqual(self.review("split",data,"--previous",orig)["discovery"]["rounds"][0]["confirmed_discoveries"], [])
        cup["origin"] = "discovery"
        self.assertEqual(self.review("find",data,"--previous",orig)["discovery"]["rounds"][0]["confirmed_discoveries"], ["cup"])
        data["open_areas"] = ["unseen shelf"]
        self.assertEqual(self.review("gap",data,"--previous",orig,code=1)["discovery"]["cadence"],"continue")
        rounds[-1]["leads"].append(cup)
        self.review("outside",data,"--previous",orig,code=2)

    def plan(self, views, dest, reviewed=None, code=0, limit=4):
        request = self.base/"plan-input.json"
        request.write_text(json.dumps(dict(views=views, reviewed=reviewed or [])))
        self.run_tool("discover_items", request, self.base, "--root", self.root, "--out", self.base/dest,
                      "--size","180","--limit",str(limit),code=code)
        if code != 2:
            return json.loads((self.base/dest/"plan.json").read_text())["crops"]

    def test_blind_crops_alignment_exclusions_and_control(self):
        cg = Image.new("RGB",(720,480),(110,110,110))
        cg.save(self.base/"cg.png")
        cg.paste((255,255,255), (518,311,668,458))
        cg.save(self.base/"1.jpg",quality=98)
        spec = dict(view="v1", render="cg.png", registration="verified")
        crops = self.plan([spec],"p1")
        self.assertEqual(len(crops),4)
        self.assertLessEqual(crops[0]["box"][0], 590)
        self.assertGreater(crops[0]["box"][2], 518)
        self.assertGreater(crops[0]["box"][3], 310)
        self.assertIn("control", [r["cue"] for r in crops])
        self.assertEqual(len(list((self.base/"p1/photos").iterdir())),4)
        self.plan([dict(spec,registration="visual_only")],"unverified",code=2)
        Image.new("L",(720,480),255).save(self.base/"mask.png")
        self.assertEqual(self.plan([dict(spec,exclude="mask.png")],"masked",code=1),[])
        self.plan([dict(view="v3")],"unknown",code=2)
        Image.new("RGB",(400,400)).save(self.base/"cg.png")
        self.plan([spec],"aspect",code=2)

    def test_photo_only_rotates_views_and_avoids_repeat(self):
        for i in [1,2]:
            Image.new("RGB",(720,480)).save(self.base/f"{i}.jpg")
        views = [dict(view="v1"),dict(view="v2")]
        first = self.plan(views,"p1",limit=1)
        self.assertEqual(self.plan(views,"p2",first,limit=1)[0]["view"],"v2")
        second = self.plan(views[:1],"p3",first,limit=1)
        self.assertNotEqual(first[0]["box"],second[0]["box"])
        self.plan(views,"bad",[dict(view="hold",box=[1,2,3,4])],code=2)

    def test_partially_checked_views_and_nested_crops(self):
        old = self.base/"previous"
        self.run_tool("check_research", "--init", old)
        write(old,"inventory.csv", self.data["inventory.csv"])
        self.run_tool("check_research","--root",old,"--seal")
        rounds = [dict(stage="detail",checked=[dict(view="v1",box=b)],leads=[]) for b in
                  [[0,0,720,480],[0,0,200,200],[1,1,201,201]]]
        rounds[0]["leads"] = [self.observation]
        data = dict(checked_views=["v2"], open_areas=[], rounds=rounds)
        result = self.review("partial",data,"--previous",old,code=1)
        self.assertEqual(result["unchecked_views"],["v1"])
        data["checked_views"].append("v1")
        result = self.review("full",data,"--previous",old)
        self.assertEqual([b["fresh_regions"] for b in result["discovery"]["rounds"]],[1,0,0])
        self.assertEqual(result["discovery"]["cadence"],"continue")

    def test_fit_alias_crops_and_reserved_render(self):
        cams = self.data["data/cameras.csv"]
        write(self.root,"data/cameras.csv",[cams[0],dict(cams[0],view="alias",source="./1.jpg"),
                                             dict(cams[1],role="test")])
        for i in (1,2):
            Image.new("RGB",(720,480)).save(self.base/f"{i}.jpg")
        review = [dict(view="v1",box=[0,0,720,480])]
        self.plan([dict(view="alias")],"empty",review,code=1)
        self.plan([dict(view="v1",render="2.jpg",registration="verified")],"bad",code=2)
        self.plan([dict(view="v1",role="test")],"wrong",code=2)

    def test_mixed_photo_and_render_control(self):
        a = Image.new("RGB", (720,480), "white")
        a.save(self.base/"cg.png")
        a.paste((0,0,0), (0,0,360,480))
        for i in [1,2]:
            a.save(self.base/f"{i}.jpg")
        # Equal prior counts, control next. Do not compare raw Sobel and residual units.
        reviewed = [dict(view=v, box=[0,0,20,20]) for v in ("v1","v2")]
        views = [dict(view="v1"),dict(view="v2",registration="verified",render="cg.png")]
        control = self.plan(views,"mixed",reviewed,limit=1)[0]
        self.assertEqual(control["view"], "v2")
        self.assertEqual(control["cue"], "control")
        self.assertLess(control["residual"], .01)
