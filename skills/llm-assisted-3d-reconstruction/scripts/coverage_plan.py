"""Plan overlapping photo checks from common tracks and marginal coverage gains."""

from collections import defaultdict
from decimal import Decimal
from heapq import heapify, heappop, heappush
from math import ceil

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components


def _links(space):
    """Compare observation sets, independent of scene units and camera spacing."""
    options = space.planning
    if not isinstance(options, dict):
        raise ValueError("planning must be an object")
    threshold = options.get("overlap", .05)
    minimum = options.get("shared_tracks", 5)
    if not 0 < threshold <= 1 or type(minimum) is not int or minimum < 1:
        raise ValueError("invalid observation link settings")
    # Geometry and tracks belong to one immutable inventory snapshot.
    key = (minimum, threshold)
    if getattr(space, "_link_key", None) == key:
        return space._link_graph
    n = len(space.ids)
    # A ubiquitous feature is weak evidence for joining two local neighborhoods.
    rows = [t for t in space.tracks if len(t) <= 64]
    if not rows:
        return csr_matrix((n, n))
    lengths = np.fromiter(map(len, rows), dtype=np.int64)
    indices = np.concatenate(rows)
    matrix = csr_matrix((np.ones(len(indices), dtype=np.int32), indices,
                         np.r_[0, lengths.cumsum()]), shape=(len(rows), n))
    common = (matrix.T @ matrix).tocoo()
    support = np.maximum(1, matrix.getnnz(axis=0)).astype(float)
    similarity = common.data / np.sqrt(support[common.row] * support[common.col])
    keep = (common.row < common.col) & (common.data >= minimum) & (similarity >= threshold)
    upper = csr_matrix((similarity[keep], (common.row[keep], common.col[keep])), shape=(n, n))
    space._link_graph = upper + upper.T
    space._link_key = key
    return space._link_graph


def frontier(space, inspected):
    """Link each proposed camera directly to a checked view, never a speculative step."""
    if space is None:
        raise ValueError("propagation requires registered tracks")
    checked = [i for i, name in enumerate(space.ids) if name in inspected]
    if not checked:
        raise ValueError("inspect an overview first and mark it inspected")
    links = _links(space)
    result = {}
    for i in checked:
        row = links.getrow(i)
        for j, strength in zip(row.indices, row.data):
            if space.ids[j] in inspected or space.views[j].isdisjoint(space.views[i]):
                continue
            if j not in result or strength > result[j]["overlap"]:
                result[int(j)] = dict(anchor=space.ids[i], overlap=float(strength))
    return result


def comparison_anchors(space, checked, proposed, linked=None, focus=None):
    """Describe direct comparisons against the checked set, never a proposed chain."""
    if not checked or not proposed:
        return {}
    if linked is None:
        linked = frontier(space, checked)
    graph = _links(space)
    index = {k: i for i, k in enumerate(space.ids)}
    known = {index[k] for k in checked if k in index}
    paired = set().union(*(cells for (i, j), cells in space.pairs.items()
                           if i in known and j in known))
    def gain_for(i, j):
        cells = space.pairs.get(tuple(sorted((i, j))), set())
        if focus is not None:
            cells = cells & focus
        return len(cells - paired)

    results = {}
    for name in proposed:
        i = index[name]
        row = dict(linked.get(i, {}))
        best = (0, 0., 0)
        links = graph.getrow(i)
        for j, overlap in zip(links.indices, links.data):
            if j not in known:
                continue
            best = max(best, (gain_for(i, int(j)), float(overlap), -int(j)))
        if not best[0]:
            # Some long tracks support a ray pair but cannot establish a
            # reliable overlap link. Only offer that pair for visual review.
            for j in known:
                best = max(best, (gain_for(i, j), 0., -j))
        gain, strength, neg_index = best
        row["new_paired_cells"] = gain
        if gain and space.ids[-neg_index] != row.get("anchor"):
            row["shape_anchor"] = space.ids[-neg_index]
            if strength:
                row["shape_overlap"] = strength
            else:
                row["weak_shape_link"] = True
        results[name] = row
    return results


