"""Choose a small batch of complementary photos from a working inventory."""

import argparse
from itertools import combinations
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cameras.view_coverage import inventory, load_tracks


def _best_batch(space, used, room, weight, focus, pool=None):
    seen, paired = space.support(used)
    allowed = set(range(len(space.keys))) if focus is None else focus
    single = allowed - seen
    double = allowed - paired
    available = {i for i, name in enumerate(space.ids) if name not in used and (pool is None or i in pool)}
    matches = {i: set() for i in available}
    candidates = set()
    for (i, j), cells in space.pairs.items():
        if i in available and j in available:
            if room >= 2 and not double.isdisjoint(cells):
                candidates.add((i, j))
        elif i in available and space.ids[j] in used:
            matches[i].update(cells & double)
        elif j in available and space.ids[i] in used:
            matches[j].update(cells & double)
    novel = {i: space.views[i] & single for i in available}

    def score(batch):
        first = set().union(*(novel[i] for i in batch))
        second = set().union(*(matches[i] for i in batch))
        if len(batch) == 2:
            second.update(space.pairs.get(batch, set()) & double)
        return weight * len(first) + len(second), len(first), len(second)

    ranked = sorted(available, key=lambda i: (-score((i,))[0], i))
    if not ranked:
        return None
    best = (ranked[0],)
    value = score(best)
    # Compare actual matched pairs with two independently useful cameras.
    if room >= 2:
        candidates.update(combinations(sorted(ranked[:12]), 2))
        for pair in sorted(candidates):
            trial = score(pair)
            if trial > value:
                best, value = pair, trial
    if not value[0]:
        return None
    return dict(views=[space.ids[i] for i in best], new_cells=value[1],
                new_paired_cells=value[2], reason="track_support")


def select(active, space, count, stage="balanced", region=None, *, target=None, margin=.01,
           zone=None, propagate=False):
    if count < 0:
        raise ValueError("negative view budget")
    used = {k for k, v in active.items() if v.get("inspected")}
    if sum(v is not None for v in (target, region, zone)) + bool(propagate) > 1:
        raise ValueError("choose one spatial focus")
    if target is not None:
        from inspection.target_views import targeted
        return targeted(space, used, target, count, margin)
    focus = pool = linked = None
    if propagate:
        from inspection.coverage_plan import frontier
        linked = frontier(space, used)
        pool = set(linked)
        focus = set(range(len(space.keys)))
    if zone is not None:
        from inspection.coverage_plan import zone_focus
        pool, focus = zone_focus(space, zone)
        used.intersection_update(space.ids[i] for i in pool)
    if region is not None:
        if space is None or len(region) != 3:
            raise ValueError("regional selection requires a track grid and three indices")
        focus = {i for i, key in enumerate(space.keys)
                 if all(-1 <= int(c)-r*space.block <= space.block for c, r in zip(key, region))}
        if not any(tuple((key // space.block).tolist()) == tuple(region) for key in space.keys):
            raise ValueError("region has no supported cells")
    checked = used.copy()
    batches = []
    # Preserve a scarce observation of a named subject even on textureless surfaces.
    if count >= 3 and focus is None and space is not None:
        known = {s for k in used for s in active[k].get("subjects", [])}
        gain = {k: len(set(active[k].get("subjects", [])) - known)
                for k in sorted(active.keys() - used)}
        if any(gain.values()):
            key = max(gain, key=gain.get)
            batches.append(dict(views=[key], reason="uninspected_subject"))
            used.add(key)
            count -= 1
    while count > 0:
        choice = None
        if space and len(space.keys):
            weight = {"survey": 2.0, "balanced": .65, "shape": .35}[stage]
            choice = _best_batch(space, used, count, weight, focus, pool)
        if not choice:
            if focus is not None:
                break
            # The photo inventory also covers weak or absent SfM. Do not claim
            # pixel alignment or triangulation for this qualitative fallback.
            labels = {s for k in used for s in active[k].get("subjects", [])}
            groups = {active[k].get("group") for k in used}
            def rank(k):
                v = active[k]
                return (len(set(v.get("subjects", [])) - labels),
                        int(bool(v.get("group")) and v["group"] not in groups))
            remaining = sorted(active.keys() - used)
            if not remaining:
                break
            k = max(remaining, key=rank)
            if not any(rank(k)) and (used or len(remaining) > 1):
                break
            choice = dict(views=[k], reason="visual_inventory")
        batches.append(choice)
        used.update(choice["views"])
        count -= len(choice["views"])
    if focus is not None and checked:
        from inspection.coverage_plan import comparison_anchors
        anchors = comparison_anchors(space, checked, [k for b in batches for k in b["views"]],
                                     linked, None if propagate else focus)
        for b in batches:
            b["anchors"] = {k: anchors[k] for k in b["views"] if k in anchors}
    return batches


def inspection_rounds(active, stream):
    """Each line is a complete snapshot of checked working IDs."""
    for line in stream:
        ids = json.loads(line)
        if (not isinstance(ids, list) or not all(isinstance(k, str) for k in ids)
                or len(set(ids)) != len(ids) or set(ids) - active.keys()):
            raise ValueError("expected distinct working view IDs")
        checked = set(ids)
        yield {k: dict(v, inspected=k in checked) for k, v in active.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--add", type=int, required=True)
    parser.add_argument("--rounds", action="store_true",
                        help="read one JSON array of inspected IDs per stdin line, reusing fixed inputs")
    parser.add_argument("--stage", choices=["survey", "balanced", "shape"], default="balanced")
    spatial = parser.add_mutually_exclusive_group()
    spatial.add_argument("--propagate", action="store_true",
                         help="extend from inspected cameras using shared observations")
    spatial.add_argument("--region", type=int, nargs=3)
    spatial.add_argument("--target", type=float, nargs=3, action="append", metavar=("X", "Y", "Z"),
                         help="source-frame XYZ; repeat for points that must fit together")
    spatial.add_argument("--zone", help="zone ID from the same working coverage audit")
    parser.add_argument("--margin", type=float, default=.01, help="fraction inside each image edge")
    args = parser.parse_args()
    try:
        data, active = inventory(args.inventory)
        space = load_tracks(args.inventory, data, active)
        if args.target and space is not None:
            from inspection.target_views import load_projections
            space.projections = load_projections(args.inventory, data, active, space.ids)
        rounds = inspection_rounds(active, sys.stdin) if args.rounds else (active,)
        for current in rounds:
            batches = select(current, space, args.add, args.stage, args.region,
                             target=args.target, margin=args.margin, zone=args.zone, propagate=args.propagate)
            print(json.dumps(dict(batches=batches, working=len(active)),
                             indent=None if args.rounds else 2, allow_nan=False), flush=True)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
