"""Queue localized, inspectable photo/render differences, then recheck the same regions."""

import argparse
import hashlib
from collections import Counter, defaultdict
import json
import sys
from zipfile import BadZipFile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audit_evidence import reference_key
from color_difference import differences
from image_pixels import load_pixels
from inspection.audit_parts import load_ids, read_manifest
from inspection.checkpoints import Checkpoint, digest
from inspection.compare_views import RADIUS, ssim_map, supported
from view_registration import registration, require_measurement_camera


def working_reference(base, view, alignment):
    if view.get("camera_bundle"):
        require_measurement_camera(view, json.loads((base / view["camera_bundle"]).read_bytes()))
    photo = load_pixels(base / view["photo"])
    h, w = photo.shape[:2]
    valid = np.ones((h, w), bool)
    for key in ("motion_exclude", "image_exclude", "exclude"):
        if view.get(key):
            valid &= ~load_pixels(base / view[key], mask=True, size=(w, h))
    digest = hashlib.sha256(str(photo.shape).encode())
    digest.update(photo)
    return photo, valid, reference_key(base, view, alignment, digest.hexdigest(), valid)


def working_pair(base, view, alignment, box=None):
    photo, valid, stamp = working_reference(base, view, alignment)
    h, w = valid.shape
    if "render_crop" not in view:
        return photo, load_pixels(base / view["render"], size=(w, h)), valid, stamp
    if box is None:
        raise ValueError("partial renders only support fixed rechecks")
    x, y, r, b = view["render_crop"]
    u, v, a, d = box
    if not (0 <= x <= max(0, u-RADIUS) and min(w, a+RADIUS) <= r <= w and
            0 <= y <= max(0, v-RADIUS) and min(h, d+RADIUS) <= b <= h):
        raise ValueError("crop must include the original box and SSIM halo")
    render = np.zeros_like(photo)
    render[y:b, x:r] = load_pixels(base / view["render"], size=(r-x, b-y))
    valid[:y] = valid[b:] = False
    valid[:, :x] = valid[:, r:] = False
    return photo, render, valid, stamp


def scaled(rgb, size):
    return np.asarray(Image.fromarray(rgb).resize(size, Image.Resampling.BOX))