def _groups(space):
    edges = _links(space)
    _, labels = connected_components(edges, directed=False)
    groups = defaultdict(set)
    for i, group in enumerate(labels):
        groups[group].add(i)
    pools = [ids for ids in groups.values() if len(ids) > 1]
    return pools, set(range(len(space.ids))).difference(*pools), edges.nnz // 2


def adjacent_views(space, left, right, axis, pool, lookup):
    """Require a common observer of neighboring cells across a cut."""
    adjacent = []
    for i in left:
        key = space.keys[i].tolist()
        key[axis] += 1
        for u in (-1, 0, 1):
            for v in (-1, 0, 1):
                k = key.copy()
                k[(axis+1) % 3] += u
                k[(axis+2) % 3] += v
                j = lookup.get(tuple(k))
                if j in right:
                    adjacent.append((i, j))
    return [space.ids[c] for c in sorted(pool)
            if any(i in space.views[c] and j in space.views[c] for i, j in adjacent)]


def _growth(space, pool, cells, budget, target=1., min_gain_ratio=0.):
    """Greedy maximum coverage. Scores only decrease, so refresh leaders lazily."""
    remaining = set(cells)
    heap = [(-len(space.views[i] & remaining), i) for i in pool]
    heapify(heap)
    first = -heap[0][0] if heap else 0
    probes, coverage = [], []
    while heap and remaining and len(probes) < budget:
        bound, i = heappop(heap)
        gain = len(space.views[i] & remaining)
        if gain < -bound:
            heappush(heap, (-gain, i))
            continue
        total = (len(cells) - len(remaining) + gain) / len(cells)
        if not gain or (gain / first < min_gain_ratio and total < target):
            break
        remaining.difference_update(space.views[i])
        probes.append(space.ids[i])
        coverage.append(total)
        if total >= target:
            break
    return probes, coverage


