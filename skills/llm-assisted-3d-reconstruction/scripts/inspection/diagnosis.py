"""Optional, conservative clues for registered working views. Never moves or re-scores a render."""

import json

import numpy as np
from scipy import ndimage as ndi
from scipy.signal import correlate

from appearance.photometry import Y
from color_difference import differences, oklab
from image_pixels import load_pixels
from inspection.compare_views import contour_metrics
from inspection.audit_parts import load_ids
from research.discover_items import edge_strength
from view_registration import registration


def displacement(photo, render, valid, x, y, radius, search):
    """Distinct, textured patch match. Offset in display pixels from photo to render."""
    p = radius + search
    if min(x, y) < p or y+p >= len(valid) or x+p >= valid.shape[1]:
        return None
    area = np.s_[y-p:y+p+1, x-p:x+p+1]
    if not valid[area].all():
        return None
    a = oklab(photo[area])[0, search:-search, search:-search].astype(float)
    b = oklab(render[area])[0].astype(float)
    a -= a.mean()
    if a.std() < .025:
        return None
    # Normalized cross-correlation compensates for local brightness and contrast.
    ones = np.ones_like(a)
    var = correlate(b*b, ones, 'valid') - correlate(b, ones, 'valid')**2/a.size
    score = correlate(b, a, 'valid') / np.sqrt(np.maximum(var, 1e-10) * np.sum(a*a))
    score[var < a.size * .015**2] = -1
    j, i = np.unravel_index(score.argmax(), score.shape)
    best = score[j, i]
    score[max(0, j-1):j+2, max(0, i-1):i+2] = -1
    if best < .80 or best - score.max() < .035 or max(abs(i-search), abs(j-search)) == search:
        return None
    return (int(i-search), int(j-search))


def consensus(matches):
    if len(matches) < 3:
        return None
    center = np.median(matches, axis=0)
    close = np.max(np.abs(matches-center), axis=1) <= 1
    if close.mean() >= .75:
        return center.tolist()
    return None


def edge_gaps(photo, render, valid):
    """Fallback for weak patch matches. These are contrast edges, not object boundaries."""
    inner = ndi.binary_erosion(valid, iterations=4)

    def edges(image):
        strength = edge_strength(image.astype(np.float32)/255)
        return inner & (strength > .032) & (strength >= .9*ndi.maximum_filter(strength, 3))

    def unsupported(a, b):
        if a.sum() < 16:
            return None
        if not b.any():
            return 1.
        return float(np.mean(ndi.distance_transform_edt(~b)[a] > 2))

    a, b = edges(photo), edges(render)
    return dict(photo_only=unsupported(a, b), render_only=unsupported(b, a))


