"""Propose an initial rectangular guide from rough cyclic marks and photo lines."""

import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alignment.estimate_part_placements import working_frame
from alignment.propose_corners import segments, unmasked
from alignment.triangulate_landmark import observation
from image_pixels import load_pixels


SIGNS = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])


def read_camera(base, row, cache, seen, role):
    if (not isinstance(row, dict) or row.get("registration") != "verified"
            or row.get("role", "fit") != role or row.get("visible", True) is not True):
        raise ValueError(f"use verified, visible {role} views")
    camera, pose, _, _ = observation(base, dict(row, pixel=[0.5, 0.5]), cache)
    name = camera["name"]
    path = base / row["camera"]
    photo = (path.parent / camera["photo"]).resolve()
    group = row.get("group", name)
    keys = {("camera", name), ("group", group), ("photo", photo), ("center", tuple(pose[:3, 3]))}
    if not group or seen & keys:
        raise ValueError("use distinct cameras, groups, positions and photographs")
    seen.update(keys)
    fx, fy, cx, cy = camera["intrinsics"]
    projection = np.array([[fx, 0, -cx], [0, -fy, -cy], [0, 0, -1]]) @ pose[:3, :3].T
    size = np.array(camera["size"])
    mask = cache.get((path, "mask"))
    if row.get("exclude"):
        extra = load_pixels(base/row["exclude"], mask=True, size=tuple(size))
        mask = extra if mask is None else (mask | extra)
    return dict(name=name, size=size, photo=photo, center=pose[:3, 3], projection=projection, mask=mask)


def read_views(base, rows, cache, seen):
    if not isinstance(rows, list) or len(rows) < 2:
        raise ValueError("provide at least two independent fit views")
    views = []
    for row in rows:
        view = read_camera(base, row, cache, seen, "fit")
        marks = np.asarray(row["corners"], dtype=float)
        size = view["size"]
        if (marks.shape != (4, 2) or not np.isfinite(marks).all()
                or np.any(marks < -0.25 * size) or np.any(marks > 1.25 * size)):
            raise ValueError("supply four nearby pixel pairs in consistent perimeter order")
        edges = np.roll(marks, -1, axis=0) - marks
        turns = np.linalg.det(np.stack([edges, np.roll(edges, -1, axis=0)], axis=1))
        if (np.min(np.linalg.norm(edges, axis=1)) < 15 or not np.all(turns * turns[0] > 0)
                or (views and views[0]["turn"] * turns[0] <= 0)):
            raise ValueError("use a convex face with consistent winding and clear sides")
        views.append(dict(view, marks=marks, turn=turns[0]))
    return views


def read_checks(base, rows, cache, seen):
    """Check-only lines never enter the optimization or selection of a seed."""
    if not isinstance(rows, list):
        raise ValueError("expected a list of check views")
    checks = []
    for row in rows:
        view = read_camera(base, row, cache, seen, "review")
        with Image.open(view["photo"]) as photo:
            if photo.size != tuple(view["size"]):
                raise ValueError("check photo does not match its camera size")
        if not isinstance(row["lines"], dict) or not row["lines"]:
            raise ValueError("mark at least one visible side for checking")
        lines = {}
        for index, line in row["lines"].items():
            xy = np.asarray(line, dtype=float)
            if (index not in ("0", "1", "2", "3") or xy.shape != (2, 2)
                    or not np.isfinite(xy).all() or np.any(xy < 0) or np.any(xy >= view["size"])
                    or np.linalg.norm(xy[1]-xy[0]) < 10):
                raise ValueError("invalid check segment")
            if view["mask"] is not None:
                count = int(2*np.linalg.norm(xy[1]-xy[0])) + 2
                x, y = np.linspace(*xy, count).astype(int).T
                if view["mask"][y, x].any():
                    raise ValueError("mark only valid check pixels")
            lines[int(index)] = xy
        checks.append(dict(view, origin=view["center"], hits=lines))
    return checks


def compare_checks(checks, baseline, candidate):
    rows = []
    for v in checks:
        def error(x):
            uv = project(x, v)
            return float(np.mean(np.abs(line_residuals(uv, v["hits"]))))
        rows.append(dict(camera=v["name"], baseline_px=error(baseline), candidate_px=error(candidate)))
    return rows


def line_residuals(uv, hits):
    result = []
    for j, (a, b) in hits.items():
        d = (b-a)/np.linalg.norm(b-a)
        result.extend((uv[[j, (j+1) % 4]]-a) @ [-d[1], d[0]])
    return result


