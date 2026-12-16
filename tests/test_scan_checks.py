"""Independent photo checks and optional local scan references."""
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from skill_paths import SKILL_SCRIPTS
sys.path.insert(0, str(SKILL_SCRIPTS))

from inspection.review_parts import surface_candidates
from scans.mesh_scan_patch import triangulate
from scans.surface_placement import Hold
from scans.verify_placement import compare, verify


class ScanChecks(unittest.TestCase):
    def test_gap_and_layers(self):
        x, y = np.mgrid[:13, :13]
        p = np.column_stack((x.ravel(), y.ravel(), np.full(x.size, 5.)))
        p = p[p[:, 0] != 6]
        xyz, faces, rejected = triangulate(p, [0, 0, 1], 1.5, .1)
        self.assertGreater(rejected, 0)
        self.assertLessEqual(np.ptp(xyz[faces, 0], axis=1).max(), 1)
        self.assertEqual(set(map(tuple, xyz)), set(map(tuple, p)))
        with self.assertRaises(Hold):
            triangulate(np.vstack((p, p+[0,0,1.])), [0,0,1], 1.5, .1)

    def test_repeated_discrepancy(self):
        row = dict(group='left', view='A', iou=.8, boundary_p95_px=3, flags=[], render_px=600)
        side = dict(row, view='B', group='right')
        self.assertEqual(surface_candidates([row, side]), ['A','B'])
        for skip in [dict(flags=['clipped']),dict(group='left'),dict(group=None),
                     dict(render_px=0),dict(boundary_p95_px=.7),dict(iou=.998)]:
            self.assertFalse(surface_candidates([row, dict(side, **skip)]))

    def test_subpixel_flat_and_regression(self):
        rng = np.random.default_rng(11)
        a, b = rng.random((2, 32, 32))
        def run(x, y, shift=2):
            return compare([('A', np.array([0,0,1]), x, shift),
                            ('B', np.array([.6,0,.8]), y, shift)])['status']
        self.assertEqual(run(np.stack([a, a]), np.stack([b, a])), 'supported')
        self.assertEqual(run(np.stack([a, a]), np.stack([a, b])), 'hold')
        self.assertEqual(run(np.stack([a, a]), np.stack([b, a]), .1), 'hold')
        self.assertEqual(run(np.zeros((2,32,32)), np.stack([b, a])), 'hold')

    def test_photo_roles_and_reprojection(self):
        from test_local_relief import Relief
        f = Relief()
        f.setUp()
        self.addCleanup(f.doCleanups)
        cams = f.cams
        (f.root/'cams.json').write_text(json.dumps(cams))
        views = [dict(v, role='review') for v in f.spec['views'][:-1]]
        views.append(f.spec['views'][-1])
        spec = dict(cameras='cams.json', views=views)
        a = np.array([[-.4,-.3,-3],[.4,-.3,-3],[.4,.3,-3],[-.4,.3,-3]])
        part = dict(vertices=[0,1,2,3], normal=[0,0,1], radius=.1)
        report = dict(status='preview', source_views=['0'], before=a,
                      after=a+[0,0,.12], surfaces=[part], indices=part['vertices'])
        views[0]['photo']='source-must-not-open.png'
        self.assertEqual(verify(f.root, spec, report)['status'],'supported')
        report['surfaces'].append(part)
        for v in views:
            v['features']=[0]
        result = verify(f.root, spec, report)
        self.assertEqual(result['status'],'hold')
        self.assertEqual(result['surfaces'][0]['status'],'supported')
        cams['2']['role']='test'
        (f.root/'cams.json').write_text(json.dumps(cams))
        with self.assertRaises(ValueError):
            verify(f.root,spec,report)
        with self.assertRaises(ValueError):
            verify(f.root,spec,dict(report,source_views=[]))
        self.assertEqual(verify(f.root,spec,dict(status='hold',reason='gap'))['status'],'hold')

    @unittest.skipUnless(os.environ.get('BLENDER_BIN'), 'requires Blender')
    def test_obj_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            x,y = np.mgrid[-1:1:31j,-1:1:31j]
            np.savez(root/'points.npz',xyz=np.column_stack([x.ravel(),y.ravel(),np.ones(x.size)]))
            scripts = SKILL_SCRIPTS/'scans'
            subprocess.run([sys.executable,str(scripts/'mesh_scan_patch.py'),str(root/'points.npz'),
                            str(root/'mesh'),'--normal','0','0','1','--max-edge','.11',
                            '--max-jump','.01'],check=True,capture_output=True)
            src = str(root/'mesh'/'patch.obj')
            guide = dict(reference='patch',positions=[[.2,.3,.98]], region_verified=True,
                         features=[dict(vertices=[0],normal=[0,0,1])],
                         radius=.08, max_move=.04, tolerance=.003)
            path = root/'guide.json'
            path.write_text(json.dumps(guide))
            r = subprocess.run([os.environ['BLENDER_BIN'],'-b','--factory-startup','--python-exit-code','1',
                '--python-expr',f"import bpy; bpy.ops.wm.obj_import(filepath={src!r}, forward_axis='Y', up_axis='Z')",
                '-P',str(scripts/'blender_place_surface.py'),'--',str(path),str(root/'preview')],
                capture_output=True,text=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            result=json.loads((root/'preview'/'report.json').read_text())
            np.testing.assert_allclose(result['after'],[[.2,.3,1]],atol=1e-6)
