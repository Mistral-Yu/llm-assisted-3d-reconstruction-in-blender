"""Screen audited contours and save numerical candidates, never edit the scene."""

import hashlib
import json
import math
import os
from types import SimpleNamespace

import numpy as np

from contours.constraints import WeakEvidence
from contours.contour_solver import _direction, _folds
from contours.fit_registered import fit, prepare, measure


def screen(part, views, scores, uncertainty):
    """Use all clear fit views, including good angles that constrain a change."""
    eligible = {}
    displaced = set()
    for view in views:
        if (view["role"] != "fit" or view.get("registration") != "verified"
                or view.get("part_visibility", {}).get(part) != "clear"
                or not view.get("group") or not (view.get("camera_bundle") or view.get("camera"))):
            continue
        row = scores[view["id"]]
        metric = row["parts"].get(part)
        if not metric or not metric["reference_px"]:
            continue
        eligible[row["id"]] = view
        if metric["boundary_p95_px"] is not None and metric["boundary_p95_px"] > uncertainty:
            displaced.add(view["group"])
    return eligible, displaced


def trial_key(args, prepared):
    # Bind reuse to exactly the geometry and sampled masks used by the solver.
    vertices, triangles, names, views, _, _ = prepared
    digest = hashlib.sha256(b"contour-trial-v2")

    def array(data):
        digest.update(str((data.shape, data.dtype)).encode())
        digest.update(np.ascontiguousarray(data))

    array(vertices)
    array(triangles)
    for view in views:
        digest.update(json.dumps([view.name, view.group, view.outer_only,
                                  view.native_interior, view.source_pixels_per_pixel]).encode())
        for data in (view.camera, view.mask, view.valid):
            array(data)
    options = {k: v for k, v in vars(args).items() if k not in {"mesh", "manifest"}}
    digest.update(json.dumps([names, options], sort_keys=True, allow_nan=False).encode())
    return digest.hexdigest()


def check_directions(prepared, uncertainty):
    vertices, faces, _, views, _, _ = prepared
    if len({v.group for v in views}) < 3:
        return "insufficient_views"
    frame = np.eye(4)
    frame[:3, 3] = vertices.mean(axis=0)
    directions = np.array([_direction(v.camera @ frame) for v in views])
    folds = list(_folds(views, directions))
    if len(folds) < 3:
        return "insufficient_directions"
    # Retest the exported geometry with the solver's actual exclusions and crop.
    scores = measure(vertices, faces, views)
    votes = []
    for _, held in folds:
        groups = set()
        for i in held:
            v = views[i]
            p95 = scores[v.name]["boundary_p95_px"]
            if p95 is not None and p95 * min(1., v.source_pixels_per_pixel) > uncertainty:
                groups.add(v.group)
        if groups:
            votes.append(groups)
    if len(votes) < 2 or len(set().union(*votes)) < 2:
        return "no_repeated_offset"
    return None


def save_trial(path, args, prepared):
    # The OS releases the lock even if the solver process exits unexpectedly.
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except PermissionError as exc:
                raise BlockingIOError("Trial already running") from exc
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if path.exists():
            return json.loads(path.read_bytes()), True
        try:
            candidate = fit(args, prepared)
        except WeakEvidence as exc:
            candidate = {"validation": {"status": "hold"}, "reason": str(exc)}
        payload = json.dumps(candidate, allow_nan=False, ensure_ascii=False, indent=2)
        pending = path.with_suffix(".pending")
        pending.write_text(payload + "\n", encoding="utf-8")
        pending.replace(path)
        return candidate, False


def run_trial(manifest, name, spec, views, scores, folder):
    config = spec.get("contour_trial", {})
    uncertainty = float(config.get("uncertainty_px", 2))
    if not math.isfinite(uncertainty) or uncertainty <= 0:
        raise ValueError("Expected positive uncertainty_px")
    eligible, displaced = screen(name, views, scores, uncertainty)
    groups = {v["group"] for v in eligible.values()}
    result = dict(eligible_views=sorted(eligible), groups=len(groups),
                  displaced_groups=len(displaced), uncertainty_px=uncertainty)
    if len(groups) < 3:
        return dict(result, status="insufficient_views")
    if not config.get("mesh"):
        return dict(result, status="review_for_trial" if len(displaced) >= 2 else "no_repeated_offset")

    args = SimpleNamespace(manifest=manifest, mesh=manifest.parent / config["mesh"], part=name,
                           uncertainty=uncertainty, size=config.get("size", 224),
                           nodes=32, iterations=8, limit=.20, smoothness=None,
                           plane=config.get("plane"), axis=config.get("axis"),
                           tangent_normal=config.get("tangent_normal"),
                           region=config.get("region"), feather=config.get("feather"))
    if (args.region is None) != (args.feather is None):
        raise ValueError("Supply both region and feather")
    if args.axis is not None and args.tangent_normal is not None:
        raise ValueError("Choose axis or tangent_normal")
    try:
        prepared = prepare(args, view_ids=set(eligible))
    except WeakEvidence as exc:
        return dict(result, status="hold", reason=str(exc))
    key = trial_key(args, prepared)
    path = folder / (key + ".json")
    reused = path.exists()
    if reused:
        candidate = json.loads(path.read_bytes())
    else:
        status = check_directions(prepared, uncertainty)
        if status:
            return dict(result, status=status)
        try:
            candidate, reused = save_trial(path, args, prepared)
        except BlockingIOError:
            return dict(result, status="busy")
    return dict(result, status=candidate["validation"]["status"], report=path.name, reused=reused)


def trials(manifest, parts, views, report, folder):
    rows = {row["id"]: row for row in report["views"]}
    names = {name for row in rows.values() for name in row["parts"]}
    names.update(name for name, spec in parts.items() if "contour_trial" in spec)
    return {name: run_trial(manifest, name, parts[name], views, rows, folder)
            for name in sorted(names)}
