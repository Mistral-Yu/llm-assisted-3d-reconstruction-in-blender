"""Choose native photo crops for a fresh inventory pass without showing known items."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research import check_research as reg
from research.check_research import require
from color_difference import differences
from inspection.compare_views import LUMA, ssim_map, supported
from image_pixels import load_pixels
from research.inventory_review import photo_path, read, region_cells, validate_box, working, write_json
from research.research_context import source_key


def edge_strength(rgb):
    y = ndi.gaussian_filter((rgb @ LUMA).astype(np.float32), .8)
    return np.hypot(ndi.sobel(y, 0), ndi.sobel(y, 1)) / 8


def metrics(photo, spec, base):
    """Use a small aligned raster. Keep the original for inspection."""
    w, h = photo.size
    render = None
    if spec.get("render"):
        require(spec.get("registration") == "verified", "render needs verified registration")
        with Image.open(base/spec["render"]) as im:
            rw, rh = im.size
            require(abs(rw*h-rh*w) <= max(w, h), "render is not a full-frame match")
            require(im.mode == "RGB" or (im.mode == "RGBA" and im.getextrema()[3] == (255,255)),
                    "expected an opaque RGB render")
            render = im.convert("RGB")
    else:
        require(not spec.get("exclude"), "exclude requires a registered render")
        rw, rh = w, h
    scale = min(1, 640/max(rw, rh))
    size = (max(1, round(rw*scale)), max(1, round(rh*scale)))
    rgb = np.asarray(photo.convert("RGB").resize(size, Image.Resampling.LANCZOS))
    edges = edge_strength(rgb)
    valid = np.ones(edges.shape, bool)
    if render is None:
        return edges, None, valid
    if spec.get("exclude"):
        mask = load_pixels(base/spec["exclude"], mask=True, size=(rw, rh))
        # Any excluded source pixel invalidates its reduced footprint and neighbors.
        invalid = np.asarray(Image.fromarray(mask.astype(np.float32)).resize(size, Image.Resampling.BOX)) > 0
        valid = supported(~ndi.binary_dilation(invalid, iterations=3))
    cg = np.asarray(render.resize(size, Image.Resampling.LANCZOS))
    unsupported = np.maximum(edges - ndi.maximum_filter(edge_strength(cg), 5), 0)
    discrepancy = (.5 * np.clip(1 - ssim_map(rgb, cg), 0, 1)
                   + .5 * np.clip(differences(rgb, cg)[-1] / .25, 0, 1))
    return unsupported, discrepancy, valid


def starts(length, size):
    if length <= size:
        return [0]
    return np.linspace(0, length-size, 1+int(np.ceil((length-size)/(.65*size))), dtype=int).tolist()


def proposals(photo, spec, base, size):
    w, h = photo.size
    edges, residual, valid = metrics(photo, spec, base)
    oh, ow = edges.shape
    for y in starts(h, size):
        for x in starts(w, size):
            r, b = min(x+size, w), min(y+size, h)
            sl = np.s_[y*oh//h:(b*oh+h-1)//h, x*ow//w:(r*ow+w-1)//w]
            ok = valid[sl]
            if ok.mean() < .5:
                continue
            a = edges[sl][ok]
            # Preserve small isolated details even when the rest of the crop is flat.
            edge = float(a.mean() + np.quantile(a, .97))
            err = float(residual[sl][ok].mean()) if residual is not None else None
            yield dict(view=spec["view"], box=[x, y, r, b], edge=edge, residual=err)


def overlaps(a, b, threshold):
    x, y, r, t = a
    l, u, w, h = b
    area = max(0, min(r,w)-max(x,l)) * max(0, min(t,h)-max(y,u))
    return area > threshold * (r-x)*(t-y)


def choose(pool, fit, reviewed, limit):
    groups, views, used = Counter(), Counter(), defaultdict(list)
    sources = {key: source_key(c["source"]) for key,c in fit.items()}

    def mark(row, threshold):
        v = row["view"]
        groups[fit[v]["group"]] += 1
        views[sources[v]] += 1
        used[sources[v]].append((row["box"], threshold))
    footprint = defaultdict(set)
    for row in reviewed:
        mark(row, .6)
        v = row["view"]
        footprint[sources[v]].update(region_cells(fit[v], row["box"]))
    if footprint:
        for row in pool:
            v = row["view"]
            cells = region_cells(fit[v], row["box"])
            row["fresh"] = len(cells - footprint[sources[v]]) / len(cells) if cells else 1
        pool = [row for row in pool if row["fresh"] > 0]
    result = []
    while pool and len(result) < limit:
        # Spread review across angles, then trade off residuals and quiet controls.
        cue = ("edge", "residual", "control", "edge")[(len(reviewed)+len(result)) % 4]
        def rank(row):
            v, err = row["view"], row["residual"]
            score = row["edge"]
            if cue != "edge":
                score = (err if err is not None else score) * (-1 if cue == "control" else 1)
            # Never compare a 0..1 residual directly with gradient magnitude.
            return groups[fit[v]["group"]], views[sources[v]], row.get("fresh", 1) < .5, err is None, -score
        pool = [p for p in pool if not any(overlaps(p["box"], b, threshold) for b, threshold in used[sources[p["view"]]])]
        if not pool:
            break
        best = min(pool, key=rank)
        mark(best, .45)
        result.append(dict(best, cue="detail" if cue != "control" and best["residual"] is None else cue))
    return result


def plan(root, path, photos, dest, size, limit):
    cams = reg.tables(root)[3]
    fit = working(cams)
    request = read(path)
    specs = request["views"]
    require(size >= 128 and limit > 0 and isinstance(specs, list) and specs, "invalid crop budget or views")
    ids = [v["view"] for v in specs]
    require(len(set(ids)) == len(ids) and set(ids) <= fit.keys(), "duplicate, unknown or reserved view")
    reviewed = request.get("reviewed", [])
    require(isinstance(reviewed, list), "reviewed must list inspected boxes")
    for row in reviewed:
        validate_box(row, fit)
    pool, paths = [], {}
    reserved = {(photos/c["source"]).resolve() for c in cams.values() if c["role"] != "fit"}
    for spec in specs:
        view = spec["view"]
        cam = fit[view]
        require(spec.get("role", "fit") == "fit", "working views only")
        for field in ("render", "exclude"):
            if spec.get(field):
                auxiliary = (path.parent/spec[field]).resolve()
                require(auxiliary not in reserved and not any(x.is_file() and x.samefile(auxiliary)
                                                             for x in reserved), "reserved input")
        source = photo_path(cams, cam, photos)
        paths[view] = source
        with Image.open(source) as im:
            require(im.size == (int(cam["width"]), int(cam["height"])), "native camera size mismatch")
            require(im.mode in {"L","RGB"}, "use opaque 8-bit L or RGB photos")
            pool.extend(proposals(im, spec, path.parent, size))
    picks = choose(pool, fit, reviewed, limit)
    dest.mkdir(parents=True, exist_ok=False)
    blind = dest/"photos"
    blind.mkdir()
    for i, row in enumerate(picks):
        row["file"] = f"{i+1:03}.png"
        with Image.open(paths[row["view"]]) as im:
            im.crop(row["box"]).save(blind/row["file"])
    write_json(dest/"plan.json", dict(crops=picks, requested=ids,
               no_pick=sorted(set(ids)-{p["view"] for p in picks})))
    return 0 if picks else 1


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("request", type=Path)
    cli.add_argument("photos", type=Path)
    cli.add_argument("--root", type=Path, default=Path("research/register"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--size", type=int, default=768)
    cli.add_argument("--limit", type=int, default=8)
    args = cli.parse_args()
    try:
        sys.exit(plan(args.root, args.request, args.photos, args.out, args.size, args.limit))
    except (ValueError, TypeError, KeyError, OSError, AttributeError, csv.Error) as exc:
        print(f"Discovery error: {exc}", file=sys.stderr)
        sys.exit(2)
