"""Replace one matching pre-UV blockout quad with an editable preview in a new file."""
import argparse
import json
from pathlib import Path
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def replace(obj, index, base, fitted):
    if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.modifiers or obj.data.shape_keys
            or obj.data.uv_layers or obj.vertex_groups or obj.data.has_custom_normals
            or obj.data.color_attributes or obj.matrix_world.to_3x3().determinant() <= 0):
        raise ValueError('Use a simple pre-UV blockout mesh with positive transform')
    if (base.shape != fitted.shape or base.ndim != 3 or base.shape[2] != 3
            or not np.isfinite(base).all() or not np.isfinite(fitted).all()):
        raise ValueError('Invalid grid')
    h, w = base.shape[:2]
    boundary = np.ones((h, w), bool)
    boundary[1:-1, 1:-1] = False
    if not np.array_equal(base[boundary], fitted[boundary]):
        raise ValueError('Open seam')
    mesh = obj.data.copy()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    if not 0 <= index < len(bm.faces):
        raise ValueError('Unknown face')
    face = bm.faces[index]
    if len(face.verts) != 4 or any(len(e.link_faces) > 2 for e in face.edges):
        raise ValueError('Need a quad without non-manifold junctions')
    corners = [(0, 0), (0, w-1), (h-1, w-1), (h-1, 0)]
    verts = list(face.verts)
    xyz = np.array([tuple(obj.matrix_world @ a.co) for a in verts])
    start = np.linalg.norm(xyz-base[0, 0], axis=1).argmin()
    scale = min(np.linalg.norm(base[0, 0]-base[j]) for j in (corners[1], corners[-1]))
    if scale <= 0 or not np.allclose(np.roll(xyz, -start, axis=0),
                                     [base[j] for j in corners], rtol=0, atol=scale*1e-5):
        raise ValueError('Face corners or winding do not match this chart')
    verts = verts[start:]+verts[:start]
    nodes = dict(zip(corners, verts))
    material, smooth = face.material_index, face.smooth
    was_closed = all(e.is_manifold for e in bm.edges)
    # Split shared perimeter edges on both incident faces. No unwelded T-junctions.
    for a, b in zip(corners, corners[1:]+corners[:1]):
        delta = np.sign(np.subtract(b, a))
        count = max(abs(np.subtract(b, a)))
        v, end = nodes[a], nodes[b]
        for j in range(1, count):
            _, v = bmesh.utils.edge_split(bm.edges.get((v, end)), v, 1/(count-j+1))
            nodes[tuple(a+j*delta)] = v
    bm.faces.remove(face)
    inv = obj.matrix_world.inverted()
    for y in range(1, h-1):
        for x in range(1, w-1):
            nodes[y, x] = bm.verts.new(inv @ Vector(base[y, x]))
    for y in range(h-1):
        for x in range(w-1):
            f = bm.faces.new((nodes[y, x], nodes[y, x+1], nodes[y+1, x+1], nodes[y+1, x]))
            f.material_index = material
            f.smooth = smooth
    if was_closed and any(not e.is_manifold for e in bm.edges):
        raise ValueError('Patch opened the source shell')
    bm.verts.index_update()
    ids = {p: v.index for p, v in nodes.items() if not boundary[p]}
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    if mesh.validate():
        raise ValueError('Invalid joined topology')
    obj.data = mesh
    obj.shape_key_add(name='Basis', from_mix=False)
    key = obj.shape_key_add(name='Local relief', from_mix=False)
    for p, i in ids.items():
        key.data[i].co = inv @ Vector(fitted[p])
    key.value = 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('object')
    parser.add_argument('face', type=int)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.output.exists() or args.output.suffix.lower() != '.blend':
        raise ValueError('Provide a new .blend path')
    report = json.loads((args.trial/'report.json').read_text(encoding='utf-8'))
    if report['status'] != 'preview':
        raise ValueError('No accepted preview')
    with np.load(args.trial/'patch.npz', allow_pickle=False) as data:
        replace(bpy.context.scene.objects[args.object], args.face, data['original'], data['vertices'])
    bpy.ops.wm.save_as_mainfile(filepath=str(args.output.resolve()), copy=True)


if __name__ == '__main__':
    main()