def match_lines(marks, lines, window):
    """Assign at most one nearby, well-supported line to each finite side."""
    spans = np.roll(marks, -1, axis=0) - marks
    normals = spans[:, ::-1] * [-1, 1] / np.linalg.norm(spans, axis=1, keepdims=True)
    widths = np.ptp(marks @ normals.T, axis=0)
    turns = np.abs(np.sum(normals * np.roll(normals, 1, axis=0), axis=1))
    if not len(lines) or np.min(widths) < 2 * window or np.max(turns) > .98:
        return {}
    vec = lines[:, 1] - lines[:, 0]
    unit = vec / np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-8)
    chosen = {}
    for j, start in enumerate(marks):
        side = marks[(j+1) % 4] - start
        span = np.linalg.norm(side)
        u = side / span
        left, right = np.sort((lines-start) @ u, axis=1).T
        overlap = np.maximum(0, np.minimum(right, span) - np.maximum(left, 0))
        overrun = np.maximum(0, -left) + np.maximum(0, right-span)
        offset = np.mean(abs((lines-start) @ [-u[1], u[0]]), axis=1)
        cosine = abs(unit @ u)
        score = (overlap-0.4*overrun)/span - 0.3*offset/window - 4*(1-cosine)
        eligible = np.flatnonzero((cosine > .95) & (offset < window) & (score > .32))
        if len(eligible):
            k = eligible[np.argmax(score[eligible])]
            chosen[j] = k
    # A collapsed projection can make a single segment look like opposite sides.
    hits = {j: k for j, k in chosen.items() if list(chosen.values()).count(k) == 1}
    # Different segments along the same line cannot substantiate a corner.
    for j, k in chosen.items():
        other = (j+1) % 4
        if other in chosen and abs(unit[k] @ unit[chosen[other]]) > .98:
            hits.pop(j, None)
            hits.pop(other, None)
    return {j: lines[k] for j, k in hits.items()}


def detect(v):
    size, marks = v["size"], v["marks"]
    pixels = load_pixels(v["photo"], size=tuple(size))
    valid = np.ones(pixels.shape[:2], dtype=bool)
    if v["mask"] is not None:
        valid &= ~v["mask"]
    inside = ((marks >= 0) & (marks < size)).all(axis=1)
    x, y = marks[inside].astype(int).T
    inside[inside] = valid[y, x]
    # Off-raster and masked guesses guide line selection only.
    v["inside"] = inside
    if max(size) > 1600:
        pad = int(0.08 * min(size)) + 16
        x0, y0 = np.maximum(np.floor(marks.min(0)).astype(int)-pad, 0)
        x1, y1 = np.minimum(np.ceil(marks.max(0)).astype(int)+pad, size)
        if x1-x0 < 16 or y1-y0 < 16:
            return {}
        lines = segments(pixels[y0:y1, x0:x1]) + [x0, y0]
    else:
        lines = segments(pixels)
    if not valid.all():
        lines, _ = unmasked(lines, valid)
    return match_lines(marks, lines, v["window"])


def rectangle(p):
    basis = Rotation.from_rotvec(p[3:6]).as_matrix()[:, :2]
    return p[:3] + (SIGNS * np.exp(p[6:]) / 2) @ basis.T


def intersection_seed(v):
    """Try the intersection of adjacent detected lines near each visible mark."""
    xy = v["marks"].copy()
    for j in np.flatnonzero(v["inside"]):
        if j not in v["hits"] or (j-1) % 4 not in v["hits"]:
            continue
        a, b = v["hits"][j]
        c, d = v["hits"][(j-1) % 4]
        u = (b-a) / np.linalg.norm(b-a)
        w = (d-c) / np.linalg.norm(d-c)
        if abs(u @ w) > .95:
            continue
        point = a + np.linalg.solve(np.column_stack([u, -w]), c-a)[0] * u
        if np.linalg.norm(point-xy[j]) <= v["window"]:
            xy[j] = point
    return dict(v, marks=xy)


def seeds(views):
    # Triangulation is only an initializer. Try a front-facing start too.
    rows = [[] for _ in SIGNS]
    for v in views:
        mat = v["projection"] @ np.column_stack([np.eye(3), -v["origin"]])
        for j in np.flatnonzero(v["inside"]):
            rows[j].extend(mat[:2] - v["marks"][j, :, None]*mat[2])
    xyz = np.zeros((4, 3))
    missing = []
    for j, equations in enumerate(rows):
        if len(equations) >= 4:
            h = np.linalg.svd(equations, full_matrices=False)[2][-1]
            if abs(h[3]) > 1e-12:
                xyz[j] = h[:3] / h[3]
                continue
        missing.append(j)
    if len(missing) > 1:
        return
    if missing:
        j = missing[0]
        xyz[j] = xyz[j-1] + xyz[(j+1) % 4] - xyz[(j+2) % 4]
    yield xyz
    first = next((v for v in views if v["inside"].sum() >= 3), None)
    if first is None:
        return
    depths = (xyz-first["origin"]) @ first["projection"][2]
    if (depths > 0).sum() >= 2:
        xy = first["marks"].copy()
        for j in np.flatnonzero(~first["inside"]):
            xy[j] = xy[j-1] + xy[(j+1) % 4] - xy[(j+2) % 4]
        rays = np.linalg.solve(first["projection"], np.c_[xy, np.ones(4)].T).T
        yield first["origin"] + rays * np.median(depths[depths > 0])


def project(xyz, v):
    uvw = (xyz-v["origin"]) @ v["projection"].T
    if np.any(uvw[:, 2] <= 1e-9):
        raise ArithmeticError("behind camera")
    return uvw[:, :2] / uvw[:, 2:]


