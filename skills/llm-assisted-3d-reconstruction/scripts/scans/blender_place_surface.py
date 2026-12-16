"""Place guide features or preview a mesh correction against a verified MVS region."""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scans.surface_placement import Hold, probes, solve, unit


def index_points(xyz):
    if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
        raise ValueError('Expected a finite working-frame XYZ crop')
    # Recenter before building the single-precision search structure.
    if not len(xyz):
        raise Hold('Empty point cloud')
    tree = KDTree(len(xyz))
    for i, p in enumerate(xyz-xyz[0]):
        tree.insert(p, i)
    tree.balance()
    return tree


def cloud_sampler(xyz):
    tree = index_points(xyz)

    def sample(probes, n, radius, move):
        ids = set()
        for p in probes:
            for _, i, _ in tree.find_range(p-xyz[0], float(np.hypot(radius, move))):
                if i in ids:
                    continue
                d = xyz[i]-p
                axial = d @ n
                if abs(axial) <= move and d @ d - axial**2 <= radius**2:
                    ids.add(i)
        return xyz[sorted(ids)]
    return sample


def mesh_sampler(obj, tolerance):
    mesh = obj.data
    mesh.calc_loop_triangles()
    verts = [obj.matrix_world @ v.co for v in mesh.vertices]
    tree = BVHTree.FromPolygons(verts, [t.vertices[:] for t in mesh.loop_triangles], all_triangles=True)

    def sample(probes, n, radius, move):
        x = unit(np.cross(n, np.eye(3)[np.argmin(abs(n))]))
        y = np.cross(n, x)
        result = []
        for p in probes:
            for j in range(-4, 5):
                for k in range(-4, 5):
                    if j*j+k*k > 16:
                        continue
                    q = p + radius*.25*(x*j+y*k)
                    front, a, _, _ = tree.ray_cast(q+n*move, -n, 2*move)
                    back, b, _, _ = tree.ray_cast(q-n*move, n, 2*move)
                    if front is None or back is None:
                        continue
                    if (front-back).length > tolerance:
                        raise Hold('Multiple surfaces across the search interval')
                    if min(abs(a.dot(Vector(n))), abs(b.dot(Vector(n)))) > .90:
                        result.append(tuple(front))
        return result
    return sample


def verify_distances(spec, root, before, after, records):
    path = (root/spec['check_points']).resolve()
    if 'cloud' in spec and path == (root/spec['cloud']).resolve():
        raise ValueError('Use separate check points')
    with np.load(path, allow_pickle=False) as data:
        xyz = np.asarray(data['xyz'], float)
    if xyz.ndim != 2 or xyz.shape[1] != 3 or not len(xyz) or not np.isfinite(xyz).all():
        raise ValueError('Expected finite check points')
    tree = index_points(xyz)
    for record in records:
        ids = record['vertices']
        steps = min(64, max(8, int(np.ceil(np.linalg.norm(np.ptp(before[ids], axis=0))/spec['radius']))))
        for name, points in [('before', before), ('after', after)]:
            queries = probes(points[ids], spec['radius'], steps=steps)
            distances = [tree.find(p-xyz[0])[2] for p in queries]
            if max(distances) > spec['radius']+spec['max_move']:
                raise Hold('Insufficient independent coverage')
            record[name+'_mean_distance'] = float(np.mean(distances))
        if record['after_mean_distance'] >= record['before_mean_distance']:
            raise Hold('Placement did not improve the separate point check')


def reference(spec, root, sources=None):
    if ('reference' in spec) == ('cloud' in spec):
        raise ValueError('Choose one cloud file or reference object')
    if 'cloud' in spec:
        with np.load(root/spec['cloud'], allow_pickle=False) as data:
            if sources is not None and 'source_views' in data:
                sources.update(str(i) for i in data['source_views'])
            return cloud_sampler(np.asarray(data['xyz'], float))
    obj = bpy.context.scene.objects[spec['reference']]
    if (obj.type != 'MESH' or obj.name == spec.get('object') or obj.modifiers
            or obj.data.shape_keys or obj.mode != 'OBJECT'):
        raise ValueError('Use a separate, static mesh or point-only reference')
    if obj.data.polygons:
        return mesh_sampler(obj, spec['tolerance'])
    return cloud_sampler(np.array([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]))


