"""Plan overlapping photo checks from common tracks and marginal coverage gains."""

from collections import defaultdict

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
    return upper + upper.T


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


def _growth(space, pool, cells, budget):
    remaining = set(cells)
    probes, coverage = [], []
    for _ in range(budget):
        if not remaining:
            break
        best = max(pool, key=lambda i: (len(space.views[i] & remaining), -i))
        if remaining.isdisjoint(space.views[best]):
            break
        remaining.difference_update(space.views[best])
        probes.append(space.ids[best])
        coverage.append(1 - len(remaining)/len(cells))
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


def _overview(space, zones, subjects):
    """One scene-wide proposal independent of previous checks and zone boundaries."""
    probes, growth = _growth(space, range(len(space.ids)), range(len(space.keys)),
                             space.planning.get("probe_views", 8))
    chosen = set(probes)
    return dict(views=probes, coverage=growth,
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
