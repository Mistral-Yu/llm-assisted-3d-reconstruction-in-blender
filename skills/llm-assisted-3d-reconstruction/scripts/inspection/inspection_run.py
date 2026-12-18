"""Budget one production check. Reinvoke at edit checkpoints, never on reserved views."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

from PIL import Image
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_evidence import camera_inputs
from inspection.audit_parts import read_manifest
from inspection.repair_review import review, working_reference
from view_registration import registration, require_measurement_camera

WORKER = Path(__file__).with_name("blender_inspection.py")


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


def digest(path):
    with path.open("rb") as src:
        sha = hashlib.sha256()
        for block in iter(lambda: src.read(1048576), b""):
            sha.update(block)
        return sha.hexdigest()


def key(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def prepare(path):
    _, views, align = read_manifest(path, include_alignment=True)
    base = path.resolve().parent
    align = str((base / align).resolve()) if align else None
    jobs = {}
    for v in views:
        if v["role"] != "fit" or registration(v) != "verified":
            continue
        fields = ("id", "group", "role", "camera", "clip", "frame", "subframe")
        view = {k: v[k] for k in fields if k in v}
        for k in ("photo", "camera_bundle", "exclude", "motion_exclude", "image_exclude"):
            if v.get(k):
                view[k] = str((base / v[k]).resolve())
        bundle = None
        if view.get("camera_bundle"):
            bundle = json.loads(Path(view["camera_bundle"]).read_bytes())
            require_measurement_camera(view, bundle)
            if any(bundle.get("lens_terms", {}).values()) and not bundle.get("rectified"):
                raise ValueError("use a prepared pinhole camera bundle")
        if bool(view.get("camera")) == bool(view.get("camera_bundle")):
            raise ValueError("provide exactly one named camera or calibrated bundle")
        with Image.open(view["photo"]) as image:
            size = list(image.size)
        job = dict(view=view, size=size, rect=None, camera_key=key(camera_inputs(base, view, align)))
        if bundle is not None:
            if bundle["size"] != size:
                raise ValueError("camera/photo size mismatch")
            job["bundle"] = bundle
        jobs[v["id"]] = job
    if not jobs:
        raise ValueError("no registered fit cameras")
    return jobs, align


def combine(boxes, size, projected=False):
    w, h = size
    x, y = (min(b[i] for b in boxes) for i in (0, 1))
    r, b = (max(b[i] for b in boxes) for i in (2, 3))
    if not (0 <= x < r <= w and 0 <= y < b <= h):
        raise ValueError("invalid region")
    pad = max(32, math.ceil(max(r-x, b-y)/4))
    if projected:
        # Allow nearby contact shading beyond the direct silhouette.
        pad = max(pad, math.ceil(min(w, h)*.08))
    rect = [max(0, x-pad), max(0, y-pad), min(w, r+pad), min(h, b+pad)]
    return rect if area(rect) < .6*w*h else None


def area(rect):
    x, y, r, b = rect
    return (b-y)*(r-x)


def projected_changes(jobs, before, after, names):
    if len(before) != len(jobs) or len(after) != len(jobs):
        raise TimeoutError("incomplete projection pass")
    seen, changes = set(), defaultdict(list)
    for i, (v, a, b) in enumerate(zip(jobs, before, after)):
        if a["index"] != i or b["index"] != i or a["matrix"] != b["matrix"]:
            raise ValueError("camera changed; regenerate references and survey")
        for row in (a, b):
            seen.update(row["boxes"])
            changes[v].extend(box for box in row["boxes"].values() if box)
        if not changes[v]:
            del changes[v]
    if set(names) != seen:
        raise ValueError(f"unknown edit objects: {set(names)-seen}")
    return changes


def forecast(times):
    """Predict the next similar frame, damp cold-start outliers."""
    if not times:
        return None
    recent = times[-15:]
    center = statistics.median(recent)
    if len(recent) < 5:
        return center
    return statistics.mean(min(center*1.35, max(center*.65, t)) for t in recent)


def bucket(size, rect):
    if not rect:
        return "full"
    return "small" if area(rect) < .1*math.prod(size) else "medium"


def predictor(records):
    """Build timing buckets once even for large camera inventories."""
    times = defaultdict(list)
    for r in records:
        spec = (tuple(r["size"]), r["bucket"])
        times[spec].append(r["seconds"])
        times[spec + (r["camera_key"],)].append(r["seconds"])
    averages = {k: forecast(v) for k, v in times.items()}

    def estimate(job):
        spec = (tuple(job["size"]), bucket(job["size"], job["rect"]))
        typical = averages.get(spec)
        if typical is None:
            return estimate(dict(job, rect=None)) if job["rect"] else None
        matched = averages.get(spec + (job["camera_key"],), typical)
        return (typical + matched)/2

    return estimate


def rotation(jobs, records, priority):
    # Reserve the oldest slot before priorities, even if only one draw fits.
    last = {(r["id"], r["camera_key"]): i for i, r in enumerate(records) if not r["rect"]}
    groups = defaultdict(list)
    for v, j in jobs.items():
        groups[j["view"].get("group", v)].append(v)
    age = lambda v: last.get((v, jobs[v]["camera_key"]), -1)
    order = []
    for vs in groups.values():
        for rank, v in enumerate(sorted(vs, key=age)):
            order.append((rank, age(v), v))
    ordered = [v for _, _, v in sorted(order)]
    return list(dict.fromkeys(ordered[:1] + list(priority)[:1] + ordered[1:]))


def reusable(job, records, revision):
    if not revision:
        return None
    for r in reversed(records):
        if (r["revision"] == revision and r["camera_key"] == job["camera_key"] and
                r["size"] == job["size"] and (not r["rect"] or r["rect"] == job["rect"])):
            p = Path(r["render"])
            if p.is_file() and digest(p) == r["sha256"]:
                return r
    return None


def budget_fraction(event):
    return 1 if event == "final" else (.15 if event == "broad" else .05)


def schedule(jobs, records, regions, control, event, remaining, startup, gap, revision, projected=(), spent_before=0.):
    """A cheap full pass wins. Otherwise rotate whole views between patch checks."""
    estimate = predictor(records)
    cache = defaultdict(list)
    last = {}
    for i, record in enumerate(records):
        if revision and record["revision"] == revision:
            cache[record["camera_key"]].append(record)
        last[record["id"]] = i
    full = {v: reusable(j, cache[j["camera_key"]], revision) for v, j in jobs.items()}
    missing = {v: j for v, j in jobs.items() if not full[v]}
    estimates = {v: estimate(j) for v, j in missing.items()}
    known = all(x is not None for x in estimates.values())
    cost = sum(estimates.values()) + startup if known and missing else (None if missing else 0)
    budget = max(0., remaining*budget_fraction(event) - spent_before)
    cadence = max(1, min(6, math.ceil((cost or 0)/max(1, budget))))
    if not missing or (known and cost*1.15 <= budget):
        mode = "full"
    elif not known and event != "final":
        mode = "probe"
    elif event == "edit" and gap+1 < cadence and regions:
        mode = "local"
    else:
        mode = "survey"
    queued, cached = [], {k: r for k, r in full.items() if r}
    spent = startup
    order = rotation(missing, records, [v for v in regions if v in missing])
    anchor = [control] if control else []
    if mode == "local":
        focus = sorted(regions, key=lambda v: last.get(v, -1))
        targets = list(dict.fromkeys(focus[:1] + anchor + focus))
    elif mode == "probe":
        unknown = [v for v in missing if estimates[v] is None]
        count = min(len(unknown), 12 if len(unknown) >= 100 else 3)
        targets = [unknown[i*len(unknown)//count] for i in range(count)]
    else:
        targets = list(dict.fromkeys(order[:1] + anchor + order[1:]))
    for v in targets:
        if v not in missing:
            continue
        job = jobs[v].copy()
        if mode == "local" and v != control:
            if v not in regions:
                continue
            job["rect"] = combine(regions[v], job["size"], v in projected)
            hit = reusable(job, cache[job["camera_key"]], revision)
            if hit:
                cached[v] = hit
                continue
        t = job["estimate"] = estimate(job)
        if budget <= spent or (t and spent + 1.15*t > budget):
            continue
        queued.append(job)
        spent += (t or 0)*1.15
    return dict(mode=mode, budget=budget, full_seconds=cost, survey_every=cadence,
                jobs=queued, cached=cached, startup=startup)


def completed_rows(folder):
    path = folder/"completed.jsonl"
    return [json.loads(line) for line in path.read_bytes().split(b"\n")[:-1]] if path.exists() else []


def launch(binary, scene, folder, plan, worker=WORKER):
    folder.mkdir(exist_ok=True)
    left = plan["until"] - time.monotonic()
    plan = dict(plan, until=time.time()+left)
    write(folder/"plan.json", plan)
    if left <= 0:
        return []
    try:
        with (folder/"blender.log").open("wb") as log:
            subprocess.run([binary, "-b", "--factory-startup", "--disable-autoexec", str(scene),
                        "--python-exit-code", "1", "-P", str(worker), "--", str(folder/"plan.json")],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=left)
    except subprocess.TimeoutExpired:
        (folder/"timeout.txt").write_text("Deadline reached. Only finished frames count.", encoding="utf8")
    return completed_rows(folder)


def cached_projection(path):
    """Ignore damaged, stale or incomplete entries. Only successful pairs are indexed."""
    if path is None or not path.is_file():
        return None
    try:
        entry = json.loads(path.read_bytes())
        rows = entry["rows"]
        if key([path.stem, rows]) == entry["checksum"]:
            return rows
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def projection_cap(dispatch):
    """Preserve time for the first scheduled draw, even on a cold projection miss."""
    budget, startup = dispatch["budget"], dispatch["startup"]
    jobs = dispatch["jobs"]
    first = 1.15*(jobs[0]["estimate"] or 0.) if jobs else 0.
    return max(0., min(budget*.5, (dispatch["full_seconds"] or 0.)-startup,
                       budget-startup-first-.25))


def project_pair(binary, scenes, folder, plan, jobs, profile, assets, stamps,
                 timings, budget, stats, force=False, cold_start=0.):
    """Reuse either exact revision. When both are missing, share Blender startup."""
    worker = WORKER.with_name("blender_projection_pair.py")
    spec = key([profile, digest(worker), assets, sorted(set(plan["objects"])),
                [(v, j["camera_key"], j["size"]) for v, j in jobs.items()]])
    paths = [folder.parent/"projections"/(key([spec, str(p.resolve()), stamp])+".json")
             if assets else None for p, stamp in zip(scenes, stamps)]
    rows = [cached_projection(path) for path in paths]
    missing = [i for i, row in enumerate(rows) if row is None]
    stats["projection_reused"] = 2-len(missing)
    estimate = forecast(timings[len(missing)]) if missing else 0.
    stats["projection_estimate"] = estimate
    if not force and missing and (estimate or cold_start) >= budget:
        return None
    if len(missing) == 2:
        rows[0] = launch(binary, scenes[0], folder/"before",
                         dict(plan, next_scene=str(scenes[1].resolve())), worker)
        rows[1] = completed_rows(folder/"after")
    elif missing:
        i = missing[0]
        rows[i] = launch(binary, scenes[i], folder/("before", "after")[i], plan)
    changes = projected_changes(jobs, *rows, plan["objects"])
    for i in missing:
        path = paths[i]
        if path:
            if digest(scenes[i]) != stamps[i]:
                raise ValueError("scene changed during projection")
            path.parent.mkdir(exist_ok=True)
            tmp = folder/("bounds-"+str(i)+".tmp")
            write(tmp, dict(rows=rows[i], checksum=key([path.stem, rows[i]])))
            tmp.replace(path)
    return changes


def run(args):
    start = time.monotonic()
    deadline = start + args.remaining - args.reserve
    jobs, align = prepare(args.manifest)
    if args.control and args.control not in jobs:
        raise ValueError("control must be an eligible view")
    binary = Path(shutil.which(args.blender) or args.blender).resolve(strict=True)
    profile = key([args.device, args.samples, str(binary), binary.stat().st_mtime_ns,
                   digest(WORKER)])
    # Timing history stays useful across camera helper updates, cached images do not.
    camera_code = digest(WORKER.parents[1]/"cameras"/"blender_camera.py")
    scene_stamp = digest(args.scene)
    revision = key([str(args.scene.resolve()), scene_stamp, args.assets, camera_code]) if args.assets else None
    root = args.history.resolve()
    folder = root/str(time.time_ns())
    folder.mkdir(parents=True)
    records, overhead, gap = [], [], 0
    projection_times = defaultdict(list)
    for path in sorted(root.glob("*/result.json")):
        result = json.loads(path.read_bytes())
        if result["profile"] != profile:
            continue
        records.extend(result["new"])
        if (result.get("projection_status") == "projected" and result["eligible"] == len(jobs)
                and "projection_seconds" in result):
            projection_times[2-result["projection_reused"]].append(result["projection_seconds"])
        if result["new"]:
            overhead.append(result["startup"])
        if result["mode"] == "local" and (result["new"] or result["reused"]):
            gap += 1
        elif result["new"]:
            gap = 0
    startup = forecast(overhead) or 1.
    plan = dict(samples=args.samples, device=args.device, until=deadline,
                alignment=json.loads(Path(align).read_bytes()) if align else None)
    rows = json.loads(args.review.read_bytes())["items"] if args.review else []
    regions = defaultdict(list)
    for row in rows:
        v = row["view"]
        if v not in jobs or working_reference(folder, jobs[v]["view"], align)[2] != row["reference"]:
            raise ValueError("review reference changed or unavailable")
        if not row.get("projection") and not args.frozen_cameras:
            raise ValueError("legacy review: verify fixed cameras/settings first, then pass --frozen-cameras")
        regions[v].append(row["box"])
    dispatch_time = time.monotonic()
    dispatch = schedule(jobs, records, regions,
                        args.control, args.event, deadline-start, startup, gap, revision,
                        spent_before=dispatch_time-start)
    # Spend on projecting only when a local pass can actually use it.
    changes = {}
    projection_status = "not_requested"
    if args.objects:
        projection_status = "projection_skipped"
    stats = dict(projection_seconds=0., projection_reused=0, projection_estimate=None)
    local_due = (args.event == "edit" and dispatch["full_seconds"] is not None
                 and dispatch["survey_every"] > gap+1 and dispatch["budget"] > startup)
    cap = projection_cap(dispatch)
    attempted = args.objects and (args.plan_only or (local_due and cap > 0))
    if attempted:
        t0 = time.monotonic()
        # Even a free crop cannot recover a preparation cost above the whole draw cost.
        project = dict(plan, jobs=list(jobs.values()), objects=args.objects,
                       until=deadline if args.plan_only else min(deadline, t0+cap))
        try:
            stamps = (digest(args.before) if args.assets else None, scene_stamp)
            changes = project_pair(binary, (args.before, args.scene), folder, project, jobs,
                                   key([profile, camera_code]), args.assets, stamps, projection_times,
                                   cap, stats, args.plan_only, cold_start=startup)
            if changes is None:
                changes = {}
                projection_status = "skipped_for_cost"
            else:
                write(folder/"regions.json", dict(objects=args.objects, eligible=len(jobs),
                      candidates={v: dict(bounds=boxes, padded=combine(boxes, jobs[v]["size"], True))
                                  for v, boxes in changes.items()}))
                for v, boxes in changes.items():
                    regions[v].extend(boxes)
                projection_status = "projected"
        except TimeoutError:
            # Projected boxes are merged only after both passes complete.
            projection_status = "incomplete_use_review" if regions else "incomplete_use_whole"
        stats["projection_seconds"] = time.monotonic()-t0
    now = time.monotonic()
    decision = dispatch
    if attempted:
        decision = schedule(jobs, records, regions, args.control, args.event,
                            deadline-start, startup, gap, revision, changes, now-start)
    decision.update(stats, projection_status=projection_status)
    selected, done = decision.pop("jobs"), decision.pop("cached")
    plan.update(decision, jobs=selected, until=min(deadline, dispatch_time+dispatch["budget"]))
    write(folder/"plan.json", dict(plan, until=time.time()+plan["until"]-time.monotonic()))
    print(folder, flush=True)
    if args.plan_only:
        print(json.dumps(decision))
        return
    new = []
    t = time.perf_counter()
    completed = launch(binary, args.scene, folder, plan) if selected else []
    wall = time.perf_counter()-t
    if digest(args.scene) != scene_stamp:
        raise ValueError("scene changed during inspection")
    for data in completed:
        i = data["index"]
        j = selected[i]
        v = j["view"]["id"]
        render = folder/f"{i:05d}.png"
        row = dict(data, id=v, revision=revision, render=str(render), sha256=digest(render),
                   camera_key=j["camera_key"], rect=j["rect"], size=j["size"],
                   bucket=bucket(j["size"], j["rect"]), predicted=j["estimate"])
        new.append(row)
        done[v] = row
    full, patches = [], []
    for v, rec in done.items():
        row = dict(jobs[v]["view"], render=rec["render"],
                   projection=key([rec["matrix"], rec["settings"], profile]),
                   render_settings=key([rec["settings"], profile]))
        if rec["rect"]:
            patches.append(dict(row, render_crop=rec["rect"]))
        else:
            full.append(row)
    def export(name, views):
        write(folder/name, dict(parts={}, alignment=align, views=views))
    if full:
        export("working.json", full)
    if patches:
        export("patches.json", patches)
    matched = [r for r in rows if r["view"] in done]
    if matched:
        # Legacy references can be compared only with an explicit fixed-camera assertion.
        current = {v["id"]: v for v in full+patches}
        for r in matched:
            r.setdefault("projection", current[r["view"]]["projection"])
            if args.frozen_cameras:
                r.setdefault("render_settings", current[r["view"]]["render_settings"])
        export("matched.json", [current[v] for v in dict.fromkeys(r["view"] for r in matched)])
        write(folder/"targets.json", dict(items=matched))
    seen = {(r["id"],r["camera_key"]) for r in records if not r["rect"]}
    status = dict(decision, startup=max(0, wall-sum(r["seconds"] for r in new)),
                  timed_out=(folder/"timeout.txt").exists(),
                  prior_only=[v for v, j in jobs.items() if (v, j["camera_key"]) in seen
                              and (v not in done or done[v]["rect"])],
                  eligible=len(jobs), whole=len(full), patches=len(patches), reused=len(done)-len(new),
                  deferred=[v for v in jobs if v not in done or done[v]["rect"]],
                  region_views=list(regions), unmatched=len(rows)-len(matched),
                  elapsed=time.monotonic()-start, render_wall=wall, reserve_left=deadline+args.reserve-time.monotonic())
    result = dict(status, new=new, profile=profile)
    # Keep completed frames even if a fixed-window comparison rejects this revision.
    write(folder/"result.json", result)
    if matched:
        try:
            review(folder/"matched.json", folder/"recheck", recheck=folder/"targets.json")
        except (ValueError, KeyError, OSError) as exc:
            result.update(recheck_error=str(exc), unmatched=len(rows))
            write(folder/"result.json", result)
            raise
        status.update(elapsed=time.monotonic()-start, reserve_left=deadline+args.reserve-time.monotonic())
        write(folder/"result.json", dict(result, **status))
    print(json.dumps({k: len(v) if isinstance(v, list) else v for k, v in status.items()}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("scene", type=Path)
    cli.add_argument("history", type=Path)
    cli.add_argument("--remaining", type=int, required=True, help="seconds left at this checkpoint")
    cli.add_argument("--reserve", type=int, default=300)
    cli.add_argument("--event", choices=["edit", "broad", "final"], default="edit")
    cli.add_argument("--samples", type=int, default=16)
    cli.add_argument("--device", default="CPU")
    cli.add_argument("--blender", default="blender")
    cli.add_argument("--assets", help="external asset revision; omit to disable reuse")
    cli.add_argument("--control")
    cli.add_argument("--review", type=Path)
    cli.add_argument("--frozen-cameras", action="store_true", help="assert legacy reference camera/settings match")
    cli.add_argument("--before", type=Path)
    cli.add_argument("--object", action="append", dest="objects")
    cli.add_argument("--plan-only", action="store_true")
    args = cli.parse_args()
    if args.remaining < 0 or args.reserve < 0 or args.samples < 1 or bool(args.before) != bool(args.objects):
        cli.error("use nonnegative times, positive samples, and pair --before with --object")
    run(args)
