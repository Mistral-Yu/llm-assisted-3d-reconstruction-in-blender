"""Rectified multi-view relief, seam constraints and rejection behaviour."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image
from skill_paths import SKILL_SCRIPTS
sys.path.insert(0, str(SKILL_SCRIPTS))

from scans.local_relief import (WeakEvidence, frame, geometry_check, improves, point_check, profile,
                                propose, scan_section, shade, surface)
from scans.relief_stereo import select


class Relief(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spec = dict(origin=[-.6, -.4, -3], u=[1.2, 0, 0], v=[0, .8, 0],
                         limit=.21, resolution=90, planes=43, cameras='cam.json', views=[])
        self.cams = {}
        # Texture on a known plane 0.12 in front of the modelling quad.
        y, x = np.mgrid[:200, :240] + .5
        for i, dx in enumerate([0., -.57, .64, -.27]):
            name = str(i)
            pose = np.eye(4)
            pose[0, 3] = -dx
            role = 'review' if i == 3 else 'fit'
            self.cams[name] = dict(role=role, size=[240, 200], world_to_camera=pose.tolist(),
                                   projection=[[1.8, 0, 0, 0], [0, 2.16, 0, 0],
                                               [0, 0, -1, -1], [0, 0, -1, 0]])
            a = dx + (x-120)*2.88/216
            b = (100-y)*2.88/216
            image = 128 + 43*np.sin(42*a+27*b)+39*np.cos(53*a-31*b)+26*np.cos(89*a+55*b)
            Image.fromarray(image.astype('uint8')).save(self.root/(name+'.png'))
            self.spec['views'].append(dict(camera=name, registration='verified',
                                           role=role, visible=True, photo=name+'.png'))
        self.spec['views'].append(dict(camera='reserved', role='test', registration='verified',
                                       visible=True, photo='must-not-be-read.png'))

    def test_recovered_height_and_no_shading(self):
        report = {}
        data = propose(self.root, self.spec, self.cams, report)
        self.assertNotIn('shading', data)
        self.assertNotIn('reserved', report['crops'])
        self.assertEqual('stereo', report['selected'])
        self.assertAlmostEqual(np.median(data['stereo'][12:-12, 12:-12]), .12, delta=.012)
        np.testing.assert_array_equal(data['vertices'][[0,-1]], data['original'][[0,-1]])
        np.testing.assert_array_equal(data['vertices'][:,[0,-1]], data['original'][:,[0,-1]])

    @unittest.skipUnless(os.environ.get('BLENDER_BIN'), 'set BLENDER_BIN for relief replay')
    def test_blender_replay(self):
        # Blender's default cube, front face. Check a welded copy after reopening.
        trial = self.root / 'trial'
        trial.mkdir()
        (trial/'report.json').write_text('{"status":"preview"}')
        x, y = np.meshgrid(np.linspace(-1, 1, 11), np.linspace(-1, 1, 9))
        base = np.stack([x, y, np.ones_like(x)], axis=-1)
        fit = base.copy()
        fit[4, 5, 2] += .07
        np.savez(trial/'patch.npz', original=base, vertices=fit)
        create = self.root / 'create.py'
        create.write_text("""import bpy, sys
obj = bpy.data.objects['Cube']
mesh = obj.data
while mesh.uv_layers:
    mesh.uv_layers.remove(mesh.uv_layers[0])
index = next(f.index for f in mesh.polygons if f.normal.z > .99)
sys.argv.append(str(index))
""")
        check = self.root / 'check.py'
        check.write_text("""import bpy, bmesh
