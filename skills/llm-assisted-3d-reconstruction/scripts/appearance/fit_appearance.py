"""Estimate an optional display response or one reversible appearance change at a time."""
import argparse
from dataclasses import fields
import hashlib
import json
import os
import tempfile
from pathlib import Path
import sys

import numpy as np
from PIL import Image, __version__ as pillow_version
from scipy.ndimage import maximum_filter, minimum_filter

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from image_pixels import load_pixels
from color_difference import differences, summarize
from appearance.observations import exposure_stops, registered
from appearance.ordinal import bracket_order, fit_order
from appearance.photometry import IDENTITY, Y, Samples, decode, encode, fit_component, forward, improves, mean, response_fit, scores, stable_luminance


def read(path):
    return json.loads(path.read_bytes())


def views(info):
    for view in registered(info):
        if view["role"] != "test":
            yield view


def resized(source, image, size, cache):
    """Cache only the sRGB raster, never a mask, fitted parameter or exposure."""
    def resize():
        return np.asarray(image.convert("RGB").resize(size, Image.Resampling.LANCZOS))
    if cache is None:
        return resize()
    tag = f"RGB-Lanczos-{pillow_version}-{size[0]}x{size[1]}"
    digest = hashlib.sha256(tag.encode())
    with source.open("rb") as fp:
        for block in iter(lambda: fp.read(1 << 20), b""):
            digest.update(block)
    cache.mkdir(parents=True, exist_ok=True)
    file = cache / (digest.hexdigest() + ".npy")
    if file.is_file():
        values = np.load(file, allow_pickle=False)
        if values.shape != (size[1], size[0], 3) or values.dtype != np.uint8:
            raise ValueError("Unexpected photograph cache entry")
        return values
    values = resize()
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
        np.save(tmp, values, allow_pickle=False)
    os.replace(tmp.name, file)
    return values


def photo(row, size, linear, *, fitting=True, cache=None):
    source = Path(row["photo"])
    if linear:
        rgb = np.load(source, allow_pickle=False)
        if rgb.shape != (size[1], size[0], 3) or not np.isfinite(rgb).all():
            raise ValueError("Use aligned finite H×W×3 scene-linear NPY data at render resolution")
        original = size
    else:
        with Image.open(source) as img:
            original = img.size
            if img.mode not in ("RGB", "L") or abs(img.width * size[1] - img.height * size[0]) > max(img.size):
                raise ValueError(f"{source}: verify the crop, aspect and 8-bit sRGB encoding")
            rgb = decode(resized(source, img, size, cache))
    keep = rgb.min(-1) >= 0
    if fitting:
        keep &= rgb @ Y > .0025
    if fitting and not linear:
        keep &= rgb.max(-1) < .97
    if row.get("exclude"):
        mask = load_pixels(row["exclude"], mask=True, size=original)
        if original != size:
            mask = np.asarray(Image.fromarray(mask).resize(size, Image.Resampling.NEAREST))
        keep &= ~mask
    return rgb, keep


def exposure(row):
    return 2. ** exposure_stops(row)


