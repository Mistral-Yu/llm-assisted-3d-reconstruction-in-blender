"""Inspect working photo tiles and reconcile a sealed register with photo leads and a reopened scene."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research import check_research as reg
from research.check_research import require
from research.research_context import source_key


def working(cameras):
    assigned = {}
    for c in cameras.values():
        require(c["role"] in {"fit", "review", "test", "heldout"}, "invalid camera role")
        if c["role"] == "fit":
            key = source_key(c["source"])
            require(assigned.setdefault(key, c["group"]) == c["group"],
                    "one photo cannot support different angle groups")
    reserved = {source_key(c["source"]) for c in cameras.values() if c["role"] != "fit"}
    withheld = {c["group"] for c in cameras.values() if c["role"] in {"test", "heldout"}}
    return {k: c for k, c in cameras.items() if c["role"] == "fit"
            and all(reg.present(c[x]) for x in ("source", "group"))
            and source_key(c["source"]) not in reserved and c["group"] not in withheld}


def photo_path(cams, c, photos):
    path = (photos / c["source"]).resolve()
    require(path.is_relative_to(photos.resolve()), "source outside photo folder")
    for other in cams.values():
        if other["role"] != "fit":
            alias = (photos / other["source"]).resolve()
            require(path != alias and not (alias.is_file() and alias.samefile(path)), "reserved source alias")
    return path


def tile(root, view, photos, dest, size):
    from PIL import Image
    cams = reg.tables(root)[3]
    eligible = working(cams)
    require(view in eligible and size >= 128, "expected a working view and tile size >= 128")
    c = eligible[view]
    path = photo_path(cams, c, photos)
    with Image.open(path) as im:
        require(im.size == (int(c["width"]), int(c["height"])), "camera grid mismatch")
        require(im.mode in {"L", "RGB", "RGBA"}, "tiles require L, RGB or RGBA input")
        dest.mkdir(parents=True, exist_ok=False)
        # Advance only while the last crop leaves a strip uncovered.
        def starts(length):
            return range(0, max(1, length - size + size * 3 // 4), size * 3 // 4)
        boxes = {}
        for y in starts(im.height):
            for x in starts(im.width):
                box = [x, y, min(im.width, x + size), min(im.height, y + size)]
                name = f"{x}-{y}.png"
                im.crop(box).save(dest/name)
                boxes[name] = box
    write_json(dest/"tiles.json", dict(view=view, source=c["source"], boxes=boxes))


def write_json(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sealed(root):
    inv = reg.tables(root)[0]
    require((root/"inventory.sha256").read_text().split()[:1] == [reg.checksum(root)],
            "missing or changed seal")
    return inv


def revision(before, inv, merges):
    previous = sealed(before)
    removed = previous.keys() - inv.keys()
    require(isinstance(merges, dict) and set(merges) == removed, "explain every retired ID")
    for key, record in merges.items():
        require(isinstance(record, dict) and record.get("into") in inv and
                reg.present(record.get("reason", "").strip()), f"{key}: require surviving ID and reason")
    # Empty optional columns added by a newer register schema do not revise old items.
    def populated(row):
        return {k: v for k, v in row.items() if v}
    return dict(added=sorted(inv.keys()-previous.keys()), merged=merges,
                changed=sorted(k for k in inv.keys() & previous.keys() if populated(inv[k]) != populated(previous[k])))


def reconcile(inv, parts, scene):
    require(isinstance(scene, list) and all(isinstance(x, str) and x.strip() for x in scene)
            and len(set(scene)) == len(scene), "expected unique scene object names")
    require(isinstance(parts, dict), "expected a parts mapping")
    actual = set(scene)
    owner, stale, linked = {}, {}, set()
    for key, spec in parts.items():
        names = spec.get("objects") if isinstance(spec, dict) else spec
        require(isinstance(names, list), f"{key}: expected objects list")
        for name in names:
            require(isinstance(name, str) and name.strip() and name not in owner,
                    f"{name}: empty or multiply assigned name")
            owner[name] = key
        missing = sorted(set(names) - actual)
        if missing:
            stale[key] = missing
        if names and not missing and key in inv:
            linked.add(key)
    unassigned = sorted(name for name in actual if owner.get(name) not in inv)
    return linked, dict(unassigned=unassigned, unknown_ids=sorted(parts.keys()-inv.keys()),
                        missing_names=stale)


def validate_box(row, fit):
    require(isinstance(row, dict) and row.get("view") in fit, "unknown or reserved view")
    cam = fit[row["view"]]
    box = row.get("box")
    require(isinstance(box, list) and len(box) == 4 and all(type(v) is int for v in box) and
            0 <= box[0] < box[2] <= int(cam["width"]) and
            0 <= box[1] < box[3] <= int(cam["height"]), "invalid native box")
    return box


def draft(root, additions, dest):
    """Copy the register tables into a new, unsealed draft. Never infer identity from a crop."""
    inv = sealed(root)
    require(isinstance(additions, list) and additions, "supply confirmed additions")
    with (root/"inventory.csv").open(encoding="utf-8-sig", newline="") as f:
        fields = next(csv.reader(f))
    for field in "kind exclude_reason outline parent_id relation".split():
        if field not in fields:
            fields.append(field)
    fit = working(reg.tables(root)[3])
    for entry in additions:
        validate_box(entry, fit)
        item = entry["item"]
        require(isinstance(item, dict) and item.keys() <= set(fields)
                and all(isinstance(v, str) and v == v.strip() for v in item.values()),
                "use inventory column names and trimmed string values")
        key = item["object_id"]
        require(reg.present(key) and not any(c.isspace() for c in key) and key not in inv,
                "duplicate or invalid addition ID")
        require(item.get("kind") in {"item","part","group"} and
                all(reg.present(item[k]) for k in ("name","area","variant")) and
                item["priority"] in {"1","2","3"} and reg.token(item["research_required"]) in {"product","observed"},
                "incomplete inventory addition")
        inv[key] = item
    reg.outline_order(inv)
    reg.light_owners(inv)
    dest.mkdir(parents=True, exist_ok=False)
    for path in reg.COLUMNS:
        if path != "inventory.csv":
            (dest/path).parent.mkdir(parents=True, exist_ok=True)
            (dest/path).write_bytes((root/path).read_bytes())
    with (dest/"inventory.csv").open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(inv.values())
    write_json(dest/"additions.json", additions)


def region_cells(cam, box):
    """Approximate native image footprint, independent of pixel dimensions."""
    left, top, right, bottom = box
    xs = [i for i in range(32) if 64*left <= (2*i+1)*int(cam["width"]) < 64*right]
    ys = [i for i in range(32) if 64*top <= (2*i+1)*int(cam["height"]) < 64*bottom]
    return {(x,y) for x in xs for y in ys}


def progress(rounds, fit, inv, baseline):
    """Count discoveries once. A crop is not evidence that its entire view was checked."""
    require(isinstance(rounds, list) and rounds, "expected discovery rounds")
    seen, inspected, results, observations = set(baseline), defaultdict(set), [], []
    for batch in rounds:
        stage = batch["stage"]
        checks, leads = batch["checked"], batch["leads"]
        require(isinstance(stage, str) and stage.strip() and isinstance(checks, list)
                and checks and isinstance(leads, list), "expected stage, checked boxes and leads")
        areas = defaultdict(list)
        fresh = 0
        for region in checks:
            box = validate_box(region, fit)
            cam = fit[region["view"]]
            # Estimate added footprint with a fixed lattice of pixel centers per source.
            # Sub-cell movement and contained crops should not imply survey progress.
            previous = inspected[source_key(cam["source"])]
            cells = region_cells(cam, box)
            fresh += len(cells) >= 16 and len(cells - previous) >= len(cells)/2
            previous.update(cells)
            areas[region["view"]].append(box)
        new, discoveries = set(), set()
        for row in leads:
            l, t, r, b = validate_box(row, fit)
            require(any(x <= l and y <= t and a >= r and c >= b for x,y,a,c in areas[row["view"]]),
                    "sighting outside inspected region")
            oid = row.get("id")
            if "origin" in row:
                require(oid in inv and oid not in seen and row["origin"] in {"discovery","split","rename"},
                        "set origin only on first observation of an added ID")
                if row["origin"] == "discovery":
                    discoveries.add(oid)
            if oid in inv and oid not in seen:
                new.add(oid)
                seen.add(oid)
        observations.extend(leads)
        results.append(dict(stage=stage, new_ids=sorted(new), fresh_regions=fresh,
                            confirmed_discoveries=sorted(discoveries), inspected_regions=len(checks),
                            discoveries_per_region=len(discoveries)/len(checks)))
    return observations, results


def audit(root, observations, scene=None, parts=None, previous=None, merges=None):
    inv, decisions, _, cameras, marks, points = reg.tables(root)
    sealed(root)
    order = reg.outline_order(inv)
    fit = working(cameras)
    groups = defaultdict(set)
    for mark in marks.values():
        cam = fit.get(mark["view"])
        if (cam and mark["object_id"] in inv and reg.valid_mark(mark, cam)
                and points.get(mark["landmark_id"], {}).get("object_id") == mark["object_id"]
                and all(mark[k] == cam[k] for k in ("role", "source", "group"))):
            groups[mark["object_id"]].add(cam["group"])
    checked, history, gaps = None, None, None
    if isinstance(observations, dict):
        checked = observations.get("checked_views")
        if checked is not None:
            require(isinstance(checked, list) and set(checked) <= fit.keys(), "invalid checked views")
        if "rounds" in observations:
            require(previous and "leads" not in observations, "rounds require --previous and per-round leads")
            gaps = observations.get("open_areas")
            require(gaps is None or isinstance(gaps, list), "expected list of open areas")
            observations, history = progress(observations["rounds"], fit, inv, sealed(previous))
        else:
            require(checked is not None, "missing checked views")
            observations = observations["leads"]
    require(isinstance(observations, list), "expected a photo sweep list")
    unmatched, duplicates, regions = [], [], defaultdict(set)
    for row in observations:
        box = validate_box(row, fit)
        view, key = row["view"], row.get("id", "")
        require(isinstance(key, str) and reg.present(row.get("label", "").strip()), "expected ID and label")
        if key not in inv:
            unmatched.append(row)
        else:
            groups[key].add(fit[view]["group"])
        # Equal boxes are a review hint, never an automatic identity decision.
        region = (view, *box)
        if regions[region] and key not in regions[region]:
            duplicates.append(dict(view=view, box=box, ids=sorted(regions[region] | {key})))
        regions[region].add(key)

    lead_views = {r["view"] for r in observations}
    if checked is not None and history is None:
        require(lead_views <= set(checked), "lead outside checked views")
    report = dict(unmatched=unmatched, possible_duplicates=duplicates, scene=None,
                  unchecked_views=None if checked is None else sorted(fit.keys() - set(checked)))
    if previous:
        require(not root.samefile(previous), "use a separate previous register")
        report["revision"] = revision(previous, inv, merges if merges is not None else {})
    else:
        require(merges is None, "merges require --previous")
    require((scene is None) == (parts is None), "supply both scene and parts")
    linked = set()
    if scene is not None:
        linked, report["scene"] = reconcile(inv, parts, scene)
    rows = []
    for key in sorted(inv, key=order.get) if order else inv:
        obj = inv[key]
        kind = obj.get("kind") or ("part" if obj.get("relation") == "part_of" else "unclassified")
        require(kind in {"item", "part", "group", "unclassified"}, f"{key}: invalid kind")
        excluded = obj.get("exclude_reason", "")
        require(not excluded or reg.present(excluded), f"{key}: give a concrete exclusion reason")
        rows.append(dict(id=key, outline=obj.get("outline", ""), name=obj["name"], kind=kind,
                         area=obj["area"], parent=obj.get("parent_id", ""), relation=obj.get("relation", ""),
                         groups=len(groups[key]), exclude_reason=excluded,
                         identity=reg.token(decisions.get(key, {}).get("status", "pending")),
                         scene="unchecked" if scene is None else "linked" if key in linked else "missing"))
    targets = [r["id"] for r in rows if not r["exclude_reason"]]
    report.update(rows=rows, counts=dict(Counter(r["kind"] for r in rows)),
                  no_photo=[k for k in inv if not groups[k]],
                  identification_counts=dict(Counter(r["identity"] for r in rows)),
                  multiple_groups=sum(len(groups[k]) >= 2 for k in inv),
                  targets=len(targets), linked_targets=None if scene is None else len(linked.intersection(targets)),
                  lead_views=sorted(lead_views),
                  fit_views_without_leads=sorted(fit.keys()-lead_views))
    if scene is not None:
        report["scene"].update(missing_targets=sorted(set(targets)-linked),
                               without_photo=sorted(k for k in linked if not groups[k]),
                               excluded_links=sorted(linked-set(targets)))
    if history:
        discovered = {k for batch in history for k in batch["new_ids"]}
        missing = sorted(set(report["revision"]["added"]) - discovered)
        # Never stop automatically. Two fresh passes with no additions can justify less review.
        quiet = len(history) >= 2 and all(not r["new_ids"] and r["fresh_regions"] for r in history[-2:])
        clear = (not missing and not unmatched and not duplicates and not report["no_photo"]
                 and not any((report["scene"] or {}).values()) and not report["unchecked_views"]
                 and gaps == [] and checked is not None and lead_views)
        report["discovery"] = dict(rounds=history, open_areas=gaps,
                                   additions_without_sighting=missing,
                                   cadence="consider_spacing" if quiet and clear else "continue")
    return report


def save(dest, report):
    dest.mkdir(parents=True, exist_ok=False)
    write_json(dest/"report.json", report)
    with (dest/"report.md").open("x", encoding="utf-8") as f:
        f.write("# Inventory review\n\n")
        for field in ("counts", "identification_counts"):
            f.write("- " + ", ".join(f"{k}: {v}" for k, v in report[field].items()) + "\n")
        f.write(f"- Multiple working angle groups: {report['multiple_groups']} / {len(report['rows'])} rows\n")
        f.write(f"- No working photo: {len(report['no_photo'])} rows\n")
        f.write(f"- Unmatched sightings: {len(report['unmatched'])}\n")
        f.write(f"- Possible duplicate regions: {len(report['possible_duplicates'])}\n")
        unchecked = report["unchecked_views"]
        f.write(f"- Unchecked views: {len(unchecked) if unchecked is not None else 'unknown'}\n")
        if "discovery" in report:
            data = report["discovery"]
            for batch in data["rounds"]:
                f.write(f"- {batch['stage']}: {len(batch['new_ids'])} new IDs, {len(batch['confirmed_discoveries'])} confirmed discoveries, {batch['fresh_regions']} fresh regions\n")
            f.write(f"- Review cadence: {data['cadence']}\n")
            f.write(f"- Open areas: {data['open_areas']}\n")
            f.write(f"- Additions without sighting: {data['additions_without_sighting']}\n")
        if report["scene"] is None:
            f.write("- Scene not checked\n")
        else:
            f.write(f"- Linked targets: {report['linked_targets']} / {report['targets']} rows\n")
            for k, v in report["scene"].items():
                f.write(f"- {k.replace('_', ' ')}: {len(v)}\n")
        f.write("\n[Inventory](inventory.md) · [Photo leads](unmatched.csv) · [Details](report.json)\n")
        f.write("\nLinks measure name correspondence only. Neither scene completeness nor detection recall is known.\n")
    with (dest/"inventory.md").open("x", encoding="utf-8") as f:
        fields = list(report["rows"][0])
        f.write("# Inventory\n\nScene links check names only. Groups count working photo angles.\n\n")
        f.write("| " + " | ".join(fields) + " |\n|" + "---|" * len(fields) + "\n")
        for row in report["rows"]:
            values = [str(row[k]).replace("|", "\\|").replace("\n", " ") for k in fields]
            f.write("| " + " | ".join(values) + " |\n")
    with (dest/"unmatched.csv").open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["view", "box", "label", "id"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(report["unmatched"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("research/register"))
    cli.add_argument("--out", type=Path, required=True)
    commands = cli.add_subparsers(dest="action", required=True)
    tiles = commands.add_parser("tiles")
    tiles.add_argument("view")
    tiles.add_argument("photos", type=Path)
    tiles.add_argument("--size", type=int, default=1024)
    commands.add_parser("draft").add_argument("additions", type=Path)
    review = commands.add_parser("audit")
    review.add_argument("sweep", type=Path)
    for arg in ("scene", "parts", "previous", "merges"):
        review.add_argument("--" + arg, type=Path)
    args = cli.parse_args()
    if args.action == "draft":
        draft(args.root, read(args.additions), args.out)
        return 0
    if args.action == "tiles":
        tile(args.root, args.view, args.photos, args.out, args.size)
        return 0
    require(bool(args.scene) == bool(args.parts), "supply both scene and parts")
    scene = read(args.scene) if args.scene else None
    parts = read(args.parts) if args.parts else None
    if args.scene:
        require(isinstance(scene, list) and isinstance(parts, dict), "expected scene array and mapping")
    if isinstance(parts, dict) and isinstance(parts.get("parts"), dict) and "objects" not in parts["parts"]:
        parts = parts["parts"]
    report = audit(args.root, read(args.sweep), scene,
                   parts, args.previous, read(args.merges) if args.merges else None)
    save(args.out, report)
    gaps = (not report["lead_views"] or report["unchecked_views"] or report["unmatched"] or report["possible_duplicates"]
            or report["no_photo"] or any((report["scene"] or {}).values()))
    discovery = report.get("discovery", {})
    return 1 if gaps or discovery.get("open_areas") or discovery.get("additions_without_sighting") else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, TypeError, KeyError, ValueError, AttributeError, csv.Error) as exc:
        print(f"Inventory error: {exc}", file=sys.stderr)
        sys.exit(2)