def regional_signal(photo, render, valid):
    """Observed display differences only. Spatial agreement cannot prove correspondence."""
    if valid.sum() < max(64, .6 * valid.size):
        return {}
    # Only sample the optional tonal hint. Scores and masks keep their full resolution.
    stride = max(1, (max(valid.shape)+159)//160)
    photo, render, valid = (a[::stride, ::stride] for a in (photo, render, valid))
    if valid.sum() < max(64, .6 * valid.size):
        return {}
    whites = [float((im[valid].min(1) >= 250).mean()) for im in (photo, render)]
    if max(whites) >= .2 and abs(whites[1]-whites[0]) >= .18:
        source = "render" if whites[1] > whites[0] else "photo"
        return dict(observation=source+"_near_white", near_white_fraction=whites,
                    next_check="check coverage and white surfaces in another view before testing reflections or exposure")
    ok = valid & (photo.max(2)<253) & (render.max(2)<253)
    if ok.sum() < max(64, .6 * valid.size):
        return {}
    diff = oklab(render)[0] - oklab(photo)[0]
    cells = []
    for rows in np.array_split(np.arange(len(ok)), 4):
        for cols in np.array_split(np.arange(ok.shape[1]), 4):
            idx = np.ix_(rows, cols)
            mask = ok[idx]
            if mask.sum() >= max(4, mask.size*.5):
                cells.append(np.median(diff[idx][mask]))
    for sign, label in ((1, "render_lighter"), (-1, "render_darker")):
        count = int((np.array(cells)*sign > .06).sum())
        if count >= 12:
            return dict(observation=label, agreeing_cells=count, median_delta_l=float(np.median(diff[ok])),
                        next_check="verify the same visible surface in another view, then compare neutral shading and shadows")
    return {}


def diagnose(pair, box, material_ids=None):
    photo, render, valid, _ = pair
    h, w = valid.shape
    x, y, r, b = box
    side = min(r-x, b-y)
    radius = min(28, max(6, side//8))
    search = min(16, max(4, side//12))

    def sample(inside, radius, search):
        pad = radius + search
        u, v, a, d = box if inside else (0, 0, w, h)
        n = 4 if inside else 6
        found = []
        # Keep the photo patch inside the region. Its match can lie across the border.
        margin = radius if inside else pad
        if min(a-u, d-v) < 2*margin+n:
            return found
        for j in np.linspace(v+margin, d-margin-1, n, dtype=int):
            for i in np.linspace(u+margin, a-margin-1, n, dtype=int):
                if not inside and x-pad <= i < r+pad and y-pad <= j < b+pad:
                    continue
                match = displacement(photo, render, valid, i, j, radius, search)
                if match is not None:
                    found.append(match)
        return found

    matches = [sample(i, radius, search) for i in (0, 1)]
    attempted = search
    if consensus(matches[1]) is None and 48 <= side < 192:
        # Larger context rejects accidental matches when widening the search.
        wide = attempted = min(32, search*3)
        broader = min(32, side//4)
        local = sample(1, broader, wide)
        if consensus(local) is not None:
            matches = [sample(0, broader, wide), local]
            search = wide
    outer, inner = map(consensus, matches)
    info = dict(offset_px=inner, control_offset_px=outer, control_matches=len(matches[0]),
                local_matches=len(matches[1]), search_px=search, attempted_search_px=attempted,
                candidates=[], next_check="inspect other views")

    def suggest(causes, check):
        info.update(candidates=causes.split(), next_check=check)
        return info

    if inner is None or outer is None:
        region = np.s_[y:b, x:r]
        gaps = edge_gaps(photo[region], render[region], valid[region])
        info["unmatched_edge_fraction"] = gaps
        signal = regional_signal(photo[region], render[region], valid[region])
        if signal:
            info.update(signal)
            return info
        lost, added = gaps["photo_only"], gaps["render_only"]
        if lost is not None and lost > .65 and (added is None or added < .35):
            return suggest("", "trace missing photo detail in a second view and check texture and occlusion")
        if added is not None and added > .65 and (lost is None or lost < .35):
            return suggest("", "check extra render detail against neutral shading and the photo focus")
        if min(lost or 0, added or 0) > .6:
            return suggest("", "verify camera landmarks and foreground masks before shading")
        return suggest("", "check texture, occlusion and landmarks on a full frame")
    if max(map(abs, outer)) >= 2:
        if np.max(np.abs(np.subtract(inner, outer))) <= 1:
            return suggest("registration", "check fixed landmarks at different depths and the image crop")
        return suggest("", "resolve conflicting offsets before shading edits")
    if max(map(abs, inner)) >= 2:
        return suggest("shape_or_pose occlusion", "check silhouettes, supports and foreground in another view")
    # Stable anchors only. Compare local bias with an independent sample outside the crop.
    crop = np.s_[y:b, x:r]
    ok = valid & (photo.max(2) < 253) & (render.max(2) < 253)
    take = ok[crop]
    stride = max(1, max(w, h)//256)
    grid = np.s_[::stride, ::stride]
    control = ok[grid].copy()
    control[(y+stride-1)//stride:(b+stride-1)//stride, (x+stride-1)//stride:(r+stride-1)//stride] = False
    if take.sum() < max(64, .35*take.size) or control.sum() < 64:
        return suggest("", "check clipping or missing control pixels")
    delta = differences(photo[crop], render[crop])[:, take]
    other = differences(photo[grid], render[grid])[:, control]
    bias = np.median(delta[:3], axis=1)
    info.update(local_lab_bias=bias.tolist(), control_lab_bias=np.median(other[:3], axis=1).tolist())
    if abs(bias[0]) >= .025 and np.mean(other[0]*np.sign(bias[0]) > .015) >= .7:
        return suggest("exposure_or_display global_light", "check the display transform and a neutral reference")
    if np.linalg.norm(bias) < .025:
        return suggest("", "check fine contours, localized shadows or noise")
    if material_ids is not None:
        ids = material_ids[crop][take]
        ctrl = material_ids[grid][control]
        # A shared material should also disagree away from this region.
        affected = []
        for k in np.unique(ids):
            here = ids == k
            if not k or here.sum() < max(32, .10*len(ids)):
                continue
            if np.linalg.norm(np.median(delta[:3, here], axis=1)-bias) < .5*np.linalg.norm(bias):
                affected.append(int(k))
        info["affected_materials"] = affected
        if len(affected) >= 2 and abs(bias[0]) >= .025:
            return suggest("lighting_or_shadow", "compare light groups and blockers on a control surface")
        if len(affected) == 1:
            same = ctrl == affected[0]
            rest = (ctrl != 0) & ~same
            if (same.sum() >= 64 and rest.sum() >= 64
                    and np.linalg.norm(np.median(other[:3, same], axis=1)-bias) < .5*np.linalg.norm(bias)
                    and np.median(other[4, rest]) < .5*np.linalg.norm(bias)):
                info["same_material_bias"] = affected[0]
                return suggest("material lighting_or_shadow", "check this material under different illumination")
    return suggest("material lighting_or_shadow", "compare albedo and light contributions separately")


def light_regions(linear, basis, names, valid, box):
    """Ratio of integrated scene-linear luminance, never a ratio of display pixels."""
    if (not names or len(set(names)) != len(names) or linear.shape != valid.shape + (3,)
            or basis.shape != linear.shape + (len(names),)):
        raise ValueError("Expected matched RGB light groups and a full-frame validity mask")
    x, y, r, b = box
    inside = np.zeros_like(valid)
    inside[y:b, x:r] = True
    result = {}
    for key, mask in (("local", inside & valid), ("control", ~inside & valid)):
        rgb = linear[mask]
        groups = basis[mask]
        total = rgb @ Y
        contributions = np.einsum("ncl,c->nl", groups, Y)
        if (not np.isfinite(total).all() or not np.isfinite(contributions).all()
                or np.any(contributions < -2e-5)
                or np.any(contributions.sum(1) > total*1.0002+2e-5)):
            raise ValueError("Invalid light group values or inconsistent Combined pass")
        if len(total) < 32 or total.mean() <= 2e-4:
            result[key] = None
            continue
        shares = contributions.sum(0)/total.sum()
        if shares.min() < -1e-5 or shares.sum() > 1.00001:
            result[key] = None
            continue
        shares = np.maximum(shares, 0.)
        shares /= max(1., shares.sum())
        result[key] = dict(pixels=len(total), by_light=dict(zip(names, shares.tolist())),
                           remainder=max(0., float(1-shares.sum())))
    return result


def appearance(pair, box, view, base):
    if not view.get("appearance_passes"):
        return diagnose(pair, box)
    path = base / view["appearance_passes"]
    data = json.loads(path.read_bytes())
    rows = [v for v in data["views"] if v["id"] == view["id"]]
    if (len(rows) != 1 or rows[0]["role"] != "fit" or registration(rows[0]) != "verified"
            or rows[0]["camera"] != view.get("camera") or "render_crop" in view):
        raise ValueError("Require the same verified full fitting view for light groups")
    source = path.parent / rows[0]["file"]
    if not np.array_equal(load_pixels(source.with_suffix(".png")), pair[1]):
        raise ValueError("Appearance pass render differs from the working render")
    with np.load(source, allow_pickle=False) as arrays:
        if "index" not in arrays or (data["lights"] and not {"basis", "linear"} <= set(arrays.files)):
            raise ValueError("Use matching material and light passes")
        ids = arrays["index"]
        if ids.shape != pair[2].shape or ids.dtype.kind not in "ui":
            raise ValueError("Invalid material pass")
        info = diagnose(pair, box, ids)
        if data["lights"]:
            info["light_shares"] = light_regions(arrays["linear"], arrays["basis"], data["lights"], pair[2], box)
        info["scene_sha256"] = data["scene_sha256"]
        return info


def evidence(pair, box, view, base, parts):
    """Cross-check the visible surface against independently traced photo masks."""
    if "render_crop" in view:
        return dict(candidates=[], next_check="use a full frame for independent controls")
    info = appearance(pair, box, view, base)
    if not view.get("masks") or not view.get("render_ids"):
        return info
    valid = pair[2]
    ids = load_ids(base / view["render_ids"], valid.shape, {0, *(p["index"] for p in parts.values())})
    x, y, r, b = box
    crop = np.s_[y:b, x:r]
    discrepancies = {}
    for name, path in view["masks"].items():
        if name not in parts:
            raise ValueError("Unknown part mask")
        ref = load_pixels(base / path, mask=True, size=valid.shape[::-1])
        pred = ids == parts[name]["index"]
        union = ((ref | pred) & valid)[crop].sum()
        if union < 64 or ((ref ^ pred) & valid)[crop].sum() < .15*union:
            continue
        score = contour_metrics(ref, pred, valid)
        score["local_iou"] = float(((ref & pred) & valid)[crop].sum()/union)
        discrepancies[name] = score
    if discrepancies:
        info["check_silhouettes"] = discrepancies
        if "registration" not in info["candidates"]:
            info["candidates"] = ["shape_or_pose", "occlusion"]
            if info["control_offset_px"] is None or max(map(abs, info["control_offset_px"])) >= 2:
                info["candidates"].append("registration")
            info["next_check"] = "verify mask, fixed landmarks and depth order before changing appearance"
    return info
