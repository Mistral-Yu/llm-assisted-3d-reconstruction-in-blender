"""Build reversible local mesh proposals from registered working photographs."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from scipy import ndimage as ndi

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contours.constraints import WeakEvidence
from scans.relief_stereo import crop, sample, select, sweep, zncc


def frame(spec):
    o, u, v = np.asarray([spec[k] for k in ('origin', 'u', 'v')], float)
    lengths = np.linalg.norm([u, v], axis=1)
    if (o.shape != (3,) or not np.isfinite([o, u, v]).all() or min(lengths) <= 0
            or abs(u @ v) > 1e-5 * lengths.prod()):
        raise ValueError('Provide finite perpendicular chart vectors with nonzero lengths')
    n = np.cross(u, v) / lengths.prod()
    limit = spec['limit']
    if not np.isfinite(limit) or limit <= 0:
        raise ValueError('limit must be positive in working units')
    return o, u, v, n


def surface(measured, mask, pitch):
    """Suppress spikes by limiting relief to the supported distance from a seam."""
    active = mask.copy()
    active[[0, -1]] = active[:, [0, -1]] = False
    # Bound the maximum rise over one cell, even at internal holes or deep steps.
    bound = 1.5*min(pitch)
    confidence = ndi.gaussian_filter(active.astype(float), 1.1)
    target = ndi.gaussian_filter(measured*active, 1.1)/np.maximum(confidence, 1e-8)
    # A zero seam is a fixed constraint. Shrink steeper slopes toward zero,
    # including opposite-signed neighbours, without raising missing samples.
    h = np.where(active, target, 0)
    for _ in range(min(max(mask.shape), 2+int(np.max(abs(target))/bound))):
        hi = ndi.minimum_filter(np.maximum(h, 0), 3) + bound
        lo = ndi.maximum_filter(np.minimum(h, 0), 3) - bound
        # Each side takes half of the permitted jump at a sign reversal.
        hi[ndi.minimum_filter(h, 3) < 0] = bound/2
        lo[ndi.maximum_filter(h, 3) > 0] = -bound/2
        update = np.clip(h, lo, hi)
        if np.array_equal(update, h):
            break
        h = update
    return h


def profile(height, valid, axis):
    """Pool independent sections along an explicitly confirmed repeat direction."""
    if axis not in ('u', 'v'):
        raise ValueError('repeat must be u or v')
    if axis == 'v':
        height, valid = height.T, valid.T
    count = valid.sum(1)
    use = count >= max(6, .3 * valid.shape[1])
    center = np.zeros(len(height))
    for j in np.flatnonzero(use):
        samples = height[j, valid[j]]
        center[j] = np.median(samples)
        if np.median(abs(samples-center[j])) > .12 * np.max(abs(height[valid])):
            use[j] = False
    # Keep occlusions and unsupported sections unchanged.
    out = np.where(use[:, None] & valid, center[:, None], height)
    if axis == 'v':
        out = out.T
    return out, np.where(use, center, np.nan)


def shade(height, image, mask, pitch, cfg):
    """Constrained single-light Lambertian refinement, in local chart coordinates."""
    if cfg.get('matte_confirmed') is not True:
        raise ValueError('Require an independently checked matte region and lighting')
    light = np.asarray(cfg['light'], float)
    gain, ambient, bound = (float(cfg[k]) for k in ('gain', 'ambient', 'max_delta'))
    step = min(pitch)
    if (light.shape != (3,) or not np.isfinite(light).all() or light[2] <= 0
            or not np.isfinite([gain, ambient, bound]).all() or gain <= 0 or ambient < 0
            or not 0 < bound <= step):
        raise ValueError('Invalid fixed light, response or displacement bound')
    lx, ly, lz = light / np.linalg.norm(light)
    h = height.copy()
    keep = ndi.binary_erosion(mask & np.isfinite(image), iterations=2)
    if keep.sum() < 32:
        raise WeakEvidence('Insufficient smooth matte support')
    for _ in range(24):
        # Forward differences and their transpose. Suppress shadows and outliers.
        x = (np.roll(h, -1, 1)-h) / pitch[0]
        y = (np.roll(h, -1, 0)-h) / pitch[1]
        length = np.sqrt(1+x*x+y*y)
        dot = (lz-lx*x-ly*y) / length
        residual = dot - (image-ambient)/gain
        residual = np.where(keep & (dot > .15) & (abs(residual) < .24), residual, 0)
        dx = -residual*(lx/length + dot*x/length**2) / pitch[0]
        dy = -residual*(ly/length + dot*y/length**2) / pitch[1]
        grad = np.roll(dx, 1, 1)-dx + np.roll(dy, 1, 0)-dy
        delta = h-height
        update = .95*delta + .04*ndi.laplace(delta) - .1*step**2*grad
        h = height + np.where(keep, np.clip(update, -bound, bound), 0)
    return h


def compare(grids, mask, ref, checks, window):
    """Compare photo reprojection on identical pixel support across proposals."""
    scores = {key: {} for key in grids}
    for view, photo in checks:
        maps = {k: zncc(sample(x, *ref), sample(x, view, photo), window)
                for k, x in grids.items()}
        valid = mask & np.logical_and.reduce([a > -2 for a in maps.values()])
        if valid.sum() < max(64, mask.sum()*.6):
            raise WeakEvidence('Too little common working review support')
        for key, values in maps.items():
            scores[key][view.name] = float(values[valid].mean())
    return scores


def chart_samples(points, chart, limit):
    o, u, v, n = chart
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise ValueError('Expected finite working XYZ rows')
    x, y, z = ((points-o) @ np.column_stack((u/(u@u), v/(v@v), n))).T
    inside = (x >= 0) & (x <= 1) & (y >= 0) & (y <= 1) & (abs(z) <= limit)
    return x[inside], y[inside], z[inside]


def scan_section(points, chart, limit, shape, axis):
    """Pool a verified repeating surface along its length, retaining gaps."""
    x, y, z = chart_samples(points, chart, limit)
    h, w = shape
    if axis == 'v':
        x, y, h, w = y, x, w, h
    out = np.full(h, np.nan)
    # Check each section against two halves to reject local occluders.
    for j in range(h):
        same = abs(y*(h-1)-j) <= 1.5
        left, right = z[same & (x < .5)], z[same & (x >= .5)]
        if min(len(left), len(right)) < 3:
            continue
        mid = np.median(z[same])
        if (abs(np.median(left)-np.median(right)) < .22*limit
                and np.median(abs(z[same]-mid)) < .22*limit):
            out[j] = mid
    return out


def point_check(points, chart, limit, heights):
    """Compare the same independently screened working points in chart depth."""
    x, y, z = chart_samples(points, chart, limit)
    if len(x) < 30:
        raise WeakEvidence('Insufficient independent check points')
    h, w = heights['flat'].shape
    coords = np.stack((y*(h-1), x*(w-1)))
    results = {}
    for key, a in heights.items():
        diff = abs(ndi.map_coordinates(a, coords, order=1)-z)
        results[key] = {'mean': float(diff.mean()), 'median': float(np.median(diff))}
    return int(len(x)), results


def geometry_check(height, pitch, window):
    """Screen grid-scale pitting and unsupported islands before Blender replay."""
    pixels = height/min(pitch)
    changed = abs(pixels) > .5
    labels, _ = ndi.label(changed)
    areas = np.bincount(labels.ravel())[1:]
    if not areas.size:
        return {'usable': False, 'reason': 'No relief above half a grid pitch'}
    fragments = float(areas[areas < window**2].sum()/areas.sum())
    curvature = float(np.mean(abs(ndi.laplace(pixels))[changed]))
    return {'usable': fragments < .25 and curvature < 1.,
            'small_island_fraction': fragments, 'mean_abs_laplacian': curvature}


def improves(a, b):
    delta = [a[k]-b[k] for k in b]
    return bool(min(a.values()) >= .20 and min(delta) >= -.01 and np.mean(delta) > .01)


def propose(root, spec, cameras, report, *, samples_only=False):
    chart = frame(spec)
    o, u, v, n = chart
    fits, reviews = select(spec, cameras, chart)
    report['crops'] = {s.name: {'box': s.box, 'role': s.row['role'], 'density': float(s.density)}
                       for s in fits+reviews}
    size = spec.get('resolution', 192)
    steps = spec.get('planes', 49)
    if not (isinstance(size, int) and 32 <= size <= 512 and isinstance(steps, int)
            and 13 <= steps <= 129 and steps % 2):
        raise ValueError('Use 32..512 samples and 13..129 odd planes')
    lengths = np.linalg.norm([u, v], axis=1)
    w, h = np.rint(lengths/lengths.max()*(size-1)).astype(int)+1
    if min(w, h) < 16:
        raise WeakEvidence('Use a shorter chart or increase sampling resolution')
    pitch = lengths / [w-1, h-1]
    window = int(np.clip(round(3/(min(pitch)*fits[0].density)), 3, 9))*2+1
    if samples_only:
        # Plane placement benefits from wider texture context than fine relief.
        window = max(window, 13)
    x, y = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    grid = o + x[..., None]*u + y[..., None]*v
    levels = np.linspace(-spec['limit'], spec['limit'], steps)
    paths = [(root / s.row['photo']).resolve() for s in fits+reviews]
    if len(set(paths)) != len(paths):
        raise ValueError('Duplicate photo path')
    photos = [crop(root, s, cameras[s.name]) for s in fits]
    raw, mask, peak = sweep(grid, n, levels, fits, photos, window)
    report.update(grid=[int(w), int(h)], window=window, support=float(mask.mean()))
    if samples_only:
        # Review raw matches at their actual depth. A sparse set may support
        # placement even when interpolating a whole relief would be unsafe.
        checks = [(s, crop(root, s, cameras[s.name])) for s in reviews]
        votes = np.zeros(mask.shape, dtype=np.uint8)
        for d in np.unique(raw[mask]):
            xyz = grid+n*d
            ref = sample(xyz, fits[0], photos[0])
            selected = mask & (raw == d)
            for view, photo in checks:
                score = zncc(ref, sample(xyz, view, photo), window)
                votes[selected & (score >= .6)] += 1
        keep = mask & (votes > len(checks)//2)
        report['reviewed_samples'] = int(keep.sum())
        if keep.sum() < 12:
            raise WeakEvidence('Too few samples corroborated in working review views')
        source_ids = sorted({str(i) for v in fits+reviews for i in (v.name, v.group)})
        return dict(xyz=grid[keep]+n*raw[keep, None], peak=peak[keep], votes=votes[keep],
                    source_views=np.asarray(source_ids))
    if mask.sum() < max(96, mask.size*.08):
        raise WeakEvidence('Insufficient unambiguous stereo coverage')
    edge = mask.copy()
    edge[[0, -1]] = edge[:, [0, -1]] = False
    heights = {'flat': np.zeros_like(raw), 'stereo': surface(raw, mask, pitch)}
    extra = {}
    if spec.get('profile_points') and not spec.get('repeat'):
        raise ValueError('Specify the verified repeat direction')
    if spec.get('repeat'):
        repeated, section = profile(raw, mask, spec['repeat'])
        extra['section'] = section
        rows = int(np.isfinite(section).sum())
        report['profile_sections'] = rows
        report['repeat'] = spec['repeat']
        if rows >= 3:
            heights['profile'] = surface(repeated, mask, pitch)
        if spec.get('profile_points'):
            path = (root / spec['profile_points']).resolve()
            if spec.get('check_points') and path == (root / spec['check_points']).resolve():
                raise ValueError('Do not score the same cloud used to fit the profile')
            with np.load(path, allow_pickle=False) as cloud:
                section = scan_section(cloud['xyz'], chart, spec['limit'], mask.shape, spec['repeat'])
            extra['scan_section'] = section
            valid = np.isfinite(section)
            report['scan_sections'] = int(valid.sum())
            if valid.sum() >= max(5, len(valid)*.25):
                stripe = section[:, None] if spec['repeat'] == 'u' else section[None, :]
                field = np.broadcast_to(stripe, mask.shape)
                heights['sweep'] = surface(np.nan_to_num(field), np.isfinite(field), pitch)
    if spec.get('shading') is not None and spec['shading'] is not False:
        lum = sample(grid+n*heights['stereo'][..., None], fits[0], photos[0])
        try:
            heights['shading'] = shade(heights['stereo'], lum, edge, pitch, spec['shading'])
        except WeakEvidence as exc:
            report['shading_hold'] = str(exc)
    grids = {k: grid+n*a[..., None] for k, a in heights.items()}
    checks = [(s, crop(root, s, cameras[s.name])) for s in reviews]
    # Compare the full affected footprint for repeated sections, including
    # any areas where the scan supplies evidence missing in the stereo.
    footprint = edge | (heights.get('sweep', 0) != 0)
    ref = fits[0], photos[0]
    # Keep optional shading from changing the support or result of the primary trial.
    scores = compare({k: x for k, x in grids.items() if k != 'shading'},
                     footprint, ref, checks, window)
    report['review_zncc'] = scores
    errors = None
    if spec.get('check_points'):
        with np.load(root / spec['check_points'], allow_pickle=False) as cloud:
            count, errors = point_check(cloud['xyz'], chart, spec['limit'], heights)
        report['point_count'], report['depth_error'] = count, errors
    geometry = {k: geometry_check(a, pitch, window) for k, a in heights.items() if k != 'flat'}
    report['geometry'] = geometry
    best = 'flat'
    for key in list(grids)[1:]:
        if key == 'shading':
            try:
                trial = compare(grids, footprint, ref, checks, window)
            except WeakEvidence as exc:
                report['shading_hold'] = str(exc)
                continue
            report['shading_review_zncc'] = trial
            if not geometry[key]['usable'] or not geometry['stereo']['usable']:
                continue
            if not all(improves(trial[key], trial[k]) for k in {best, 'stereo', 'flat'}):
                continue
            if errors and any(errors[key][stat] > errors[k][stat]
                              for k in {best, 'stereo'} for stat in ('mean', 'median')):
                continue
            best = key
            break
        if not geometry[key]['usable']:
            continue
        if errors and any(errors[key][stat] > errors[best][stat] for stat in ('mean', 'median')):
            continue
        if improves(scores[key], scores[best]) and improves(scores[key], scores['flat']):
            best = key
    report['selected'] = best
    if best == 'flat':
        if not any(item['usable'] for item in geometry.values()):
            raise WeakEvidence('No coherent relief: inspect small islands, grid-scale roughness and scale')
        raise WeakEvidence('No eligible shape improved working checks consistently')
    return dict(vertices=grids[best], original=grid, supported=mask, peak=peak,
                measured=np.where(mask, raw, np.nan), **extra, **heights)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--samples-only', action='store_true',
                        help='Export reviewed stereo observations for placement without meshing')
    args = parser.parse_args()
    root = args.manifest.parent
    spec = json.loads(args.manifest.read_text(encoding='utf-8'))
    bundle = root / spec['cameras']
    if bundle.suffix == '.npz':
        with np.load(bundle, allow_pickle=False) as data:
            cameras = json.loads(str(data['cameras']))
    else:
        cameras = json.loads(bundle.read_text(encoding='utf-8'))
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'status': 'hold', 'limit': spec['limit'], 'planes': spec.get('planes', 49)}
    try:
        data = propose(root, spec, cameras, report, samples_only=args.samples_only)
        name = 'samples.npz' if args.samples_only else 'patch.npz'
        np.savez_compressed(args.output/name, **data)
        report['status'] = 'samples' if args.samples_only else 'preview'
    except WeakEvidence as exc:
        report['reason'] = str(exc)
    (args.output/'report.json').write_text(json.dumps(report, indent=2, allow_nan=False), encoding='utf-8')
    print(report['status'], report.get('reason', report.get('selected', report.get('reviewed_samples'))))


if __name__ == '__main__':
    main()
