"""Relative scene fitting when the photograph's global response is unknown.

A monotone channel curve preserves the ordering of two patches in the same
photograph. Use only those comparisons; never pass camera-curve estimates here.
"""
import numpy as np

from appearance.photometry import encode, improves, mean


def pairs(data, material=None):
    """Sample without a quadratic pair table. Return patch indices and the valid channels."""
    rng = np.random.default_rng(912)
    rows = []
    for frame in np.unique(data.frame):
        frame_idx = np.flatnonzero(data.frame == frame)
        if material is None:  # light or roughness: same material in the same image
            parts = np.unique(data.material[frame_idx])
            candidates = [frame_idx[data.material[frame_idx] == m] for m in parts]
            pools = [(v, v) for v in candidates if len(v) >= 8]
        else:  # albedo: target relative to fixed reference surfaces
            a = frame_idx[data.material[frame_idx] == material]
            b = frame_idx[data.material[frame_idx] != material]
            pools = [(a, b)] if len(a) >= 4 and len(b) >= 8 else []
        for a, b in pools:
            if len(a)*len(b) <= 2048:
                i, j = np.repeat(a, len(b)), np.tile(b, len(a))
            else:
                i, j = rng.choice(a, 2048), rng.choice(b, 2048)
            if material is None:
                i, j = np.minimum(i, j), np.maximum(i, j)
            # Sorted scalar keys avoid a full structured-array sort and double-counted pairs.
            keys = np.unique(i.astype(np.int64) * len(data.rgb) + j)
            rows.append(np.stack(np.divmod(keys, len(data.rgb)), axis=1))
    if not rows:
        return np.empty((3, 0), dtype=int)
    i, j = np.concatenate(rows).T
    delta = encode(data.photo[i]) - encode(data.photo[j])
    # Reject ties, shadow noise and near-identical values.
    index, channel = np.nonzero(np.abs(delta) > 4 / 255)
    return i[index], j[index], channel


def _order_errors(data, sample, rgb, *, fit):
    i, j, c = sample
    expected = np.sign(data.photo[i, c] - data.photo[j, c])
    wrong = (1 - expected * np.sign(rgb[i, c] - rgb[j, c])) / 2
    out = {}
    for key in np.unique(data.view[data.fit == fit]):
        mask = (data.view[i] == key)
        if mask.sum() >= 24:
            out[str(key)] = dict(disagreement=float(wrong[mask].mean()), comparisons=int(mask.sum()))
    return out


def equal_pairs(data, material):
    """Nearby photo values bound relative radiance without fitting an inverse curve."""
    codes = encode(data.photo)
    matches = []
    for frame in np.unique(data.frame[data.fit]):
        rows = np.flatnonzero(data.frame == frame)
        for kind in ([material] if material is not None else np.unique(data.material[rows])):
            a = rows[data.material[rows] == kind]
            b = rows[data.material[rows] != kind] if material is not None else a
            if len(a) < 4 or len(b) < 8:
                continue
            for channel in range(3):
                order = b[np.argsort(codes[b, channel])]
                if material is None:
                    i, j = order[1:], order[:-1]
                else:
                    rank = np.searchsorted(codes[order, channel], codes[a, channel])
                    inside = (rank > 0) & (rank < len(b))
                    i = a[inside]
                    left, right = order[rank[inside] - 1], order[rank[inside]]
                    j = np.where(2*codes[i, channel] <= codes[left, channel]+codes[right, channel], left, right)
                keep = np.abs(codes[i, channel] - codes[j, channel]) <= 4 / 255
                matches.append((i[keep], j[keep], np.full(keep.sum(), channel, int)))
    return np.hstack(matches) if matches else np.empty((3, 0), dtype=int)


