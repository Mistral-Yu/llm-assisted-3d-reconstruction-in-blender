"""Local plane sweep on a rectangular working-frame chart. No learned inputs."""
from dataclasses import dataclass

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from contours.constraints import WeakEvidence
from contours.contour_solver import pixel_camera, project
from view_registration import require_measurement_camera


@dataclass
class View:
    name: str
    group: str
    ray: np.ndarray
    density: float
    box: tuple
    matrix: np.ndarray
    row: dict


def select(spec, cameras, chart):
    """Rank full-resolution coverage and parallax before reading any photograph."""
    origin, u, v, n = chart
    limit = spec['limit']
    center = origin + .5 * (u + v)
    corners = np.array([origin + a*u + b*v + c*n*limit
                        for a in (0, 1) for b in (0, 1) for c in (-1, 1)])
    pool, groups, paths, seen = [], {}, set(), set()
    for row in spec['views']:
        role = row.get('role')
        if role not in ('fit', 'review') or row.get('registration') != 'verified' or row.get('visible') is not True:
            continue
        name = row['camera']
        cam = cameras[name]
        require_measurement_camera(row, cam)
        group = row.get('group', name)
        if not group or groups.setdefault(group, role) != role or name in seen or row['photo'] in paths:
            raise ValueError('Use distinct photos and split camera groups before fitting')
        paths.add(row['photo'])
        seen.add(name)
        w, h = cam['size']
        matrix = pixel_camera(cam, (0, 0, w, h), (w, h))
        ray = np.linalg.inv(cam['world_to_camera'])[:3, 3] - center
        if not np.isfinite(ray).all() or np.linalg.norm(ray) == 0:
            raise ValueError('Invalid camera position')
        ray /= np.linalg.norm(ray)
        if n @ ray < .2 or np.min(corners @ matrix[2, :3] + matrix[2, 3]) <= 0:
            continue
        uv = project(corners, matrix)[:, :2]
        if np.any(uv < 1) or np.any(uv >= [w-1, h-1]):
            continue
        box = (*np.maximum(0, np.floor(uv.min(0)).astype(int)-2),
               *np.minimum([w, h], np.ceil(uv.max(0)).astype(int)+2))
        q = project(np.array([center, center+.001*u, center+.001*v]), matrix)[:, :2]
        density = np.linalg.svd((q[1:]-q[0])/np.linalg.norm([u, v], axis=1)[:, None]*1000,
                                compute_uv=False)[-1]
        if density * min(np.linalg.norm(u), np.linalg.norm(v)) >= 16:
            pool.append(View(name, group, ray, density, tuple(map(int, box)), matrix, row))
    fits, reviews = [], []
    for role, chosen, cap in [('fit', fits, 5), ('review', reviews, 3)]:
        while len(chosen) < cap:
            options = []
            for view in pool:
                if view.row['role'] != role or any(v.group == view.group for v in fits+reviews):
                    continue
                angle = min([np.arccos(np.clip(view.ray @ v.ray, -1, 1)) for v in fits+reviews],
                            default=np.pi/2)
                if angle < np.deg2rad(2):
                    continue
                if fits and view.ray @ fits[0].ray < np.cos(np.deg2rad(75)):
                    continue
                options.append((view.density * (view.ray @ n)**.5 * min(1., angle/.35), view))
            if not options:
                break
            chosen.append(max(options, key=lambda pair: pair[0])[1])
    if len(fits) < 3 or not reviews:
        raise WeakEvidence('Need three distinct usable fit views and a separate working review')
    return fits, reviews


def crop(root, view, camera):
    size = tuple(camera['size'])
    with Image.open(root / view.row['photo']) as im:
        if im.size != size or im.mode not in ('L', 'RGB'):
            raise ValueError('Use registered full-size 8-bit RGB or L images')
        rgb = np.asarray(im.crop(view.box).convert('RGB'), np.float32) / 255
    linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb+.055)/1.055)**2.4)
    lum = linear @ np.array([.2126, .7152, .0722], np.float32)
    valid = (rgb.max(2) < .995) & (rgb.max(2) > .015)
    if view.row.get('exclude'):
        with Image.open(root / view.row['exclude']) as im:
            if im.size != size or im.mode not in ('1', 'L'):
                raise ValueError('Expected same-size exclusion mask')
            valid &= np.asarray(im.crop(view.box).convert('L')) < 128
    lum[~valid] = np.nan
    return lum


def sample(grid, view, photo):
    p = grid @ view.matrix[:, :3].T + view.matrix[:, 3]
    uv = p[..., :2] / p[..., 2:] - view.box[:2] - .5
    return ndi.map_coordinates(photo, uv.transpose(2, 0, 1)[::-1], order=1, cval=np.nan)


def zncc(a, b, window):
    """Reject flat windows and those crossing a mask or clipped pixel."""
    def avg(x):
        return ndi.uniform_filter(x, window)
    good = ndi.minimum_filter(np.isfinite(a) & np.isfinite(b), window)
    # A log feature reduces sensitivity to exposure changes in dark details.
    a, b = np.log(.008+np.nan_to_num(a)), np.log(.008+np.nan_to_num(b))
    x, y = avg(a), avg(b)
    va, vb = avg(a*a) - x*x, avg(b*b) - y*y
    corr = (avg(a*b) - x*y) / np.sqrt(np.maximum(va*vb, 1e-14))
    return np.where(good & (va > 0.00032) & (vb > 0.00032), np.clip(corr, -1, 1), -2.)


def sweep(grid, n, levels, fits, photos, window):
    # Require two support views for the reference. Score the weaker of the best two.
    volume = []
    for d in levels:
        xyz = grid + n*d
        ref = sample(xyz, fits[0], photos[0])
        scores = np.stack([zncc(ref, sample(xyz, v, p), window)
                           for v, p in zip(fits[1:], photos[1:])])
        raw = np.partition(scores, -2, axis=0)[-2]
        # Encourage spatially coherent matches on the same depth plane.
        support = ndi.gaussian_filter((raw > -2).astype(np.float32), 1.35)
        local = ndi.gaussian_filter(np.where(raw > -2, raw, 0), 1.35)
        volume.append(np.where((raw > -2) & (support > .65),
                               .45*raw + .55*local/np.maximum(.01, support), -2))
    volume = np.stack(volume)
    best = volume.argmax(0)
    peak = volume.max(0)
    for i, layer in enumerate(volume):
        layer[abs(i-best) <= 2] = -2
    good = (peak > .62) & (peak-volume.max(0) > .035) & (best > 0) & (best < len(levels)-1)
    raw = levels[best]
    # Remove isolated peaks without filling unseen cells.
    local = ndi.median_filter(raw, 3)
    good &= (abs(raw-local) <= 2.5*(levels[1]-levels[0])) & (ndi.uniform_filter(good.astype(float), 3) >= .55)
    return raw, good, peak