def solve(views):
    def residual(p):
        xyz = rectangle(p)
        result = []
        for v in views:
            uv = project(xyz, v)
            result.extend(line_residuals(uv, v["hits"]))
            result.extend((.2 * (uv-v["marks"])[v["inside"]]).ravel())
        return np.asarray(result)

    trials = []
    starts = list(seeds(views))
    if any(v["hits"] for v in views):
        extra = next(seeds([intersection_seed(v) for v in views]), None)
        if extra is not None:
            starts.append(extra)
    for xyz in starts:
        axes = (xyz-xyz.mean(0)).T @ SIGNS / 2
        u, s, vt = np.linalg.svd(axes, full_matrices=False)
        if s[1] < 1e-8*s[0] or s[1] < 1e-10:
            continue
        basis = u @ vt
        rotation = Rotation.from_matrix(np.column_stack([basis, np.cross(*basis.T)]))
        p = np.r_[xyz.mean(0), rotation.as_rotvec(), np.log(np.linalg.norm(axes, axis=0))]
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise"):
                fit = least_squares(residual, p, loss="soft_l1", f_scale=2, max_nfev=120)
        except ArithmeticError:
            continue
        if fit.success and np.linalg.matrix_rank(fit.jac) == 8:
            trials.append(fit)
    if trials:
        return rectangle(min(trials, key=lambda t: t.cost).x)
    return None


def propose(path):
    spec = json.loads(path.read_bytes())
    if (not isinstance(spec, dict) or spec.get("role", "fit") != "fit"
            or spec.get("registration", "verified") != "verified"):
        raise ValueError("expected a fit manifest")
    frame = working_frame(path.parent, spec.get("alignment"))
    cache, seen = {}, set()
    views = read_views(path.parent, spec["views"], cache, seen)
    checks = read_checks(path.parent, spec.get("checks", []), cache, seen)
    source = cache["source_frame"]
    report = dict(status="hold", source_frame=source, alignment=spec.get("alignment"),
                  views=[], checks=[])
    centers = np.array([v["center"] for v in views])
    shift = centers.mean(0)
    scale = np.max(np.linalg.norm(centers-shift, axis=1))
    if not np.isfinite(scale) or scale == 0:
        return dict(report, reason="insufficient_parallax")
    for v in views:
        v["origin"] = (v["center"]-shift)/scale
        v["window"] = max(4., min(.03*min(v["size"]), .20*np.min(
            np.linalg.norm(np.roll(v["marks"], -1, axis=0)-v["marks"], axis=1))))
        v["hits"] = detect(v)
        report["views"].append(dict(camera=v["name"], segments={str(j): line.tolist()
                                                              for j, line in v["hits"].items()}))
    if (any(len(v["hits"]) < 2 for v in views)
            or len(set().union(*(v["hits"] for v in views))) < 4):
        return dict(report, reason="missing_sides")
    xyz = solve(views)
    if xyz is None:
        return dict(report, reason="unresolved_pose")
    rays = xyz.mean(0) - np.array([v["origin"] for v in views])
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    angle = max(np.degrees(np.arccos(np.clip(abs(a @ b), 0, 1))) for a, b in combinations(rays, 2))
    report["best_ray_angle_deg"] = float(angle)
    if angle < 2:
        return dict(report, reason="insufficient_parallax")
    for v, row in zip(views, report["views"]):
        uv = project(xyz, v)
        row["projected"] = uv.tolist()
        delta = (uv - v["marks"])[v["inside"]]
        sides = np.roll(uv, -1, axis=0) - uv
        turns = np.linalg.det(np.stack([sides, np.roll(sides, -1, axis=0)], axis=1))
        errors = np.abs(line_residuals(uv, v["hits"]))
        row["mean_line_error_px"] = float(np.mean(errors))
        if (np.any(turns*v["turn"] <= 0) or np.max(np.linalg.norm(delta, axis=1), initial=0) > 1.2*v["window"]
                or np.mean(errors) > max(3, .25*v["window"])):
            return dict(report, reason="inconsistent_views")
    face = (xyz*scale+shift) @ frame[:3, :3].T + frame[:3, 3]
    if not np.isfinite(face).all():
        raise ValueError("nonfinite guide coordinates")
    if checks:
        coarse = solve([dict(v, hits={}) for v in views])
        if coarse is None:
            return dict(report, reason="unresolved_baseline")
        try:
            comparisons = compare_checks(checks, coarse*scale+shift, xyz*scale+shift)
        except ArithmeticError:
            return dict(report, reason="check_behind_camera")
        report["checks"] = comparisons
        changes = [c["candidate_px"] - c["baseline_px"] for c in comparisons]
        if max(changes) > 1 or np.mean(changes) >= 0:
            return dict(report, reason="check_not_improved")
    return dict(report, status="review", face=face.tolist())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        result = propose(args.manifest)
        text = json.dumps(result, indent=2, allow_nan=False)
        with args.report.open("x", encoding="utf-8") as stream:
            stream.write(text + "\n")
    except (ValueError, TypeError, KeyError, OSError, ArithmeticError, ImportError, np.linalg.LinAlgError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