obj = bpy.data.objects['Cube']
bm = bmesh.new()
bm.from_mesh(obj.data)
assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
assert len(bm.faces) == 85
key = obj.data.shape_keys.key_blocks['Local relief']
assert key.value == 0
assert abs(max(p.co.z for p in key.data)-1.07)<1e-5
""")
        path = self.root / 'out.blend'
        command = [os.environ['BLENDER_BIN'], '-b', '--factory-startup', '--python-exit-code', '1']
        helper = SKILL_SCRIPTS/'scans'/'blender_relief.py'
        # Set argv and call main in one interpreter so the dynamic face ID is retained.
        with create.open('a') as script:
            script.write("import runpy\nrunpy.run_path(sys.argv.pop(-2), run_name='__main__')\n")
        for args in [['-P', str(create), '--', str(trial), str(path), 'Cube', str(helper)],
                     [str(path), '-P', str(check)]]:
            run = subprocess.run(command+args, capture_output=True, timeout=90)
            self.assertEqual(run.returncode, 0, (run.stdout+run.stderr)[-1600:])

    def test_hold_without_footprint(self):
        for i in range(4):
            Image.new('L', (240, 200), 128).save(self.root/f'{i}.png')
        (self.root/'cam.json').write_text(json.dumps(self.cams))
        spec = self.root/'spec.json'
        spec.write_text(json.dumps(self.spec))
        dest = self.root/'result'
        subprocess.run([sys.executable, str(SKILL_SCRIPTS/'scans/local_relief.py'),
                        str(spec), str(dest)], check=True, capture_output=True)
        self.assertEqual('hold', json.loads((dest/'report.json').read_text())['status'])
        self.assertFalse((dest/'patch.npz').exists())

    def test_bad_camera_or_group(self):
        chart = frame(self.spec)
        self.cams['2']['role'] = 'test'
        with self.assertRaises(ValueError):
            select(self.spec, self.cams, chart)
        self.cams['2']['role'] = 'fit'
        self.spec['views'][3]['group'] = '0'
        with self.assertRaises(ValueError):
            select(self.spec, self.cams, chart)
        self.spec['views'][3]['group'] = '3'
        self.cams['1']['world_to_camera'] = self.cams['0']['world_to_camera']
        with self.assertRaises(WeakEvidence):
            select(self.spec, self.cams, chart)

    def test_seams_and_missing(self):
        a = np.ones((36, 36))
        mask = a > 0
        mask[15:19, 16] = False
        h = surface(a, mask, (.01,.01))
        self.assertEqual(0, abs(h[~mask]).max())
        self.assertLessEqual(abs(np.diff(h)).max(), .015001)
        self.assertFalse(improves({'a':.15}, {'a':.02}))
        self.assertFalse(improves({'a':.8, 'b':.4}, {'a':.6, 'b':.45}))

    def test_false_relief_is_rejected(self):
        a = np.zeros((64, 64))
        a[::4, ::4] = .1
        self.assertFalse(geometry_check(a, (.01, .01), 7)['usable'])
        a[:] = 0
        a[10:-10, 10:-10] = .01
        self.assertTrue(geometry_check(a, (.01, .01), 7)['usable'])

    def test_profile_and_scan(self):
        x,y = np.meshgrid(np.linspace(-.6,.6,32), np.linspace(-.4,.4,32))
        heights = .05*np.cos(y*12)
        points = np.column_stack((x.ravel(), y.ravel(), (heights-3).ravel()))
        chart = frame(self.spec)
        line = scan_section(points, chart, .21, heights.shape, 'u')
        np.testing.assert_allclose(line[1:-1], heights[1:-1,0], atol=.004)
        count, error = point_check(points, chart, .21, {'flat':0*heights, 'model':heights})
        self.assertGreater(count, 900)
        self.assertLess(error['model']['mean'], 1e-8)
        heights[:, 0] = .8
        model, section = profile(heights.T, heights.T != 0, 'v')
        np.testing.assert_allclose(model[0], heights[:, 1])
        np.testing.assert_allclose(section, heights[:, 1])

    def test_shading_is_bounded_and_requires_opt_in(self):
        y,x = np.mgrid[:48,:48]
        truth = .005*np.sin(x*.41)
        slope = np.diff(truth, axis=1, append=truth[:, -1:])/.01
        image = .5*(1-slope)/np.sqrt(2*(1+slope*slope))
        cfg = dict(light=[1,0,1], gain=.5, ambient=0, max_delta=.002)
        args = (truth*0, image, x>0, (.01,.01), cfg)
        with self.assertRaises(ValueError):
            shade(*args)
        cfg['matte_confirmed'] = True
        fitted = shade(*args)
        self.assertLessEqual(abs(fitted).max(), .002)
        self.assertLess(np.mean(abs(fitted-truth)), np.mean(abs(truth)))


if __name__ == '__main__':
    unittest.main()
