"""Production camera budget, cache, and fixed-box rechecks."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from inspection import inspection_run as run
from inspection.repair_review import working_pair, measure


class InspectionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.photo = self.base/'photo.png'
        Image.new('RGB', (180, 140), 'green').save(self.photo)
        self.views = [dict(id=str(i), role="fit", camera=str(i), photo='photo.png', group=str(i%3))
                      for i in range(10)]
        self.file = self.base/'views.json'
        self.file.write_text(json.dumps(dict(views=self.views, parts={})))
        self.jobs, _ = run.prepare(self.file)
        self.rec = dict(size=[180,140], rect=None, camera_key=self.jobs['0']['camera_key'],
                        bucket='full', seconds=2, id='0', revision='a',
                        render=str(self.photo), sha256=run.digest(self.photo))

    def test_filter_before_open(self):
        self.views.extend([dict(id='a', role='unused'),dict(id='b', role='review'),
                           dict(id='c', role='fit', registration='visual_only')])
        self.file.write_text(json.dumps(dict(views=self.views, parts={})))
        self.assertEqual(len(run.prepare(self.file)[0]), 10)
        self.views[0].pop('camera')
        self.views[0].update(camera_bundle='reserved.json', photo='sealed-do-not-open.png')
        (self.base/'reserved.json').write_text('{"role":"test"}')
        self.file.write_text(json.dumps(dict(views=self.views, parts={})))
        with self.assertRaisesRegex(ValueError, 'reserved'):
            run.prepare(self.file)
        (self.base/'reserved.json').write_text('{"role":"fit","lens_terms":{"k1":0.1}}')
        with self.assertRaisesRegex(ValueError, 'pinhole'):
            run.prepare(self.file)

    def test_recheck_and_halo(self):
        view = dict(self.views[0], render='photo.png')
        pair = working_pair(self.base, view, None)
        box = [30,30,70,70]
        Image.open(self.photo).crop((20,20,80,80)).save(self.base/'crop.png')
        view.update(render='crop.png',render_crop=[20,20,80,80])
        sub = working_pair(self.base, view, None, box)
        self.assertEqual(pair[3], sub[3])
        self.assertEqual(measure(pair,box,view,{},self.base),measure(sub,box,view,{},self.base))
        for bad in [None,[20,20,80,80],[10,10,30,30]]:
            with self.assertRaises(ValueError):
                working_pair(self.base,view,None,bad)

    def test_old_new_and_absent_objects(self):
        a = dict(index=0, matrix=[1], boxes={'c':[1,2,3,4]})
        b = dict(index=0, matrix=[1], boxes={'d':[40,30,50,40]})
        result = run.projected_changes(['x'],[a],[b],['c','d'])
        self.assertEqual(run.combine(result['x'], [180,140]), [0,0,82,72])
        self.assertIsNone(run.combine([[1,1,175,130]], [180,140]))
        for bad in [dict(b,matrix=[2]),dict(b,boxes={})]:
            with self.assertRaises(ValueError):
                run.projected_changes(['x'],[a],[bad],['c','d'])

    def test_reuse(self):
        reuse = lambda j, r, rev: run.reusable(j,[r],rev)
        j = self.jobs['0']
        self.assertIsNotNone(reuse(j,self.rec,'a'))
        for rev in [None, 'b']:
            self.assertIsNone(reuse(j,self.rec,rev))
        for changes in [dict(rect=[0,0,30,30]),dict(camera_key='x'),dict(size=[50,50]),dict(sha256='x')]:
            self.assertIsNone(reuse(j,dict(self.rec,**changes),'a'))

    def test_cost_gate_and_incomplete_pair(self):
        from collections import defaultdict
        from unittest.mock import patch
        with patch.object(run, 'launch', return_value=[]) as start:
            args = (None, [self.photo]*2, self.base, dict(objects=['c']), self.jobs,
                    "test", None, [None]*2, defaultdict(list, {2:[4.]}), 3., {})
            self.assertIsNone(run.project_pair(*args))
            start.assert_not_called()
            with self.assertRaises(TimeoutError):
                run.project_pair(*args, force=True)
            self.assertEqual(start.call_count, 1)
            self.assertFalse((self.base/'projections').exists())
        result = run.schedule(self.jobs,[self.rec],{},None,'edit',100,1,0,None,spent_before=3)
        self.assertEqual(result["budget"],2.)
        self.assertFalse(result["jobs"])

    def test_projection_budget_keeps_one_draw(self):
        for boxes in [{}, {'3': [[50,50,60,60]]}]:
            def plan(seconds, spent=0.):
                return run.schedule(self.jobs,[dict(self.rec,seconds=1.25)],boxes,
                                    None,'edit',seconds,1.,0,None,spent_before=spent)
            tight = plan(50)
            self.assertEqual(len(tight['jobs']), 1)
            self.assertEqual(run.projection_cap(tight), 0.)
            roomy = run.projection_cap(plan(120))
            self.assertGreater(roomy, 0.)
            self.assertTrue(plan(120,roomy)['jobs'])

    def test_timeout_preserves_inexpensive_review(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        history = self.base/'history'
        args = SimpleNamespace(manifest=self.file, scene=self.photo, control=None,
                               remaining=58, reserve=0, assets=None, device="CPU", samples=1,
                               blender=sys.executable, history=history, event="edit", objects=None,
                               review=None, plan_only=False)
        with patch.object(run, 'launch', return_value=[]) as draw, patch('builtins.print'):
            run.run(args)
            # Seed timing history with a cheap local check and a costly full frame.
            path = next(history.glob('*/result.json'))
            data = json.loads(path.read_bytes())
            crop = dict(self.rec, bucket="medium", rect=[18,18,92,92], seconds=.25)
            run.write(path, dict(data, startup=1., new=[self.rec,crop]))
            args.objects, args.before, args.review = ['part'], self.photo, self.base/'review.json'
            box = [50,50,60,60]
            ref = run.working_reference(self.base,self.jobs['0']['view'],None)[2]
            run.write(args.review,dict(items=[dict(view='0',projection='p',box=box,reference=ref)]))
            draw.reset_mock()
            with patch.object(run, 'project_pair', side_effect=TimeoutError) as project:
                run.run(args)
            project.assert_called_once()
            draw.assert_called_once()
            plan = draw.call_args.args[3]
            self.assertEqual(plan['mode'], 'local')
            self.assertEqual(plan['jobs'][0]['rect'],crop['rect'])

    def test_modes(self):
        def plan(seconds, gap=0, event='edit', rec=None):
            return run.schedule(self.jobs,[self.rec] if rec is None else rec,
                                {'3':[[50,50,60,60]]},'1',event,seconds,1,gap,None)
        self.assertEqual(plan(0)['jobs'],[])
        self.assertEqual(len(plan(250,rec=[])['jobs']),3)
        p = plan(140)
        self.assertEqual(p['mode'],'local')
        self.assertEqual([i['view']['id'] for i in p['jobs']],["3","1"])
        self.assertIsNone(p['jobs'][1]['rect'])
        self.assertTrue(p['jobs'][0]['rect'])
        self.assertEqual(plan(140, gap=3)['mode'],'survey')
        self.assertEqual(plan(140, event='final')['mode'],'full')
        self.assertEqual(plan(900)['mode'],'full')

    def test_rotation(self):
        order = run.rotation(self.jobs,[self.rec],[])
        self.assertEqual(len(set(int(v)%3 for v in order[:3])),3)
        self.assertEqual(order[-1],'0')
        self.assertEqual(run.forecast([12,2,2]),2)

    def test_one_slot_surveys_do_not_starve(self):
        records = [self.rec]
        for _ in range(9):
            plan = run.schedule(self.jobs,records,{'3':[[50,50,60,60]]},'1','broad',30,1,0,None)
            self.assertEqual(len(plan["jobs"]),1)
            j = plan["jobs"][0]
            records.append(dict(self.rec,camera_key=j["camera_key"],id=j["view"]["id"]))
        self.assertEqual(len({r['id'] for r in records}),10)

    def test_spread(self):
        jobs = {str(i):dict(self.jobs["1"],camera_key=str(i)) for i in range(929)}
        plan = run.schedule(jobs,[],{},None,'broad',4000,1,0,None)
        self.assertEqual(len(plan["jobs"]),12)
        self.assertGreater(int(plan["jobs"][-1]["camera_key"]),800)

    def test_projection_changed(self):
        from inspection.repair_review import review
        view = dict(self.views[0],render='photo.png',projection='after')
        self.file.write_text(json.dumps(dict(parts={},views=[view])))
        pair = working_pair(self.base,view,None)
        path = self.base/'old.json'
        path.write_text(json.dumps(dict(items=[dict(view='0',projection='before',box=[30,30,70,70],
                                                    reference=pair[3])])))
        with self.assertRaisesRegex(ValueError,'evaluated camera'):
            review(self.file,self.base/'out',recheck=path)

    def test_limited_launch_retains_only_finished_rows(self):
        import time
        from unittest.mock import patch
        def late(*args, **kwargs):
            (self.base/'completed.jsonl').write_bytes(b'{"index":0}\n{"index"')
            raise run.subprocess.TimeoutExpired("test", .01)
        with patch.object(run.subprocess,"run",side_effect=late):
            out=run.launch("blender","scene",self.base,dict(until=time.monotonic()+5))
        self.assertEqual(out,[{"index":0}])
        self.assertTrue((self.base/'timeout.txt').is_file())

    def test_cold_final_and_missing_projection(self):
        self.assertEqual(len(run.schedule(self.jobs,[],{},None,'final',100,1,0,None)['jobs']),10)
        with self.assertRaises(TimeoutError):
            run.projected_changes(self.jobs,[],[],['x'])

    def test_shared_camera_age_and_projected_margin(self):
        jobs = {'a': self.jobs['0'], 'b': self.jobs['0']}
        self.assertEqual(run.rotation(jobs, [dict(self.rec,id='a')], []), ['b','a'])
        self.assertEqual(run.combine([[200,200,250,250]],[1800,1000],True), [120,120,330,330])


class BlenderInspectionTest(unittest.TestCase):
    def test_visible_content_and_render_overrides(self):
        import os
        import subprocess
        blender = os.environ.get("BLENDER_BIN")
        if not blender:
            self.skipTest("set BLENDER_BIN to check render fingerprints")
        probe = """
