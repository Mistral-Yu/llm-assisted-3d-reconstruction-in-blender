"""Local surface placement. Coordinates are in the working frame."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from skill_paths import SKILL_SCRIPTS
sys.path.insert(0, str(SKILL_SCRIPTS))
from scans.surface_placement import Hold, solve


def sheet(z=0., size=1., count=51):
    x, y = np.meshgrid(*[np.linspace(0, size, count)]*2)
    return np.column_stack([x.ravel(), y.ravel(), np.full(x.size, z)])


class Placement(unittest.TestCase):
    def setUp(self):
        self.spec = dict(region_verified=True, tolerance=.003, radius=.08, max_move=.045,
                         features=[dict(vertices=[0, 1, 2, 3])])
        self.panel = np.array([[0.,0,.02], [1,0,.02], [1,1,.02], [0,1,.02]])

    def test_joint_constraints(self):
        pts = np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[0,1,1]])
        start = pts + [.015,.02,.018]
        self.spec['features'] += [dict(vertices=[0,4,5,1]), dict(vertices=[0,3,6,4])]
        planes = np.vstack([np.roll(sheet(), i, axis=1) for i in range(3)])
        def nearby(q, n, radius, move):
            d = (planes-q[0]) @ n
            return planes[abs(d) <= move]
        after, records = solve(start, self.spec, nearby)
        self.assertEqual(len(records), 3)
        np.testing.assert_allclose(after[0], 0., atol=.001)
        np.testing.assert_allclose(after[1], [1.015,0,0], atol=.001)
        np.testing.assert_allclose(after[2], [1.015,1.02,0], atol=.001)

    def test_no_bridge_or_layer_switch(self):
        xyz = sheet()
        for cloud in (xyz[np.linalg.norm(xyz[:,:2]-.5,axis=1)>.18],
                      np.vstack([xyz,sheet(.018, count=25)]), xyz[:6], sheet(-.04)):
            with self.assertRaises(Hold):
                solve(self.panel, self.spec, lambda *_: cloud)
        self.spec['region_verified'] = False
        with self.assertRaises(Hold):
            solve(self.panel, self.spec, lambda *_: xyz)

    def test_stereo_export(self):
        from test_local_relief import Relief
        f = Relief()
        f.setUp()
        self.addCleanup(f.doCleanups)
        from scans.local_relief import propose
        report = {}
        out = propose(f.root, f.spec, f.cams, report, samples_only=True)
        self.assertAlmostEqual(np.median(out['xyz'][:,2]), -2.88, delta=.012)
        self.assertGreaterEqual(out['votes'].min(), 1)
        self.assertEqual(len(out['xyz']),report['reviewed_samples'])
        self.assertEqual(set(out['source_views']),set(report['crops']))
        self.assertNotIn('reserved', report['crops'])

    @unittest.skipUnless(os.getenv('BLENDER_BIN'), 'requires Blender')
    def test_existing_mesh_preview_and_veto(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runner = [os.environ['BLENDER_BIN'], '-b', '--factory-startup', '--python-exit-code', '1']
            script = SKILL_SCRIPTS/'scans'/'blender_place_surface.py'
            def run(*args):
                res = subprocess.run([*runner, *args], capture_output=True, text=True, timeout=45)
                self.assertEqual(res.returncode, 0, res.stdout+res.stderr)
            # Look up the top face to avoid version-dependent startup indices.
            run('--python-expr', "import bpy,json; o=bpy.data.objects['Cube']; "
                "f=next(p for p in o.data.polygons if p.normal.z > .99); "
                f"open({str(root/'ids.json')!r},'w').write(json.dumps(list(f.vertices)))")
            ids = json.loads((root/'ids.json').read_text())
            self.spec.update(object='Cube', cloud='points.npz', features=[dict(vertices=ids)])
            np.savez(root/'points.npz', xyz=sheet(1.018,2,101)-[1,1,0])
            path = root/'spec.json'
            path.write_text(json.dumps(self.spec))
            run('-P', str(script), '--', str(path), str(root/'out'))
            run(str(root/'out'/'placement.blend'), '--python-expr',
                "import bpy; keys=bpy.data.objects['Cube'].data.shape_keys.key_blocks; "
                f"assert all(abs(keys['Basis'].data[i].co.z-1)<1e-6 and "
                f"abs(keys['Surface placement'].data[i].co.z-1.018)<1e-5 for i in {ids})")
            np.savez(root/'check.npz', xyz=sheet(1,2,101)-[1,1,0])
            self.spec.update(check_points='check.npz')
            path.write_text(json.dumps(self.spec))
            run('-P', str(script), '--', str(path), str(root/'bad'))
            self.assertEqual(json.loads((root/'bad'/'report.json').read_text())['status'],'hold')
            self.assertFalse((root/'bad'/'placement.blend').exists())
