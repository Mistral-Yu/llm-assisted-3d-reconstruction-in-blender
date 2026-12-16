"""Check a surface placement preview on separate registered working photographs."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from contours.contour_solver import pixel_camera, project
from scans.relief_stereo import View, crop, sample
from scans.surface_placement import unit
from view_registration import require_measurement_camera


def patch(vertices, normal, radius):
    """Use corresponding local coordinates before and after, away from boundaries."""
    u, v = np.meshgrid(np.linspace(.08, .92, 56), np.linspace(.08, .92, 56))
    u, v = u[..., None], v[..., None]
    a = vertices[0]
    if len(vertices) < 3:
        x = (unit(vertices[1]-a) if len(vertices) == 2 else
             unit(np.cross(normal, np.eye(3)[np.argmin(abs(normal))])))
        y = unit(np.cross(normal, x))
        line = u*(vertices[1]-a) if len(vertices) == 2 else (u-.5)*radius*x
        return a + line + (v-.5)*radius*y
    if len(vertices) == 3:
        return a + u*(vertices[1]-a) + (1-u)*v*(vertices[2]-a)
    return (1-v)*((1-u)*a+u*vertices[1])+v*((1-u)*vertices[3]+u*vertices[2])


def observations(root, cameras, views, grids, used):
    center = grids[0].mean(axis=(0, 1))
    xyz = np.vstack([g.reshape(-1, 3) for g in grids])
    accepted, paths, names, groups = [], set(), set(), set()
    for row in views:
        if (row.get('role') != 'review' or row.get('visible') is not True
                or row.get('registration') != 'verified'):
            continue
        name = row['camera']
        cam = cameras[name]
        require_measurement_camera(row, cam)
        group = str(row.get('group', name))
        path = (root/row['photo']).resolve()
        if not group or str(name) in used or group in used or str(cam.get('group', name)) in used:
            continue
        if path in paths or name in names or group in groups:
            continue
        w, h = cam['size']
        mat = pixel_camera(cam, (0, 0, w, h), (w, h))
        if np.min(xyz @ mat[2, :3]+mat[2, 3]) <= 0:
            continue
        uv = project(xyz, mat)[:, :2]
        if np.any(uv < 2) or np.any(uv >= [w-2, h-2]):
            continue
        ray = unit(np.linalg.inv(cam['world_to_camera'])[:3, 3]-center)
        box = (*np.floor(uv.min(0)).astype(int)-1, *np.ceil(uv.max(0)).astype(int)+2)
        view = View(name, group, ray, 0, box, mat, row)
        p, q = np.split(uv, 2)
        if any(np.linalg.svd(t-t.mean(0), compute_uv=False)[1]/np.sqrt(len(t)) < 2
               for t in (p, q)):
            continue
        photo = crop(root, view, cam)
        samples = np.stack([sample(g, view, photo) for g in grids])
        shift = np.median(np.linalg.norm(p-q, axis=1))
        accepted.append((name, ray, samples, float(shift)))
        paths.add(path)
        names.add(name)
        groups.add(group)
    return accepted


def compare(rows):
    pairs = []
    for (a, r, x, dx), (b, t, y, dy) in combinations(rows, 2):
        angle = np.degrees(np.arccos(np.clip(r @ t, -1., 1.)))
        if not 2 <= angle <= 75:
            continue
        valid = np.isfinite(x+y).all(axis=0)
        if valid.mean() < .7:
            continue
        # Same unclipped pixel support in all four projections.
        p, q = (np.log(.008+v[:, valid].astype(float)) for v in (x, y))
        if min(p.std(1).min(), q.std(1).min()) < .018:
            continue
        pre, post = [float(np.corrcoef(i, j)[0, 1]) for i, j in zip(p, q)]
        pairs.append(dict(views=[a, b], before=pre, after=post, gain=post-pre,
                          shift_px=(dx+dy)*.5))
    if not pairs:
        return dict(status='hold', reason='No distinct textured working pair', pairs=[])
    gains = np.array([p['gain'] for p in pairs])
    shift = float(np.median([p['shift_px'] for p in pairs]))
    reason = None
    if shift < .5:
        reason = 'Subpixel motion'
    elif np.median([p['after'] for p in pairs]) < .5:
        reason = 'Weak correspondence'
    elif np.median(gains) <= .01 or (gains > 0).mean() <= .5 or gains.min() < -.05:
        reason = 'Inconsistent or negligible image gain'
    return dict(status='hold' if reason else 'supported', reason=reason, pairs=pairs,
                median_gain=float(np.median(gains)), median_shift_px=shift)


def verify(root, spec, report):
    if report['status'] == 'hold':
        return dict(status='hold', reason=report['reason'])
    if report['status'] != 'preview' or not report['surfaces']:
        raise ValueError('Use a placement preview')
    used = spec.get('source_views', report.get('source_views'))
    if not isinstance(used, list) or any(not isinstance(i, str) or not i for i in used):
        raise ValueError('List all source camera and group IDs, [] for independent scans')
    if not (used or report.get('source_views')) and spec.get('independent_scan') is not True:
        raise ValueError('Declare source_views for photo-derived surfaces')
    used = set(used) | set(report.get('source_views', []))
    cameras = json.loads((root/spec['cameras']).read_text(encoding='utf-8'))
    lookup = {v: i for i, v in enumerate(report['indices'])}
    results = []
    for part in report['surfaces']:
        ids = [lookup[i] for i in part['vertices']]
        radius = float(part.get('radius') or spec['radius'])
        if not np.isfinite(radius) or radius <= 0:
            raise ValueError('Expected a positive radius')
        grids = [patch(np.asarray(report[key])[ids], np.asarray(part['normal']), radius)
                 for key in ('before', 'after')]
        views = [v for v in spec['views'] if 'features' not in v or len(results) in v['features']]
        result = (compare(observations(root, cameras, views, grids, used)) if views else
                  dict(status='hold', reason='No review assigned to this surface', pairs=[]))
        results.append(dict(vertices=part['vertices'], **result))
    return dict(status='supported' if all(r['status']=='supported' for r in results) else 'hold',
                surfaces=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('manifest', 'report', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    result = verify(args.manifest.parent, *(json.loads(p.read_text(encoding='utf-8'))
                                          for p in (args.manifest, args.report)))
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print(result['status'])


if __name__ == '__main__':
    main()