import bpy, sys
sys.path.insert(0, sys.argv[-1])
from inspection.blender_inspection import comparison_settings
scene = bpy.context.scene
baseline = comparison_settings(scene)
collection = bpy.data.collections.new("Detail")
scene.collection.children.link(collection)
bpy.context.view_layer.update()
assert comparison_settings(scene) == baseline
collection.hide_render = True
assert comparison_settings(scene) != baseline
collection.hide_render = False
scene.cycles.glossy_bounces += 1
assert comparison_settings(scene) != baseline
scene.cycles.glossy_bounces -= 1
assert comparison_settings(scene) == baseline
scene.frame_set(scene.frame_current + 1)
assert comparison_settings(scene) != baseline
"""
        subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                        "--python-expr", probe, "--", str(SKILL_SCRIPTS)], check=True, timeout=90)

    def test_exposure_change_rejects_comparison_but_retains_draw(self):
        import os
        import subprocess
        from inspection.repair_review import review
        blender = os.environ.get("BLENDER_BIN")
        if not blender:
            self.skipTest("set BLENDER_BIN to exercise the background worker")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            setup = """
import bpy, sys
bpy.context.scene.cycles.use_denoising = False
for exposure, path in enumerate(sys.argv[-2:]):
    bpy.context.scene.view_settings.exposure = exposure
    bpy.ops.wm.save_as_mainfile(filepath=path)