def peaks(photo, render, valid, previous, edge, skip=()):
    """Screen overlapping windows. Recompute all reported scores at native resolution."""
    h, w = valid.shape
    scale = min(1., edge / max(h, w))
    width, height = max(1, round(w * scale)), max(1, round(h * scale))
    size = width, height
    if min(size) < 2 * RADIUS + 1:
        return
    a, b = scaled(photo, size), scaled(render, size)
    allowed = supported(scaled((~valid).astype(np.uint8) * 255, size) == 0)
    sim = ssim_map(a, b)
    maps = {"structure": 1 - sim, "color": differences(a, b)[4]}
    if previous is not None:
        maps["regression"] = ssim_map(a, scaled(previous, size)) - sim
    for fraction in (.16, .32):
        side = max(11, round(min(size) * fraction))
        step = max(1, side // 2)
        xs = np.unique(np.r_[np.arange(0, width - side + 1, step), width - side])
        ys = np.unique(np.r_[np.arange(0, height - side + 1, step), height - side])
        x, y = np.meshgrid(xs, ys)

        def sums(values):
            t = np.pad(values, ((1, 0), (1, 0))).cumsum(0, dtype=float).cumsum(1)
            return t[y + side, x + side] - t[y, x + side] - t[y + side, x] + t[y, x]

        count = sums(allowed)
        eligible = count >= .7 * side**2
        for l, t, r, btm in skip:
            dx = np.maximum(0, np.minimum(x+side, r*width/w) - np.maximum(x, l*width/w))
            dy = np.maximum(0, np.minimum(y+side, btm*height/h) - np.maximum(y, t*height/h))
            overlap = min(side**2, (r-l)*(btm-t)*width*height/(w*h))
            eligible &= dx * dy < .25 * overlap
        for label, values in maps.items():
            scores = np.where(eligible, sums(values * allowed) / np.maximum(count, 1), -1)
            j, i = np.unravel_index(scores.argmax(), scores.shape)
            score = float(scores[j, i])
            if score <= (0.01 if label == "regression" else 1e-6):
                continue
            left, top = int(xs[i]), int(ys[j])
            box = [round(left*w/width), round(top*h/height),
                   round((left+side)*w/width), round((top+side)*h/height)]
            yield dict(signal=label, priority=score, box=box)


def shortlist(candidates, limit):
    """Rotate signals, preferring different camera groups over redundant crops."""
    ordered = sorted(candidates, key=lambda r: -r["priority"])
    result, used = [], set()
    for key in ("group", "view"):
        used = {r[key] for r in result}
        while len(result) < limit:
            n = len(result)
            for signal in ("regression", "structure", "color"):
                row = next((r for r in ordered if r[key] not in used and r["signal"] == signal), None)
                if row is not None:
                    result.append(row)
                    used.add(row[key])
                    if len(result) == limit:
                        break
            if len(result) == n:
                break
    return result


def measure(pair, box, view, parts, base):
    photo, render, valid, _ = pair
    h, w = valid.shape
    x, y, x1, y1 = box
    if not (0 <= x < x1 <= w and 0 <= y < y1 <= h):
        raise ValueError("crop outside reference")
    # Include the original SSIM halo when measuring a fixed crop.
    a, b = max(0, x - RADIUS), max(0, y - RADIUS)
    region = np.s_[b:y1+RADIUS, a:x1+RADIUS]
    inner = np.s_[y-b:y1-b, x-a:x1-a]
    support = supported(valid[region])[inner]
    if not support.any():
        raise ValueError("no supported pixels")
    ssim = ssim_map(photo[region], render[region])[inner]
    delta = differences(photo[region], render[region])[:, inner[0], inner[1]]
    result = dict(ssim=float(ssim[support].mean()), delta_e_ok=float(delta[4][support].mean()),
                  render_minus_photo_L=float(delta[0][support].mean()), pixels=int(support.sum()))
    if view.get("render_ids"):
        names = {spec["index"]: name for name, spec in parts.items()}
        ids = load_ids(base / view["render_ids"], (h, w), {0, *names})[y:y1, x:x1]
        weights = np.bincount(ids[support].astype(int), weights=np.maximum(0, 1 - ssim[support]))
        result["visible_error_share"] = [
            dict(part=names.get(int(i)), share=float(weights[i] / weights.sum()))
            for i in np.argsort(-weights)[:3] if weights[i] > 0]
    return result


def quiet_recheck(item, pair, previous):
    """Small changes on all three scales. Score averages alone can hide a moving error."""
    delta = item["change"]
    if abs(delta["ssim"]) >= .01 or abs(delta["delta_e_ok"]) >= .005:
        return False
    x, y, r, b = item["box"]
    crop = np.s_[y:b, x:r]
    valid = pair[2][crop]
    change = pair[1][crop][valid].astype(np.int16) - previous[crop][valid]
    return np.abs(change).mean() < 2


def panel(pair, row, previous, number):
    photo, render, valid, _ = pair
    x, y, x1, y1 = row["box"]
    pad = max(x1 - x, y1 - y) // 4
    left, top = max(0, x-pad), max(0, y-pad)
    rect = np.s_[top:y1+pad, left:x1+pad]
    images = [("Photo", photo)] + ([("Before", previous)] if previous is not None else []) + [("Render", render)]
    out = Image.new("RGB", (300 * len(images), 324), "#161a20")
    draw = ImageDraw.Draw(out)
    for i, (label, rgb) in enumerate(images):
        tile = Image.fromarray(np.where(valid[rect][:, :, None], rgb[rect], 45).astype(np.uint8))
        sx, sy = tile.size
        tile.thumbnail((296, 296))
        offset = i * 300 + (300 - tile.width) // 2
        out.paste(tile, (offset, 25))
        draw.text((i*300+8, 5), f"{number}   {label}   /   {row['signal']}   /   {row['view'][:16].encode('ascii', 'replace').decode()}", fill="white")
        draw.rectangle((offset+(x-left)*tile.width/sx, 25+(y-top)*tile.height/sy,
                        offset+(x1-left)*tile.width/sx-1, 25+(y1-top)*tile.height/sy-1), outline="#29dfbd")
    return out


def review(manifest, output, limit=3, edge=768, recheck=None, skip=(), *, diagnose=False, track=None):
    parts, views, alignment = read_manifest(manifest, include_alignment=True)
    base = manifest.parent
    fit = {v["id"]: v for v in views if v["role"] == "fit" and registration(v) == "verified"}
    if not fit:
        raise ValueError("no verified fitting views")
    if track and (skip or recheck or any(v.get("baseline_render") for v in fit.values())):
        raise ValueError("tracked screens cannot mix in manual baselines, skips or rechecks")
    checkpoint = Checkpoint(output, track) if track else None
    if recheck:
        selected = json.loads(recheck.read_bytes())["items"]
        if not selected or any(row["view"] not in fit for row in selected):
            raise ValueError("need all original fitting views for a recheck")
    else:
        seen = defaultdict(list)
        for path in skip:
            for item in json.loads(path.read_bytes())["items"]:
                seen[item["view"], item["reference"]].append(item["box"])
        candidates = []
        for key, v in fit.items():
            pair = working_pair(base, v, alignment)
            photo, render, valid, stamp = pair
            prev = None
            if checkpoint:
                prev = checkpoint.register(base, v, pair)
            elif v.get("baseline_render"):
                prev = load_pixels(base / v["baseline_render"], size=valid.shape[::-1])
            for row in peaks(photo, render, valid, prev, edge, seen[key, stamp]):
                row.update(view=key, group=v.get("group", key), reference=stamp)
                candidates.append(row)
        selected = shortlist(candidates, limit)
    matched = set(checkpoint.matched) if checkpoint else set()
    fixed = [r for r in checkpoint.items if r["view"] in matched] if checkpoint else []
    cards, items, fixed_cards, rechecked = [], [], [], []
    # Measure the previous shortlist first. Only ordinary, exact repeats may yield a slot.
    quiet = {}
    ordinary = ("structure", "color")
    for idx, row in enumerate(fixed + selected):
        pinned = idx < len(fixed)
        same_box = pinned or recheck is not None
        v = fit[row["view"]]
        pair = working_pair(base, v, alignment, row["box"] if same_box else None)
        if same_box and (row.get("projection") != v.get("projection") or
                         row.get("render_settings") != v.get("render_settings")):
            raise ValueError("evaluated camera or render settings changed")
        if pair[-1] != row["reference"]:
            raise ValueError("photo, camera, group or exclusion changed")
        if checkpoint and digest(pair[1]) != checkpoint.frames[row["view"]]["sha256"]:
            raise ValueError("current render changed during screening")
        repeat = quiet.get((row["view"], tuple(row["box"])))
        if not same_box and repeat and row["signal"] in ordinary:
            repeat["paused"] = True
            # Keep the camera and signal, so no other slot (including regressions) moves.
            alternatives = peaks(*pair[:3], None, edge, [row["box"]])
            best = max((r for r in alternatives if r["signal"] == row["signal"]),
                       key=lambda r: r["priority"], default=None)
            if best is None:
                continue
            row = dict(row, **best)
        current = measure(pair, row["box"], v, parts, base)
        old = None
        if row["view"] in matched:
            old = checkpoint.load(row["view"], pair[2].shape[::-1])
        elif not recheck and v.get("baseline_render"):
            old = load_pixels(base / v["baseline_render"], size=pair[2].shape[::-1])
        if same_box:
            before = row["current"]
        elif old is not None:
            before = measure((pair[0], old, *pair[2:]), row["box"], {}, {}, base)
        else:
            before = None
        item = {key: row[key] for key in ("view", "group", "reference", "box", "signal")}
        if v.get("projection"):
            item["projection"] = v["projection"]
        if v.get("render_settings"):
            item["render_settings"] = v["render_settings"]
        item["current"] = current
        if before:
            item["before"] = before
            item["change"] = {k: current[k] - before[k] for k in ("ssim", "delta_e_ok")}
        if not same_box and item["signal"] == "regression" and item["change"]["ssim"] >= 0:
            item["signal"] = "scale_disagreement"
        if pinned:
            item.update(signal="recheck", previous_signal=row["signal"])
            if row["signal"] in ordinary and quiet_recheck(item, pair, old):
                quiet[row["view"], tuple(row["box"])] = item
        if diagnose:
            from inspection.diagnosis import evidence
            try:
                item["diagnosis"] = evidence(pair, row["box"], v, base, parts)
            except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
                item["diagnosis"] = dict(candidates=[], unavailable=str(error),
                                         next_check="check optional evidence and rerun")
        batch, images = (rechecked, fixed_cards) if pinned else (items, cards)
        batch.append(item)
        images.append(panel(pair, item, old, len(batch)))
    output.mkdir(parents=True, exist_ok=False)
    for name, images in (("review.png", cards), ("recheck.png", fixed_cards)):
        if not images:
            continue
        board = Image.new("RGB", (max(c.width for c in images), 324*len(images)), "#161a20")
        for i, card in enumerate(images):
            board.paste(card, (0, 324*i))
        board.save(output / name)
    report = dict(mode="recheck" if recheck else "screen", inspected=len(items) if recheck else len(fit), items=items)
    if checkpoint:
        report.update(checkpoint=checkpoint.summary(), rechecked=rechecked)
    data = (json.dumps(report, ensure_ascii=False, indent=2)+"\n").encode("utf-8")
    (output / "review.json").write_bytes(data)
    if checkpoint:
        checkpoint.commit(data)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--limit", type=int, default=3)
    cli.add_argument("--edge", type=int, default=768, help="screening long edge, in pixels")
    cli.add_argument("--diagnose", action="store_true", help="Suggest further checks on full frames")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--track", choices=["start", "next"],
                      help="start a fresh production or compare to its last full screen in the same output parent")
    mode.add_argument("--skip", type=Path, action="append", default=[],
                      help="deprioritize previously inspected crops on matching references (repeatable)")
    mode.add_argument("--recheck", type=Path, help="prior review.json to measure on the same crops")
    args = cli.parse_args()
    if not 1 <= args.limit <= 12 or args.edge < 64:
        cli.error("use 1–12 crops and an edge of at least 64")
    report = review(args.manifest, args.output, args.limit, args.edge, args.recheck, args.skip,
                    diagnose=args.diagnose, track=args.track)
    if args.track:
        info = report["checkpoint"]
        print("Previous:", info["previous"], "paired:", len(info["paired"]), "unpaired:", len(info["skipped"]),
              "rechecked:", len(report["rechecked"]), "deferred:", len(info["deferred"]),
              "paused:", sum(bool(r.get("paused")) for r in report["rechecked"]))
        for reason, count in Counter(info["skipped"].values()).items():
            if reason != "no_previous_view":
                print("Current only:", reason, count)
    for row in report["items"] + report.get("rechecked", []):
        print(row["view"], row["signal"], row["box"], row["current"], row.get("change", ""))
    if not report["items"] and not report.get("rechecked"):
        print("No supported candidate. Check framing, exclusions and screening scale.")