def patches(row, data, linear, stage, trials, cache=None):
    rgb = data["linear"] * exposure(row)
    ids, diffuse = data["index"], data["diffuse"] * exposure(row)
    h, w = ids.shape
    target, keep = photo(row, (w, h), linear, cache=cache)
    width = max(3, round(min(h, w) / 65))
    # Only use same-material interiors. All linear passes share exactly the same averaging weights.
    keep &= (ids > 0) & (maximum_filter(ids, 3) == minimum_filter(ids, 3))
    y = rgb @ Y
    keep &= y > 1e-8
    if stage == "roughness":
        keep &= (diffuse @ Y) < .85 * y
    else:
        keep &= (diffuse @ Y) > .62 * y
    yy, xx = np.nonzero(keep)
    tile = (yy // width) * ((w + width - 1) // width) + xx // width
    group, index, counts = np.unique(tile * 32768 + ids[keep], return_inverse=True, return_counts=True)
    good = counts >= max(4, width ** 2 * .40)
    def average(arr):
        values = arr[keep].reshape(len(index), -1)
        sums = np.stack([np.bincount(index, weights=c) for c in values.T], axis=1)
        return (sums[good] / counts[good, None]).reshape((-1,) + arr.shape[2:])
    if not good.any():
        return None
    n = int(good.sum())
    basis = np.empty((n, 3, 0))
    if stage == "lights":
        basis = average(data["basis"]) * exposure(row)
    if trials:
        basis = np.stack([average(t) for t in trials], axis=-1) * exposure(row)
    return Samples(average(rgb), average(target), np.repeat(row.get("group", row["id"]), n),
                   np.repeat(row["id"], n), np.repeat(row["role"] == "fit", n), group[good] % 32768, average(diffuse), basis)


def pool(root, info, stage, linear, trials, cache=None):
    parts = []
    if info["step"] != 0:
        raise ValueError("Fit from the unmodified baseline, not a roughness trial")
    if stage == "lights" and not info["lights"]:
        raise ValueError("Render with --groups for light fitting")
    for row in views(info):
        siblings = []
        for folder in trials:
            with np.load(folder / row["file"], allow_pickle=False) as trial:
                siblings.append(trial["linear"])
        with np.load(root / row["file"], allow_pickle=False) as data:
            if "diffuse" not in data:
                raise ValueError("Use full fitting passes")
            block = patches(row, data, linear, stage, siblings, cache)
            if block is not None:
                parts.append(block)
    if not parts:
        return None
    return Samples(*(np.concatenate([getattr(part, f.name) for part in parts]) for f in fields(Samples)))


def roughness(samples, offsets, response, linear):
    if not samples.supported():
        return None, {"reason": "insufficient highlight support"}
    train = samples.select(samples.fit)
    check = samples.select(~samples.fit)
    candidates = [scores(train, rgb, response, linear)
                  for rgb in [train.rgb, *np.moveaxis(train.basis, -1, 0)]]
    choice = min(range(len(candidates)), key=lambda i: mean(candidates[i], "rgb"))
    result = {"fit_rgb": [mean(r, "rgb") for r in candidates]}
    if choice == 0 or not improves(candidates[0], candidates[choice], gain=.02):
        return None, result
    before = scores(check, check.rgb, response, linear)
    after = scores(check, check.basis[..., choice - 1], response, linear)
    result.update(before=before, trial=after)
    return (offsets[choice - 1] if improves(before, after, gain=.02) and stable_luminance(before, after) else None), result


def display(data, ev, response):
    return np.rint(encode(forward(data["linear"] * ev, response)) * 255).astype(np.uint8)


def frame_errors(reference, image, valid, linear, *, structure=True, colors=None):
    def luminance(rgb):
        values = rgb[valid] if linear else decode(rgb[valid])
        return np.log2(np.maximum(values @ Y, 0) + .002)
    result = dict(rgb=float(np.abs(reference[valid].astype(float) - image[valid]).mean()),
                  log_y=float(np.abs(luminance(reference) - luminance(image)).mean()))
    if not linear:
        if colors is None:
            colors = differences(reference, image)
        result["color"] = summarize(colors, valid)
        result["delta_e_ok"] = result["color"]["delta_e_ok"]
    if not linear and structure:
        from inspection.compare_views import ssim_map
        result["ssim"] = float(ssim_map(reference, image)[valid].mean())
    return result


def compare_checks(root, info, response, other=None, linear=False, parts=(), cache=None):
    """Recheck the original crop, including highlights that were excluded from calibration."""
    from inspection.compare_views import supported
    native, adjusted = {}, {}
    regions = {name: {"before": {}, "after": {}} for name in parts}
    for row in views(info):
        if row["role"] != "check":
            continue
        def render(folder):
            if other and not linear:
                # Judge scene edits under the unchanged native display, before any camera fit.
                return load_pixels((folder / row["file"]).with_suffix(".png"))
            with np.load(folder / row["file"], allow_pickle=False) as data:
                if linear:
                    return forward(data["linear"] * exposure(row), response)
                return display(data, exposure(row), response)
        output = render(other or root)
        size = output.shape[1], output.shape[0]
        target, valid = photo(row, size, linear, fitting=False, cache=cache)
        valid = supported(valid)
        if not valid.any():
            continue
        ref = target if linear else np.rint(encode(target) * 255).astype(np.uint8)
        original = render(root) if other else load_pixels((root / row["file"]).with_suffix(".png"), size=size)
        key = row["id"]
        if parts:
            with np.load(root / row["file"], allow_pickle=False) as data:
                ids = data["index"]
            # Only compare homogeneous 3x3 neighborhoods. Avoid one full mask per material.
            interior = valid & (minimum_filter(ids, 3) == maximum_filter(ids, 3))
        for label, image, report in (("before", original, native), ("after", output, adjusted)):
            colors = None if linear else differences(ref, image)
            report[key] = frame_errors(ref, image, valid, linear, colors=colors)
            for name in parts:
                inside = interior & (ids == info["materials"][name])
                if inside.sum() < 32:
                    continue
                regions[name][label][key] = frame_errors(
                    ref, image, inside, linear, structure=False, colors=colors)
            del colors
    # Require a full-frame gain for a new display response or light rig. For local materials
    # require the gain inside the selected regions and bound collateral change elsewhere.
    def verified(before, after, gain):
        if not improves(before, after, gain=gain) or not stable_luminance(before, after):
            return False
        # Never treat a calibrated linear signal as a display color. For an sRGB
        # check require a perceptual gain, allowing the existing small frame tolerance for local edits.
        return linear or improves(before, after, metric="delta_e_ok", gain=min(0., gain))

    keep = [name for name, record in regions.items()
            if verified(record["before"], record["after"], gain=.01)]
    passed = verified(native, adjusted, gain=-.002 if parts else .015)
    if native and not linear:
        passed &= (mean(adjusted, "ssim") >= mean(native, "ssim") - .003
                   and all(adjusted[k]["ssim"] >= native[k]["ssim"] - .015 for k in native))
    return dict(before=native, after=adjusted, regions=regions, supported_parts=keep,
                passed=bool(passed and len(keep) == len(regions)))


def verify(args, info):
    trial = read(args.proposal)
    after = read(args.against / "passes.json")
    if (trial["scene_sha256"] != info["scene_sha256"] or trial["status"] != "candidate"
            or trial["stage"] not in {"lights", "base_colors", "roughness"}):
        raise ValueError("Expected the proposal used to produce the trial scene")
    def check_views(plan):
        return [v for v in views(plan) if v["role"] == "check"]
    if (info["step"] or after["step"] or check_views(after) != check_views(info)
            or any(after[k] != info[k] for k in ("percent", "samples", "seed", "display"))):
        raise ValueError("Re-render both scenes with identical check cameras and settings")
    parts = [] if trial["stage"] == "lights" else list(trial["changes"])
    result = compare_checks(args.root, info, trial["response"], args.against, trial["linear"], parts, args.cache)
    result.update(stage="verify", status="supported" if result["passed"] else "hold",
                  scene_sha256=after["scene_sha256"])
    return result


def light_support(data, names):
    """Baseline luminance fractions on retained fit patches, not inferred power changes."""
    result = {}
    for view in np.unique(data.view[data.fit]):
        mask = data.fit & (data.view == view)
        total = data.rgb[mask].sum(axis=0) @ Y
        if total > 0:
            shares = Y @ data.basis[mask].sum(axis=0) / total
            result[str(view)] = dict(patches=int(mask.sum()), by_light=dict(zip(names, shares.tolist())),
                                     remainder=float(1 - shares.sum()))
    return result


def propose(args, info, response):
    trials = [read(folder / "passes.json") for folder in args.trials]
    if args.stage == "roughness":
        if not info["roughness"]:
            raise ValueError("Select materials with unlinked roughness for the bracket")
        if not trials or not min(t["step"] for t in trials) < 0 < max(t["step"] for t in trials):
            raise ValueError("Bracket the baseline with negative and positive --roughness-step renders")
        for t in trials:
            same = ("scene_sha256", "views", "materials", "seed", "samples", "percent", "base_colors", "anchors")
            if t["roughness"].keys() != info["roughness"].keys() or any(t[k] != info[k] for k in same):
                raise ValueError("Use the same scene, camera set and sampling for roughness trials")
    elif trials:
        raise ValueError("--trials applies only to roughness")
    data = pool(args.root, info, args.stage, args.linear, args.trials, args.cache)
    report = dict(stage=args.stage, scene_sha256=info["scene_sha256"], status="hold", linear=args.linear,
                  response=response, changes={}, evidence={})
    if args.stage == "lights":
        if args.diagnose_lights:
            report["diagnostic_only"] = True
        report["adjustable_lights"] = info["lights"]
        report["reference_materials"] = info.get("anchors", [])
    if data is None or not data.supported():
        report["reason"] = "Need patches in two fitting groups and a separate check group"
        return report
    report["patches"] = {"fit": int(data.fit.sum()), "check": int((~data.fit).sum())}
    if args.stage == "response":
        result, checks = response_fit(data, args.tone, args.white_balance, args.linear)
        report.update(response=result, evidence=checks, status="candidate" if result != IDENTITY else "unchanged")
        if not args.linear:
            report["display"] = compare_checks(args.root, info, result, cache=args.cache)
            if report["display"]["passed"]:
                # Even an identity curve replaces the native view transform with simple sRGB output.
                report["status"] = "candidate"
            else:
                report.update(status="hold", reason="Keep the original display transform on check views")
        return report
    anchors = info.get("anchors", [])
    if set(anchors).intersection(info["base_colors"]):
        raise ValueError("Keep reference materials separate from adjustable base colors")
    fixed = np.isin(data.material, [info["materials"][name] for name in anchors])
    report["comparison"] = "calibrated linear" if args.linear else "within-frame order"
    if args.stage == "lights":
        if anchors:
            data = data.select(fixed)
        if data.basis.shape[-1] != len(info["lights"]) or len(set(info["lights"])) != len(info["lights"]):
            raise ValueError("light names must be unique and match the rendered groups")
        values, evidence = (fit_component(data, response, "lights", True) if args.linear
                            else fit_order(data, light_names=info["lights"], diagnose_lights=args.diagnose_lights))
        report["evidence"] = evidence
        if values is None:
            report["fit_luminance_fractions"] = light_support(data, info["lights"])
        else:
            report["changes"] = dict(zip(info["lights"], values))
    else:
        for name in info[args.stage]:
            target = info["materials"][name]
            part = data.select(data.material == target)
            if args.stage == "base_colors":
                if args.linear:
                    value, evidence = fit_component(part, response, "base_colors", True)
                elif anchors:
                    value, evidence = fit_order(data.select(fixed | (data.material == target)), target)
                else:
                    value, evidence = None, {"reason": "choose separate fixed reference materials"}
            else:
                values = [t["roughness"][name] for t in trials]
                value, evidence = (roughness(part, values, response, True) if args.linear
                                   else bracket_order(part, values))
            report["evidence"][name] = evidence
            if value is not None:
                report["changes"][name] = value
    if report["changes"]:
        report["status"] = "candidate"
    return report


def preview(root, info, output, response):
    output.mkdir(parents=True, exist_ok=False)
    for row in info["views"]:
        with np.load(root / row["file"], allow_pickle=False) as data:
            image = display(data, exposure(row), response)
        Image.fromarray(image).save(output / (Path(row["file"]).stem + ".png"))


def light_setup(root, info, linear):
    """Hash the actual working inputs, ignoring the output directory."""
    h = hashlib.sha256()
    settings = {k: v for k, v in info.items() if k != "views"}
    settings.update(linear=linear, views=list(views(info)))
    h.update(json.dumps(settings, sort_keys=True, allow_nan=False).encode())
    for row in settings["views"]:
        inputs = [root / row["file"], Path(row["photo"])]
        if row.get("exclude"):
            inputs.append(Path(row["exclude"]))
        for path in inputs:
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            h.update(digest.digest())
    return h.hexdigest()


def exposure_trial(root, info, cache=None):
    """Pick one shared EV on fitting groups. Separate groups can only veto it."""
    from scipy.ndimage import distance_transform_edt
    from inspection.compare_views import supported, ssim_map
    from research.discover_items import edge_strength

    def edges(rgb, valid):
        e = edge_strength(rgb.astype(np.float32) / 255)
        return valid & (e > .032) & (e >= .9 * maximum_filter(e, 3))

    def proximity(a, b):
        return float((distance_transform_edt(~b)[a] <= 2).mean()) if a.any() and b.any() else 0.

    offsets = info["bracket_ev"]
    if not offsets or not all(0 < abs(x) <= 2 for x in offsets) or len(set(offsets)) != len(offsets):
        raise ValueError("Expected a native display bracket")
    groups = {"fit": {}, "check": {}}
    frames = {}
    for row in views(info):
        stem = (root / row["file"]).with_suffix("")
        base = load_pixels(stem.with_suffix(".png"))
        size = base.shape[1], base.shape[0]
        target, valid = photo(row, size, False, fitting=False, cache=cache)
        valid = supported(valid)
        if valid.sum() < 64:
            raise ValueError("Too few valid pixels for display comparison")
        ref = np.rint(encode(target)*255).astype(np.uint8)
        a = edges(ref, valid)
        values = []
        for j in range(-1, len(offsets)):
            image = base if j < 0 else load_pixels(stem.parent / f"{stem.name}-ev{j}.png", size=size)
            b = edges(image, valid)
            u, v = proximity(a, b), proximity(b, a)
            values.append([float(ssim_map(ref, image)[valid].mean()),
                           float(differences(ref, image)[4][valid].mean()), 2*u*v/max(u+v, 1e-12)])
        group = row.get("group", row["id"])
        frames[row["id"]] = dict(role=row["role"], group=group, values=values)
        groups[row["role"]].setdefault(group, []).append(values)

    def summary(split):
        if not split:
            return dict(groups=0, trials=[])
        values = np.array([np.mean(group, axis=0) for group in split.values()])
        gains = values[:, 1:] - values[:, :1]
        trials = []
        for j, (s, color, edge) in enumerate(gains.mean(axis=0)):
            improved = int((gains[:, j, 0] > 0).sum())
            ok = len(split) >= 2 and s > .001 and color <= 0 and edge >= -.005 and improved > len(split)/2
            trials.append(dict(ev=offsets[j], ssim_change=float(s), delta_e_change=float(color),
                               edge_f1_change=float(edge), improved=improved, passed=bool(ok)))
        return dict(groups=len(split), trials=trials)

    fit = summary(groups["fit"])
    choices = [j for j, row in enumerate(fit["trials"]) if row["passed"]]
    selected = max(choices, key=lambda j: fit["trials"][j]["ssim_change"]) if choices else None
    check = summary(groups["check"])
    ok = selected is not None and check["groups"] > 0 and check["trials"][selected]["passed"]
    return dict(stage="exposure", scene_sha256=info["scene_sha256"], display=info["display"],
                status="candidate" if ok else "hold", offset_ev=offsets[selected] if ok else None,
                fit=fit, check=check, offsets_ev=[0, *offsets],
                metrics=["ssim", "delta_e_ok", "contrast_edge_f1"], views=frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["response", "lights", "base_colors", "roughness", "verify", "preview", "exposure"])
    parser.add_argument("root", type=Path, help="New render pass directory")
    parser.add_argument("output", type=Path, help="New report JSON or preview directory")
    parser.add_argument("--tone", action="store_true", help="Also test a shared contrast and monotonic curve")
    parser.add_argument("--white-balance", action="store_true", help="Optional red and blue gains relative to green")
    parser.add_argument("--linear", action="store_true", help="Use normalized scene-linear NPY reference photographs")
    parser.add_argument("--response", type=Path, help="Apply the final display response only to previews")
    parser.add_argument("--cache", type=Path, help="Optional private directory for resized photograph copies")
    parser.add_argument("--diagnose-lights", action="store_true",
                        help="Inspect an ordinal light fit for up to 24 steps without proposing edits")
    parser.add_argument("--previous", type=Path, help="compare a previous light proposal's setup")
    parser.add_argument("--trials", type=Path, nargs="+", default=[])
    parser.add_argument("--against", type=Path, help="Pass directory from reopening the adjusted scene")
    parser.add_argument("--proposal", type=Path, help="Report used to save the adjusted scene")
    args = parser.parse_args()
    if args.diagnose_lights and (args.stage != "lights" or args.linear):
        parser.error("--diagnose-lights requires lights without --linear")
    if args.previous and args.stage != "lights":
        parser.error("--previous applies to lights only")
    if args.stage == "verify" and not (args.against and args.proposal):
        parser.error("Supply --against and --proposal to verify a trial")
    if args.stage != "verify" and (args.against or args.proposal):
        parser.error("--against and --proposal are only for verification")
    if ((args.tone or args.white_balance) and args.stage != "response") or (args.tone and args.linear):
        parser.error("Use --tone only for display photos and fit camera options in the response step")
    if args.response and args.stage != "preview":
        parser.error("A fitted camera response is for the final preview only")
    try:
        info = read(args.root / "passes.json")
        response = IDENTITY
        if args.response:
            preset = read(args.response)
            if (preset["stage"] != "response" or preset["status"] not in {"candidate", "unchanged"}
                    or preset["linear"] != args.linear):
                parser.error("Use a checked response with the same reference color space")
            if preset["scene_sha256"] != info["scene_sha256"]:
                parser.error("Estimate the response after the last scene change")
            response = preset["response"]
        if args.stage == "preview":
            preview(args.root, info, args.output, response)
            return
        if args.stage == "lights":
            setup = light_setup(args.root, info, args.linear)
        if args.stage == "exposure":
            if args.linear:
                parser.error("Exposure brackets require sRGB photos")
            result = exposure_trial(args.root, info, args.cache)
        else:
            result = verify(args, info) if args.stage == "verify" else propose(args, info, response)
        if args.stage == "lights":
            if setup != light_setup(args.root, read(args.root / "passes.json"), args.linear):
                raise ValueError("light fitting inputs changed during estimation")
            result["setup_sha256"] = setup
            if args.previous:
                old = read(args.previous)
                if old.get("stage") != "lights" or not old.get("setup_sha256"):
                    raise ValueError("expected previous lights report with a setup fingerprint")
                result["same_setup"] = old["setup_sha256"] == result["setup_sha256"]
                if result["same_setup"]:
                    print("Unchanged light fitting setup. Verify the intended change.", file=sys.stderr)
        payload = json.dumps(result, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as f:
            f.write(payload + "\n")
        print(result["stage"], result["status"], result.get("response", {}).get("model", ""),
              result.get("changes", result.get("supported_parts", [])))
    except (OSError, ValueError, KeyError, TypeError, np.linalg.LinAlgError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