"""
            scenes = [root/"before.blend", root/"after.blend"]
            subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec",
                            "--python-exit-code", "1", "--python-expr", setup, "--", *scenes],
                           check=True, timeout=90, stdout=subprocess.PIPE)
            manifest = root/"views.json"
            Image.new("RGB", (192, 128), "green").save(root/"photo.png")
            view = dict(id="front", role="fit", camera="Camera", photo="photo.png")
            manifest.write_text(json.dumps(dict(parts={}, views=[view])), encoding="utf8")
            def inspect(scene, *extra):
                return subprocess.run([sys.executable, "-B", run.__file__, manifest, scene, root/"history",
                                       "--remaining", "90", "--reserve", "5", "--event", "final",
                                       "--blender", blender, "--samples", "1", *extra],
                                      capture_output=True, timeout=120)
            def project(tag, new=1, old=0):
                opts = ["--before", scenes[old], "--object", "Cube", "--plan-only"]
                result = inspect(scenes[new], *opts, *(["--assets", tag] if tag else []))
                self.assertEqual(result.returncode, 0, result.stderr)
                directory = sorted((root/'history').glob('*/regions.json'))[-1].parent
                summary = result.stdout.splitlines()[-1]
                data = json.loads((Path(directory)/'regions.json').read_bytes())
                self.assertIn("front", data["candidates"])
                return json.loads(summary)["projection_reused"]

            self.assertEqual(project("v1"), 0)
            self.assertEqual(project("v1", 0, 1), 2)
            next((root/"history/projections").glob("*.json")).write_text("damaged")
            self.assertEqual(project("v1"), 1)
            self.assertEqual(project("v2"), 0)
            self.assertEqual(project(None), 0)
            first = inspect(scenes[0])
            self.assertEqual(first.returncode, 0, first.stderr)
            working = next((root/"history").glob("*/working.json"))
            review(working, root/"screen", limit=1, track="start")
            import time
            jobs, _ = run.prepare(manifest)
            crop = dict(jobs["front"], rect=[0, 24, 80, 128])
            plan = dict(device="CPU", samples=1, alignment=None, jobs=[crop], until=time.monotonic()+80)
            completed = run.launch(blender, scenes[0], root/"crop", plan)
            self.assertEqual(len(completed), 1)
            with Image.open(root/"crop/00000.png") as image:
                self.assertEqual(image.size, (80, 104))
            second = inspect(scenes[1], "--review", root/"screen/review.json")
            self.assertNotEqual(second.returncode, 0, second.stderr)
            results = sorted((root/"history").glob("*/result.json"))
            self.assertEqual(len(results), 2, second.stderr)
            status = json.loads(results[-1].read_bytes())
            self.assertEqual((status["whole"], status["unmatched"]), (1, 1))
            self.assertIn("render settings changed", status["recheck_error"])
            self.assertTrue(Path(status["new"][0]["render"]).is_file())
            after = review(results[-1].parent/"working.json", root/"changed", track="next")
            self.assertEqual(after["checkpoint"]["skipped"], {"front": "projection_or_settings_changed"})
            self.assertFalse(after["rechecked"])
            again = inspect(scenes[1])
            self.assertEqual(again.returncode, 0, again.stderr)
            same = sorted((root/"history").glob("*/working.json"))[-1]
            matched = review(same, root/"same", track="next")
            self.assertEqual(matched["checkpoint"]["paired"], ["front"])
            self.assertAlmostEqual(matched["rechecked"][0]["change"]["ssim"], 0., places=3)