def fit_order(data, material=None, *, light_names=None, diagnose_lights=False):
    """Use near-equality for fitting and well-separated ordered pairs for checking."""
    if diagnose_lights and material is not None:
        raise ValueError("extended diagnostics are only for light groups")
    i, j, c = equal_pairs(data, material)
    if len(np.unique(data.view[i])) < 2 or len(np.unique(i)) < 24 or np.bincount(c, minlength=3).min() < 8:
        return None, {"reason": "insufficient same-frame matches in the fitting groups"}
    light = material is None
    x, y = data.rgb[i, c], data.rgb[j, c]
    if light:
        a, b = data.basis[i, c], data.basis[j, c]
        if not a.shape[1] or np.linalg.norm(x - a.sum(-1)) < .01 * np.linalg.norm(x):
            return None, {"reason": "keep a visible light fixed"}
    else:
        a = np.eye(3)[c] * data.diffuse[i, c, None]
        b = np.zeros_like(a)
    _, inv, counts = np.unique(data.view[i], return_inverse=True, return_counts=True)
    weight = 1 / (len(counts) * counts[inv])
    # Robust Gauss-Newton on normalized contrast. Scaling both sides toward black
    # must not make an incorrect match look better. Use log gains to retain positive powers.
    p = np.zeros(a.shape[1])
    damping = .008**2 * np.eye(len(p))
    limit = 1.5 if light else .65
    threshold = .0001
    for iteration in range(24 if diagnose_lights else 12):
        gain = np.exp2(p)
        u, v = x + a @ (gain-1), y + b @ (gain-1)
        total = np.maximum(u+v, 1e-12)
        error = (u-v) / total
        jac = (a*v[:, None] - b*u[:, None]) * (2*np.log(2)*gain) / total[:, None]**2
        if not iteration:
            singular = np.linalg.svd(jac, compute_uv=False)
            if len(singular) < a.shape[1] or singular[-1] < max(.001*np.sqrt(len(i)), singular[0]/150):
                return None, {"reason": "weak or inseparable source contributions"}
        lhs = jac.T * (weight / np.hypot(1, error/.035))
        step = np.linalg.solve(lhs @ jac + damping, lhs @ error + damping @ p)
        p -= np.clip(step, -.5, .5)
        if np.max(np.abs(p)) > limit:
            report = dict(reason="estimated change exceeds trust region",
                          iteration=iteration + 1, limit_ev=limit)
            if light:
                names = list(range(len(p))) if light_names is None else light_names
                report["exceeded"] = [dict(light=names[k], attempted_ev=float(p[k]))
                                      for k in np.flatnonzero(np.abs(p) > limit)]
                # The solve weights views equally. Match counts describe support, not blame.
                report["matches_by_view"] = {str(v): int(n) for v, n in
                                              zip(*np.unique(data.view[i], return_counts=True))}
            return None, report
        if np.max(np.abs(step)) < threshold:
            break
    else:
        report = {"reason": "insufficient convergence"}
        if light and light_names is not None:
            report.update(iterations=iteration + 1, tolerance_ev=threshold,
                          last_step_ev=dict(zip(light_names, (-np.clip(step, -.5, .5)).tolist())))
        return None, report
    gain = np.exp2(p)
    delta = gain-1
    sample = pairs(data, material)
    if len(np.unique(sample[0][~data.fit[sample[0]]])) < 8:
        report = {"reason": "insufficient ordered pairs in check views"}
        if light:
            report["iterations"] = iteration + 1
        return None, report
    change = (data.basis @ delta if light else
              (data.material == material)[:, None] * data.diffuse * delta)
    before = _order_errors(data, sample, data.rgb, fit=False)
    candidate = _order_errors(data, sample, data.rgb + change, fit=False)
    train_before = _order_errors(data, sample, data.rgb, fit=True)
    train_after = _order_errors(data, sample, data.rgb + change, fit=True)
    fit_ok = len(train_before) >= 2 and mean(train_after, "disagreement") < mean(train_before, "disagreement")
    check_ok = improves(before, candidate, "disagreement", .02)
    report = dict(before=before, predicted=candidate, ratios=gain.tolist())
    if light:
        report.update(iterations=iteration + 1, fit_improved=fit_ok, checks_passed=check_ok)
        if not (fit_ok and check_ok):
            report["reason"] = "insufficient fit improvement" if not fit_ok else "light check failed"
    return gain.tolist() if fit_ok and check_ok and not diagnose_lights else None, report


def bracket_order(data, values):
    """Rank actual roughness trials using highlight patterns within the material."""
    sample = pairs(data)
    if not data.supported() or len(np.unique(sample[0])) < 32:
        return None, {"reason": "insufficient highlight pairs"}
    candidates = [data.rgb, *np.moveaxis(data.basis, -1, 0)]
    reports = [_order_errors(data, sample, rgb, fit=True) for rgb in candidates]
    if len(reports[0]) < 2:
        return None, {"reason": "need distinct highlight views"}
    choice = min(range(len(candidates)), key=lambda i: mean(reports[i], "disagreement"))
    record = dict(fit_disagreement=[mean(r, "disagreement") for r in reports])
    if not choice or not improves(reports[0], reports[choice], "disagreement", .02):
        return None, record
    before = _order_errors(data, sample, candidates[0], fit=False)
    trial = _order_errors(data, sample, candidates[choice], fit=False)
    record.update(before=before, trial=trial)
    return (values[choice - 1] if improves(before, trial, "disagreement", .02) else None), record
