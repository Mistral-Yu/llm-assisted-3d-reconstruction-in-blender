"""Select photo/render pairs for visual review from one working-set audit."""

from collections import deque


def signals(row, delta, paired):
    """Return lower-is-earlier priorities within each signal, never across metrics."""
    priorities = {}
    score, change = row["ssim"], delta.get("ssim_delta")
    if score is not None:
        priorities["low_frame"] = score
        if change is not None and change < 0:
            priorities["frame_drop"] = change
        elif (not paired or change is not None) and (delta.get("delta_e_ok_change") or 0) <= 0:
            priorities["control"] = -score
    cells = [c for c in row["grid"] if c["ssim"] is not None]
    cell = min(cells, key=lambda c: c["ssim"], default=None)
    if cell:
        priorities["low_cell"] = cell["ssim"]
    changed = delta.get("worst_cell")
    if changed and changed["ssim_delta"] < 0:
        priorities["cell_drop"] = changed["ssim_delta"]

    color = row.get("color", {}).get("delta_e_ok")
    if color is not None:
        priorities["high_color_error"] = -color
    color_cells = [c for c in row["grid"] if c.get("color", {}).get("delta_e_ok") is not None]
    worst_color = max(color_cells, key=lambda c: c["color"]["delta_e_ok"], default=None)
    if worst_color:
        priorities["high_cell_color_error"] = -worst_color["color"]["delta_e_ok"]
    color_growth = delta.get("worst_color_cell")
    if color_growth and color_growth["delta_e_ok_change"] > 0:
        priorities["color_regression"] = -color_growth["delta_e_ok_change"]

    # Thin valid areas can support silhouettes even without a complete SSIM window.
    parts = {}
    for cue, field, direction in (("low_iou", "iou", 1), ("iou_drop", "iou_delta", 1),
                                  ("part_drop", "ssim_delta", 1),
                                  ("boundary_growth", "boundary_p95_px_delta", -1)):
        source = row["parts"] if field == "iou" else delta.get("parts", {})
        values = [(direction * p[field], name) for name, p in source.items()
                  if p[field] is not None and (field == "iou" or direction * p[field] < 0)]
        if values:
            priority, name = min(values)
            priorities[cue] = priority
            part = row["parts"][name]
            parts[cue] = {"part": name, field: source[name][field],
                          "reference_px": part["reference_px"], "window_centers": part["window_centers"]}
    return priorities, {
        "id": row["id"], "group": row["group"], "ssim": score, "ssim_delta": change,
        "window_centers": row["window_centers"], "lowest_cell": cell,
        "color": row.get("color"), "delta_e_ok_change": delta.get("delta_e_ok_change"),
        "highest_color_cell": worst_color, "worst_color_cell_change": color_growth,
        "worst_cell_change": changed, "part_signals": parts,
    }


def shortlist(report, limit, inspected=None):
    """Interleave diagnostic signals. Scores locate possible issues, not edits."""
    working = {r["id"]: r for r in report["views"] if r["role"] in {"fit", "review"}}
    if inspected is None:
        inspected = []
    if not isinstance(inspected, list) or not all(isinstance(k, str) for k in inspected):
        raise ValueError("inspected must be a JSON list of view IDs")
    seen = set(inspected)
    if seen - working.keys():
        raise ValueError("inspected IDs must belong to this working set")
    covered = {working[k]["group"] for k in seen}
    changes = {d["id"]: d for d in report.get("comparison", {}).get("views", [])}
    order = ("low_frame", "frame_drop", "iou_drop", "cell_drop", "color_regression", "part_drop",
             "low_iou", "control", "high_color_error", "low_cell", "boundary_growth", "high_cell_color_error")
    rankings = {cue: [] for cue in order}
    candidates = {}
    for key, row in working.items():
        if key in seen or row.get("registration") == "visual_only":
            continue
        priorities, details = signals(row, changes.get(key, {}), "comparison" in report)
        if priorities:
            candidates[key] = details
            for cue, value in priorities.items():
                rankings[cue].append((value, key))

    # Rotate signals, first covering new angles, then seen groups and finally repeats.
    selected = {}
    groups = set()
    for queue in rankings.values():
        queue.sort()
    for phase in ("new", "distinct", "repeat"):
        queues = {cue: deque(ranking) for cue, ranking in rankings.items() if ranking}
        while len(selected) < limit and queues:
            for cue in list(queues):
                queue = queues[cue]
                while queue:
                    _, key = queue.popleft()
                    row = candidates[key]
                    group = row["group"]
                    if key in selected or (phase != "repeat" and group in groups):
                        continue
                    if phase == "new" and group in covered:
                        continue
                    selected[key] = dict(row, reason=cue)
                    groups.add(group)
                    if cue == "control":
                        rankings[cue].clear()
                        queue.clear()
                    break
                if not queue:
                    del queues[cue]
                if len(selected) >= limit:
                    break
    return {"candidate_views": len(candidates),
            "groups_available": len({r["group"] for r in candidates.values()}),
            "groups_selected": len(groups), "selected": list(selected.values())}
