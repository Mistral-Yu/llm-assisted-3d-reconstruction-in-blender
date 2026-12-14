"""Check item evidence before blockout, detailing or lighting review, offline.

Read only unless --init or --init-lighting creates a new directory or --seal creates its first
inventory hash. Exit 0 for complete selected records, 1 for holds, 2 for
structural errors. See references/subject-register.md for the data contract.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

COLUMNS = {
    "inventory.csv": "object_id name area priority research_required variant",
    "decisions.csv": "object_id status hypothesis search_notes sources support limitation dimension_basis dimensions action next_check conflict identity_proof",
    "sources.csv": "source_id object_ids title url locator evidence use",
    "data/cameras.csv": "view source role group width height",
    "data/photo-points.csv": "observation_id object_id landmark_id view source role group px py x0 y0 x1 y1",
    "data/landmarks.csv": "landmark_id object_id description method basis status note x_m y_m z_m max_error_px best_acute_angle_deg rms_if_2px_mm",
}
# Optional in existing registers. New inventories include it in the sealed file.
LIGHTING = {
    "inventory.csv": "light_id landmark_id state state_basis orientation extent confidence",
    "specifications.csv": "object_id kind count count_basis search profile source_id flux_lm cct_k distribution basis",
    "rig.csv": "light_id mode control objects settings basis validation",
}
# The initial working records used Japanese controlled values. Free text can use any language.
ALIASES = dict(zip(
    "製品 現物 型番確認 候補 特定できず 現物照合 未調査 調査中 再調査 支持 比較 棄却 未照合 該当なし 資料と現物 現物推定 比率・未測 仮定 なし 要注意".split(),
    "product observed identified candidate unresolved observed pending researching revisit supports comparison rejected unchecked no_match checked measured unmeasured assumed none caution".split(),
))
EMPTY = set("- — ー 未定 未記入 未調査 なし 不明 ? ？ ... todo tbd n/a null none unknown pending".split())


def present(value):
    return bool(value) and value.casefold() not in EMPTY


def has_value(text):
    # Reject isolated counts, page numbers, all-zero and non-finite placeholders.
    # The meaning, units and measured endpoints still need a human/evidence check.
    if re.search(r"(?i)(?<![a-z])(?:nan|inf(?:inity)?|invalid|tbd|todo)(?![a-z])|∞", text):
        return False
    units = r"(?:[µμu]m|mm|cm|km|m|inches|inch|in|feet|foot|ft|yd|px|deg|rad|°|%|mm²|㎜|ミリ|センチ|メートル|度|倍|:|：)"
    pattern = r"(?<![a-zA-Z0-9.])[-+−]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][-+]?\d+)?"
    for token_ in re.finditer(pattern, text):
        suffix = text[token_.end():].lstrip()
        if re.match(units + r"(?![A-Za-z])", suffix, re.I):
            value = float(token_[0].replace(",", ".").replace("−", "-"))
            if math.isfinite(value) and value != 0:
                return True
    return False


def token(value):
    return ALIASES.get(value, value)


def require(test, message):
    if not test:
        raise ValueError(message)


def tables(root, columns=COLUMNS):
    result = []
    for name, fields in columns.items():
        with (root/name).open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, strict=True)
            header = reader.fieldnames or []
            key = fields.split()[0]
            require(len(header) == len(set(header)) and set(fields.split()) <= set(header),
                    f"{name}: missing or duplicate columns")
            rows = {}
            for line, raw in enumerate(reader, 2):
                require(None not in raw and None not in raw.values(), f"{name}:{line}: column count")
                row = {k: v.strip() for k, v in raw.items()}
                ident = row[key]
                require(present(ident) and not re.search(r"\s", ident) and ident not in rows,
                        f"{name}:{line}: invalid or duplicate {key} {ident!r}")
                rows[ident] = row
            result.append(rows)
    return result


def init(root, lighting=False):
    root.mkdir(parents=True, exist_ok=False)
    if lighting:
        for folder in ("references", "photometry"):
            (root/folder).mkdir()
        columns = LIGHTING
    else:
        (root/"data").mkdir()
        columns = dict(COLUMNS)
        columns["inventory.csv"] += " light_ids outline parent_id relation kind exclude_reason"
    for name, fields in columns.items():
        with (root/name).open("x", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerow(fields.split())


def checksum(root):
    return hashlib.sha256((root/"inventory.csv").read_bytes()).hexdigest()


def outline_order(inv):
    """Validate optional display paths independently of stable research IDs."""
    if not any(row.get(k) for row in inv.values() for k in ("outline", "parent_id", "relation")):
        return {}
    paths = {}
    for oid, row in inv.items():
        number = row.get("outline", "")
        require(re.fullmatch(r"[1-9][0-9]*(?:-[1-9][0-9]*)*", number),
                f"{oid}: expected outline like 1 or 1-2")
        require(number not in paths, f"{oid}: duplicate outline {number}")
        paths[number] = oid
    for number, oid in paths.items():
        prefix = number.rpartition("-")[0]
        parent, relation = (inv[oid].get(k, "") for k in ("parent_id", "relation"))
        if prefix:
            require(parent and paths.get(prefix) == parent, f"{oid}: parent_id must match outline {prefix}")
            require(relation in {"part_of", "mounted_on", "on", "inside", "under", "near"},
                    f"{oid}: specify the relationship to {parent}")
        else:
            require(not parent and not relation, f"{oid}: root must have empty parent_id and relation")
    return {oid: tuple(map(int, number.split("-"))) for number, oid in paths.items()}


def seal(root):
    inv = tables(root)[0]
    require(inv, "An empty inventory cannot be sealed")
    for oid, row in inv.items():
        require(row["priority"] in ("1", "2", "3") and token(row["research_required"]) in {"product", "observed"}
                and all(present(row[k]) for k in ("area", "name", "variant")), f"{oid}: finish inventory fields")
    light_owners(inv)
    outline_order(inv)
    with (root/"inventory.sha256").open("x", encoding="utf-8") as f:
        f.write(checksum(root)+"  inventory.csv\n")


def reference_exists(root, url):
    try:
        u = urlsplit(url)
        if u.scheme in {"http", "https"}:
            return bool(u.hostname) and not any(c.isspace() for c in url) and u.port != 0
        if u.scheme or u.netloc or not u.path or Path(u.path).is_absolute():
            return False
        path = (root/u.path).resolve()
        return path.is_relative_to(root.resolve()) and path.is_file()
    except (ValueError, OSError, RuntimeError):
        return False


def inspect_decision(root, oid, part, decision, refs, stage, errors):
    status = token(decision["status"])
    if status in {"pending", "researching", "revisit"}:
        errors.append("complete investigation" if status != "revisit" else "resolve new evidence")
        return
    if status not in {"identified", "candidate", "unresolved", "observed"}:
        errors.append("invalid status")
        return
    for key in ("hypothesis", "support", "limitation", "dimensions", "action", "next_check"):
        if not present(decision[key]):
            errors.append("missing "+key)
    if token(decision["conflict"]) != "none":
        errors.append("resolve conflict or reopen")
    route = token(part["research_required"])
    if (route == "observed") != (status == "observed"):
        errors.append("research route conflicts with identification")
    basis = token(decision["dimension_basis"])
    if basis in {"checked", "measured"}:
        if not has_value(decision["dimensions"]):
            errors.append("record a nonzero measurement with units or a ratio")
    elif basis not in {"unmeasured", "assumed"}:
        errors.append("invalid dimension basis")
    elif stage != "blockout":
        errors.append("measure the feature before detail")
    if status == "identified" and not present(decision["identity_proof"]):
        errors.append("identified without discriminating evidence")
    selected = decision["sources"].split()
    uses = set()
    for sid in selected:
        src = refs.get(sid)
        if not src or oid not in src["object_ids"].split():
            errors.append(f"{sid}: source does not cover item")
            continue
        use = token(src["use"])
        if use not in {"supports", "comparison", "rejected", "unchecked", "no_match"}:
            errors.append(f"{sid}: invalid use")
        if not all(present(src[k]) for k in ("title", "locator", "evidence")):
            errors.append(f"{sid}: record title, page or search location, and evidence")
        if use == "no_match":
            if status != "unresolved":
                errors.append(f"{sid}: failed search cannot establish an identity")
        elif not reference_exists(root, src["url"]):
            errors.append(f"{sid}: invalid URL or missing local source")
        uses.add(use)
    if route == "product":
        if not present(decision["search_notes"]):
            errors.append("record the product search or supplied drawing")
        if not uses - {"unchecked"}:
            errors.append("review a source or document an inconclusive search")
        if status in {"identified", "candidate"} and "supports" not in uses:
            errors.append("no supporting source")
    if basis == "checked" and not uses.intersection({"supports", "comparison"}):
        errors.append("no reference for checked dimensions")


def valid_mark(r, cam):
    try:
        x, y, l, t, a, b = [float(r[k]) for k in ("px", "py", "x0", "y0", "x1", "y1")]
        return (all(math.isfinite(v) for v in (x, y, l, t, a, b)) and
                0 <= l <= x < a <= int(cam["width"]) and 0 <= t <= y < b <= int(cam["height"]))
    except (ValueError, OverflowError):
        return False


def landmark_ok(row, groups):
    mode = row["method"]
    if not all(present(row[k]) for k in ("description", "basis", "status")):
        return False
    xyz = [row[k+"_m"] for k in "xyz"]
    stats = [row[k] for k in ("max_error_px", "best_acute_angle_deg", "rms_if_2px_mm")]
    if mode == "P":
        return not any(xyz+stats) and present(row["note"])
    try:
        if not all(math.isfinite(float(v)) for v in xyz):
            return False
        if mode in {"S", "H"}:
            return not any(stats) and present(row["note"])
        if mode != "T" or len(groups) < 2:
            return False
        e, a, r = map(float, stats)
        return (all(map(math.isfinite, (e, a, r))) and e >= 0 and 0 < a <= 90 and r >= 0 and
                (token(row["status"]) != "caution" or present(row["note"])))
    except (ValueError, OverflowError):
        return False


def light_owners(inv):
    owners = {}
    for oid, row in inv.items():
        for lid in row.get("light_ids", "").split():
            require(present(lid) and lid not in owners, f"{oid}: invalid or duplicate light ID {lid}")
            owners[lid] = oid
    return owners


def inspect_lighting(root, directory, inv, points, point_groups, pixels, decisions, refs, stage, issues):
    owners = light_owners(inv)
    if not owners and stage != "rig" and directory is None:
        return
    require(owners, "declare light_ids in the subject inventory before checking lighting")
    families = set(owners.values())
    try:
        lights, specs, rig = tables(directory or root.parent/"lighting", LIGHTING)
    except FileNotFoundError as e:
        for oid in families:
            issues[oid].append(f"missing lighting table {Path(e.filename).name}")
        return
    require(lights.keys() <= owners.keys() and rig.keys() <= owners.keys(), "unlisted light ID")
    require(specs.keys() <= families, "unlisted lighting family")
    observations = {}
    controls = {}
    for oid in sorted(families):
        spec = specs.get(oid)
        err = issues[oid]
        if not spec:
            err.append("missing lighting specifications")
            continue
        kind = spec["kind"]
        if kind not in {"fixture", "emissive", "daylight", "inferred"}:
            err.append("invalid source kind")
        if kind == "fixture" and token(inv[oid]["research_required"]) != "product":
            err.append("research the fixture as a product")
        if spec["count"] != str(len(inv[oid]["light_ids"].split())) or not present(spec["count_basis"]):
            err.append("reconcile source count with sealed IDs and photo evidence")
        if kind == "fixture":
            if not present(spec["search"]) or spec["profile"] not in {"matched", "unavailable", "unverified"}:
                err.append("document photometry search and profile decision")
            if spec["profile"] == "matched":
                sid = spec["source_id"]
                decision = decisions.get(oid, {})
                if (token(decision.get("status")) != "identified" or
                        sid not in decision.get("sources", "").split() or
                        token(refs.get(sid, {}).get("use")) != "supports"):
                    err.append("matched profile needs an identified variant and supporting source")
            for field in ("flux_lm", "cct_k"):
                if spec[field]:
                    try:
                        value = float(spec[field])
                        if not math.isfinite(value) or value <= 0:
                            raise ValueError
                    except ValueError:
                        err.append(f"invalid {field}, leave unknown values blank")
            if not present(spec["distribution"]) or not present(spec["basis"]):
                err.append("record distribution and basis or explain missing specifications")
    for lid, oid in owners.items():
        row = lights.get(lid)
        err = issues[oid]
        if not row:
            err.append(f"{lid}: missing physical source")
            continue
        pid = row["landmark_id"]
        if points.get(pid, {}).get("object_id") != oid:
            err.append(f"{lid}: link a landmark from this family")
        elif len(point_groups[pid]) < (1 if stage == "blockout" else 2):
            err.append(f"{lid}: insufficient working groups for {pid}")
        # A renamed copy of the same observations cannot establish a second fixture.
        if pid in pixels:
            signature = frozenset(pixels[pid])
            observations.setdefault(signature, []).append(lid)
        if row["state"] not in {"on", "off", "uncertain", "variable"}:
            err.append(f"{lid}: record observed state")
        for key in ("state_basis", "orientation", "extent", "confidence"):
            if not present(row[key]):
                err.append(f"{lid}: missing {key}")
        if stage != "rig":
            continue
        setup = rig.get(lid)
        if not setup:
            err.append(f"{lid}: missing rig record")
            continue
        mode = setup["mode"]
        if mode not in {"individual", "group", "fixed", "off"}:
            err.append(f"{lid}: unresolved rig mode")
        if (row["state"] == "off" and mode != "off") or (row["state"] == "on" and mode == "off"):
            err.append(f"{lid}: check off state against rig")
        for key in ("objects", "settings", "basis", "validation"):
            if not present(setup[key]):
                err.append(f"{lid}: missing rig {key}")
        key = setup["control"]
        if mode in {"individual", "group"}:
            if not present(key):
                err.append(f"{lid}: name the power control")
            else:
                controls.setdefault(key, []).append((lid, mode))
    for ids in observations.values():
        if len(ids) > 1:
            for lid in ids:
                issues[owners[lid]].append(f"{lid}: use a distinct landmark, identical photo evidence for {', '.join(ids)}")
    for key, members in controls.items():
        if len(members) > 1 and any(mode == "individual" for _, mode in members):
            for lid, _ in members:
                issues[owners[lid]].append(f"{lid}: individual control {key} is shared")


def check(root, item=None, stage="blockout", retrospective=False, lighting=None):
    inv, decisions, refs, cameras, marks, points = tables(root)
    require(inv, "empty inventory")
    stamp = (root/"inventory.sha256").read_text(encoding="utf-8").split()
    require(stamp and checksum(root) == stamp[0], "inventory changed: review additions, removals and edits before resealing")
    order = outline_order(inv)
    require(item is None or item in inv, f"unknown item {item}")
    require(decisions.keys() <= inv.keys(), "decisions outside inventory")
    for sid, ref in refs.items():
        owners = ref["object_ids"].split()
        require(owners and set(owners) <= inv.keys(), f"{sid}: missing or unknown source owner")
    groups = {oid: set() for oid in inv}
    issues = {oid: [] for oid in inv}
    point_groups = {pid: set() for pid in points}
    allowed = {"fit", "review"} if retrospective else {"fit"}
    seen, marked = set(), set()
    pixels = {}
    for mid, mark in marks.items():
        oid, pid, view = (mark[k] for k in ("object_id", "landmark_id", "view"))
        require(oid in inv, f"{mid}: mark outside inventory")
        err, cam, point = issues[oid], cameras.get(view), points.get(pid)
        if not point or point["object_id"] != oid or mark.get("method", point["method"]) != point["method"]:
            err.append(f"{mid}: missing or inconsistent point")
            continue
        if not cam or any(not present(cam[k]) or cam[k] != mark[k] for k in ("source", "role", "group")):
            err.append(f"{mid}: check camera, group and split")
            continue
        if not valid_mark(mark, cam):
            err.append(f"{mid}: check native pixel and crop")
            continue
        if (pid, view) in seen:
            err.append(f"{mid}: duplicate observation")
        seen.add((pid, view))
        marked.add(pid)
        if cam["role"] in allowed:
            groups[oid].add(cam["group"])
            point_groups[pid].add(cam["group"])
            pixels.setdefault(pid, set()).add((cam["source"], float(mark["px"]), float(mark["py"])))
        elif cam["role"] not in {"review", "test", "heldout"}:
            err.append(f"{mid}: invalid role")
    for pid, point in points.items():
        oid = point["object_id"]
        require(oid in inv, f"{pid}: point outside inventory")
        if pid not in marked or not landmark_ok(point, point_groups[pid]):
            issues[oid].append(f"{pid}: check observation, method, units, views or uncertainty")
    if stage == "rig" and item is not None:
        require(inv[item].get("light_ids"), f"{item}: no declared lights for rig check")
    inspect_lighting(root, lighting, inv, points, point_groups, pixels, decisions, refs, stage, issues)
    rows = []
    for oid, part in inv.items():
        if item is not None and oid != item:
            continue
        errors = issues[oid]
        n = len(groups[oid])
        if not n or (stage != "blockout" and n < 2):
            errors.append("no working observation" if not n else "check a second working group")
        if (part["priority"] not in {"1", "2", "3"} or token(part["research_required"]) not in {"product", "observed"}
                or not all(present(part[k]) for k in ("name", "area", "variant"))):
            errors.append("invalid inventory row")
        decision = decisions.get(oid)
        if decision:
            inspect_decision(root, oid, part, decision, refs, stage, errors)
        else:
            errors.append("no decision")
        rows.append(dict(object_id=oid, name=part["name"], priority=part["priority"],
                         status=token(decision["status"]) if decision else "pending", groups=n,
                         ready=not errors, issues=errors, next_check=decision["next_check"] if decision else "record decision"))
        if order:
            rows[-1].update(outline=part["outline"], parent_id=part.get("parent_id", ""),
                            relation=part.get("relation", ""))
    rows.sort(key=lambda r: (r["priority"], r["status"] != "revisit", r["object_id"]))
    holds = [r for r in rows if not r["ready"]]
    if order:
        rows.sort(key=lambda r: order[r["object_id"]])
    return dict(stage=stage, mode="retrospective" if retrospective else "production",
                total=len(rows), ready=len(rows)-len(holds), blocked=len(holds),
                next=holds[0]["object_id"] if holds else None, items=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("research/register"))
    p.add_argument("--item", help="check one object_id")
    p.add_argument("--stage", choices=("blockout", "detail", "rig"), default="blockout")
    p.add_argument("--retrospective", action="store_true", help="also count review observations")
    p.add_argument("--lighting", type=Path, help="lighting directory (default: sibling of register)")
    p.add_argument("--json", action="store_true")
    outputs = p.add_mutually_exclusive_group()
    outputs.add_argument("--next", action="store_true", help="show first outstanding row")
    outputs.add_argument("--all", action="store_true", help="also show ready rows in text output")
    actions = p.add_mutually_exclusive_group()
    actions.add_argument("--init", type=Path, metavar="NEW_DIR", help="create new blank tables")
    actions.add_argument("--init-lighting", type=Path, metavar="NEW_DIR", help="create blank lighting tables")
    actions.add_argument("--seal", action="store_true", help="record inventory hash once")
    args = p.parse_args()
    try:
        if args.init_lighting is not None:
            init(args.init_lighting, lighting=True)
            print(json.dumps({"created": str(args.init_lighting)}))
            return 0
        if args.init is not None:
            init(args.init)
            print(json.dumps({"created": str(args.init)}))
            return 0
        if args.seal:
            seal(args.root)
            print(json.dumps({"sealed": str(args.root)}))
            return 0
        result = check(args.root, args.item, args.stage, args.retrospective, args.lighting)
        if args.next:
            result["items"] = [r for r in result["items"] if r["object_id"] == result["next"]]
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"{result['mode']} {args.stage}: {result['ready']}/{result['total']} documented, {result['blocked']} open")
            for r in result["items"]:
                if args.item or args.all or not r["ready"]:
                    label = f"{r['outline']} {r['object_id']}" if "outline" in r else r["object_id"]
                    print(label, r["name"], r["status"], " / ".join(r["issues"]) or "documented", "→", r["next_check"])
        return 1 if result["blocked"] else 0
    except (OSError, ValueError, csv.Error, OverflowError) as e:
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    # A redirected Windows console may lack glyphs for names and the arrow.
    # JSON uses the default ASCII escapes for lossless decoding across pipes.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main())
