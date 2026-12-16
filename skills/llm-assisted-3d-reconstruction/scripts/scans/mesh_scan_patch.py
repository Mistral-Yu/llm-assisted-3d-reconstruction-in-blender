"""Triangulate a verified, single-layer scan crop as a working-frame OBJ reference."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
from scipy.spatial import Delaunay, QhullError, cKDTree

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scans.surface_placement import Hold, unit


def triangulate(points, normal, edge, jump):
    """No extrapolation, smoothing, filling or vertex displacement."""
    xyz = np.asarray(points, float)
    n = np.asarray(normal, float)
    if (xyz.ndim != 2 or xyz.shape[1] != 3 or n.shape != (3,) or
            not np.isfinite(xyz).all() or not np.isfinite([edge, jump]).all()
            or min(edge, jump) <= 0):
        raise ValueError('Expected finite XYZ, normal and positive edge and depth limits')
    xyz = np.unique(xyz, axis=0)
    if len(xyz) < 12:
        raise Hold('Too few points')
    n = unit(n)
    u = unit(np.cross(np.eye(3)[np.argmin(abs(n))], n))
    chart = (xyz-xyz.mean(0)) @ np.column_stack([u, np.cross(n, u), n])
    uv, depth = chart[:, :2], chart[:, 2]
    # Detect competing sheets in projection before Qhull can discard duplicates.
    distances, ids = cKDTree(uv).query(uv, k=6)
    if np.any((distances < edge*.25) & (abs(depth[ids]-depth[:, None]) > jump)):
        raise Hold('Depth conflict in projection. Isolate a single sheet or use points')
    try:
        faces = Delaunay(uv).simplices
    except QhullError as exc:
        raise Hold('Degenerate projected points') from exc
    tri = xyz[faces]
    sides = np.roll(tri, 1, axis=1)-tri
    longest = np.linalg.norm(sides, axis=2).max(1)
    area2 = np.cross(sides[:, 0], sides[:, 1]) @ n
    good = ((longest <= edge) & (np.ptp(depth[faces], axis=1) <= jump)
            & (area2 > .025*longest**2))
    if not good.any():
        raise Hold('No supported triangles')
    keep, remap = np.unique(faces[good].ravel(), return_inverse=True)
    return xyz[keep], remap.reshape(-1, 3), int((~good).sum())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cloud', type=Path, help='cropped NPZ with xyz in working coordinates')
    parser.add_argument('output', type=Path)
    parser.add_argument('--normal', type=float, nargs=3, required=True)
    parser.add_argument('--max-edge', type=float, required=True)
    parser.add_argument('--max-jump', type=float, required=True)
    args = parser.parse_args()
    with np.load(args.cloud, allow_pickle=False) as data:
        points = data['xyz']
    args.output.mkdir(parents=True, exist_ok=False)
    result = dict(input_points=len(points), normal=args.normal, max_edge=args.max_edge,
                  max_jump=args.max_jump, frame='unchanged working XYZ', source=args.cloud.name)
    try:
        xyz, faces, dropped = triangulate(points, args.normal, args.max_edge, args.max_jump)
        with (args.output/'patch.obj').open('x', encoding='ascii') as f:
            np.savetxt(f, xyz, fmt='v %.17g %.17g %.17g')
            np.savetxt(f, faces+1, fmt='f %d %d %d')
        result.update(status='reference', vertices=len(xyz), faces=len(faces), rejected=dropped)
    except Hold as exc:
        result.update(status='hold', reason=str(exc))
    (args.output/'report.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(result['status'], result.get('reason', ''))


if __name__ == '__main__':
    main()