def _tree(space):
    options = space.planning
    if not isinstance(options, dict):
        raise ValueError("planning must be an object")
    budget = options.get("probe_views", 8)
    depth = options.get("max_depth", 3)
    target = options.get("coverage", .90)
    if (not 0 < target <= 1
            or type(budget) is not int or not 2 <= budget <= 64
            or type(depth) is not int or not 0 <= depth <= 6):
        raise ValueError("invalid planning settings")
    groups, isolated, edges = _groups(space)
    zones = {}

    def visit(key, pool, cells, level):
        probes, growth = _growth(space, pool, cells, budget)
        node = dict(id=key, cells=len(cells), cameras=len(pool), probes=probes, growth=growth,
                    children=[], status="probe_target_met")
        zones[key] = (pool, cells, node)
        if growth[-1] >= target:
            return
        node["status"] = "limited_support"
        # Do not recursively chase sparse outliers when new views repeat the same evidence.
        if len(growth) < budget or growth[-1] - growth[budget//2-1] < .04:
            return
        node["status"] = "review_gaps"
        if level >= depth or len(cells) < 16:
            return
        coords = space.keys[sorted(cells)]
        spread = np.ptp(np.percentile(coords, [10, 90], axis=0), axis=0)
        axis = int(np.argmax(spread))
        middle = len(coords) // 2
        cut = int(np.partition(coords[:, axis], middle)[middle])
        left = {c for c in cells if space.keys[c, axis] < cut}
        right = cells - left
        if min(len(left), len(right)) < max(4, .15*len(cells)):
            return
        children = [{i for i in pool if not space.views[i].isdisjoint(side)} for side in (left, right)]
        shared = children[0] & children[1]
        if len(shared) >= .8 * len(pool):
            node["status"] = "redundant_split"
            return
        node.update(status="split", axis=axis, cut_cell=cut, children=[key+".0", key+".1"],
                    shared_views=[space.ids[i] for i in sorted(shared)])
        for child, members, core in zip(node["children"], children, (left, right)):
            visit(child, members, core, level+1)

    for group in groups:
        cells = set().union(*(space.views[i] for i in group))
        if cells:
            visit("g"+str(min(group)), group, cells, 0)
        else:
            isolated.update(group)
    return zones, isolated, edges


def zone_focus(space, key):
    if space is None:
        raise ValueError("zone selection requires tracks")
    zones, _, _ = _tree(space)
    if key not in zones:
        raise ValueError("unknown zone; check the current coverage report")
    return zones[key][:2]


def _shape_views(space, base, budget):
    """Add only views that provide new parallax evidence with the overview."""
    selected = {i for i, name in enumerate(space.ids) if name in base}
    seen = set().union(*(space.views[i] for i in selected))
    paired, candidates = set(), defaultdict(set)
    for (i, j), cells in space.pairs.items():
        if i in selected and j in selected:
            paired.update(cells)
        elif i in selected or j in selected:
            candidates[j if i in selected else i].update(cells)

    extra = []
    for _ in range(budget):
        # Prefer additional supported pairs, breaking ties by new scene coverage.
        if not candidates:
            break
        best = max(candidates, key=lambda i: (len(candidates[i] - paired),
                                              len(space.views[i] - seen), -i))
        if candidates[best] <= paired:
            break
        paired.update(candidates.pop(best))
        for other in extra:
            paired.update(space.pairs.get(tuple(sorted((best, other))), ()))
        seen.update(space.views[best])
        extra.append(best)
    return [space.ids[i] for i in extra], len(seen), len(paired)


def _overview(space, zones, subjects):
    """Plan one layout. Never mark a proposed view as inspected."""
    options = space.planning
    target = options.get("overview_target", .85)
    ratio = options.get("shape_ratio", .25)
    minimum = options.get("min_gain_ratio", .05)
    for key, value in (("overview_target", target), ("shape_ratio", ratio),
                       ("min_gain_ratio", minimum)):
        if type(value) not in (float, int) or not 0 <= value <= 1 or (key == "overview_target" and not value):
            raise ValueError(f"invalid planning.{key}")

    total = len(space.keys)
    probes, growth = _growth(space, range(len(space.ids)), range(total),
                             len(space.ids), target, minimum)
    reason = "no_support" if not growth else "target_met" if growth[-1] >= target else "low_gain"
    budget = ceil(len(probes) * Decimal(str(ratio)))
    extra, seen, paired = _shape_views(space, set(probes), budget)
    order = probes + extra
    chosen = set(order)
    batch = options.get("probe_views", 8)
    return dict(views=probes, coverage=growth, target=target, stop_reason=reason,
                shape_views=extra, shape_budget=budget,
                shape_anchors=comparison_anchors(space, set(probes), extra),
                combined_coverage=seen / total if total else None,
                paired_coverage=paired / total if total else None,
                batches=[order[i:i+batch] for i in range(0, len(order), batch)],
                gains=[v - last for v, last in zip(growth, [0.] + growth)],
                missed_groups=[key for key, (_, _, node) in zones.items()
                               if "." not in key and chosen.isdisjoint(node["members"])],
                missed_subjects=sorted(name for name, row in subjects.items()
                                       if chosen.isdisjoint(row["source_views"])))


def plan(space, inspected, scored=(), subjects=None):
    zones, isolated, edges = _tree(space)
    lookup = {tuple(xyz): i for i, xyz in enumerate(space.keys.tolist())}
    for pool, cells, node in zones.values():
        used = [space.views[i] for i in pool if space.ids[i] in inspected]
        node["uninspected"] = len(cells.difference(*used))
        if "." not in node["id"]:
            node["members"] = [space.ids[i] for i in sorted(pool)]
        if node["children"]:
            node["inspected_shared_views"] = sorted(set(node["shared_views"]) & inspected)
            a, b = (zones[key] for key in node["children"])
            axis = node["axis"]
            edge = {i for i in a[1] if space.keys[i, axis] == node["cut_cell"] - 1}
            near = adjacent_views(space, edge, b[1], axis, a[0] & b[0], lookup)
            node.update(adjacent_views=near, adjacent_inspected=sorted(set(near).intersection(inspected)),
                        adjacent_scored=sorted(set(near).intersection(scored)))
    return dict(overview=_overview(space, zones, subjects or {}),
                links=edges, ungrouped=[space.ids[i] for i in sorted(isolated)],
                long_tracks_omitted=sum(len(t) > 64 for t in space.tracks),
                zones=[row for _, _, row in zones.values()])