def geometry(spec):
    if ('object' in spec) == ('positions' in spec):
        raise ValueError('Use either world positions or an existing mesh')
    if 'positions' in spec:
        return None, np.asarray(spec['positions'], float)
    obj = bpy.context.scene.objects[spec['object']]
    if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.modifiers or obj.data.shape_keys
            or obj.matrix_world.to_3x3().determinant() == 0):
        raise ValueError('Choose a static control mesh in Object mode')
    edges = {tuple(sorted(e.vertices)) for e in obj.data.edges}
    faces = {frozenset(f.vertices) for f in obj.data.polygons}
    for feature in spec['features']:
        ids = feature['vertices']
        if ((len(ids) == 2 and tuple(sorted(ids)) not in edges)
                or (len(ids) >= 3 and frozenset(ids) not in faces)):
            raise ValueError('Feature does not match the target topology')
    return obj, np.array([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices])


def check_neighbours(obj, before, after):
    obj.data.calc_loop_triangles()
    for triangle in obj.data.loop_triangles:
        ids = list(triangle.vertices)
        a, b, c = before[ids]
        x, y, z = after[ids]
        if np.array_equal(before[ids], after[ids]):
            continue
        old, new = np.cross(b-a, c-a), np.cross(y-x, z-x)
        if old @ new <= .2*(old @ old):
            raise Hold('Placement folds or collapses an adjoining face')


def preview(obj, spec, before, after):
    if obj is None:
        mesh = bpy.data.meshes.new('Surface guides')
        faces = [f['vertices'] for f in spec['features'] if len(f['vertices']) >= 3]
        used = {tuple(sorted((a, b))) for f in faces for a, b in zip(f, f[1:]+f[:1])}
        edges = {tuple(sorted(f['vertices'])) for f in spec['features'] if len(f['vertices']) == 2}
        mesh.from_pydata(before.tolist(), sorted(edges-used), faces)
        if mesh.validate():
            raise ValueError('Invalid guide topology')
        obj = bpy.data.objects.new('Surface guides', mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.show_in_front = True
    else:
        check_neighbours(obj, before, after)
        obj.data = obj.data.copy()
    inverse = obj.matrix_world.inverted()
    obj.shape_key_add(name='Basis', from_mix=False)
    key = obj.shape_key_add(name='Surface placement', from_mix=False)
    for i in np.flatnonzero(np.any(after != before, axis=1)):
        key.data[int(i)].co = inverse @ Vector(after[i])
    key.value = 1.
    return obj.name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    spec = json.loads(args.manifest.read_text(encoding='utf-8'))
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    records = []
    try:
        obj, points = geometry(spec)
        sources = set(spec.get('source_views', []))
        positions, records = solve(points, spec, reference(spec, args.manifest.parent, sources))
        if spec.get('check_points'):
            verify_distances(spec, args.manifest.parent, points, positions, records)
        name = preview(obj, spec, points, positions)
        ids = sorted({i for item in spec['features'] for i in item['vertices']})
        report = dict(status='preview', source_views=sorted(sources), object=name, indices=ids, before=points[ids].tolist(),
                      after=positions[ids].tolist(), surfaces=records)
        bpy.ops.wm.save_as_mainfile(filepath=str(root/'placement.blend'), copy=True)
    except Hold as exc:
        report = dict(status='hold', reason=str(exc), surfaces=records)
    (root/'report.json').write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')
    print(report['status'], report.get('reason', ''))


if __name__ == '__main__':
    main()
