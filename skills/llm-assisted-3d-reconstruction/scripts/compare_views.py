"""Compare one registered photograph and render. All coordinates are image pixels."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

RADIUS = 5
LUMA = np.array([0.2126, 0.7152, 0.0722])
CROSS = ndi.generate_binary_structure(2, 1)


def load_pixels(path, *, mask=False, size=None):
    with Image.open(path) as image:
        if size is not None and image.size != size:
            raise ValueError(f"{path}: expected {size}, got {image.size}")
        if mask:
            if image.mode not in ("1", "L"):
                raise ValueError(f"{path}: expected a binary or 8-bit grayscale mask")
            return np.asarray(image.convert("L")) >= 128
        if image.mode in ("RGBA", "LA") and image.getchannel("A").getextrema() != (
            255,
            255,
        ):
            raise ValueError(
                f"{path}: composite transparency onto the comparison background first"
            )
        if image.mode not in ("RGB", "RGBA", "L", "LA"):
            raise ValueError(f"{path}: supply an opaque, 8-bit RGB or grayscale image")
        return np.array(image.convert("RGB"))


def supported(mask):
    # Match the SSIM window and reflected image border exactly.
    return ndi.minimum_filter(mask, size=2 * RADIUS + 1, mode="mirror")


def ssim_map(a, b):
    def blur(x):
        return ndi.gaussian_filter(x, 1.5, radius=RADIUS, mode="mirror")

    x, y = a @ LUMA / 255, b @ LUMA / 255
    mx, my = blur(x), blur(y)
    vx = np.maximum(0, blur(x * x) - mx * mx)
    vy = np.maximum(0, blur(y * y) - my * my)
    cov = blur(x * y) - mx * my
    return (
        (2 * mx * my + 0.01**2)
        / (mx * mx + my * my + 0.01**2)
        * (2 * cov + 0.03**2)
        / (vx + vy + 0.03**2)
    )


def average(values, valid):
    count = int(np.count_nonzero(valid))
    return {
        "window_centers": count,
        "ssim": float(values[valid].mean()) if count else None,
    }


def visible_outline(mask, valid):
    edge = mask & ~ndi.binary_erosion(mask, structure=CROSS)
    return edge & ndi.binary_erosion(valid, structure=CROSS, border_value=1)


def contour_metrics(photo, render, valid):
    a, b = photo & valid, render & valid
    union = int(np.count_nonzero(a | b))
    overlap = int(np.count_nonzero(a & b))
    ea, eb = visible_outline(photo, valid), visible_outline(render, valid)
    p95 = None
    if ea.any() and eb.any():
        # Use the worse of the two directions so a long contour cannot dominate a short one.
        ab = ndi.distance_transform_edt(~eb)[ea]
        ba = ndi.distance_transform_edt(~ea)[eb]
        p95 = max(float(np.percentile(ab, 95)), float(np.percentile(ba, 95)))
    return {
        "iou": overlap / union if union else None,
        "boundary_p95_px": p95,
        "missing_px": int(np.count_nonzero(a & ~b)),
        "excess_px": int(np.count_nonzero(b & ~a)),
    }


def shape_diagnostic(photo_mask, render_mask, valid):
    """Align bounding-box centers and heights on a separate diagnostic canvas."""
    centers = []
    crops = []
    for mask in (photo_mask, render_mask):
        box = Image.fromarray(mask).getbbox()
        if box is None:
            return {"iou": None, "reason": "missing_visible_part"}, None
        x0, y0, x1, y1 = box
        if x0 == 0 or y0 == 0 or x1 == mask.shape[1] or y1 == mask.shape[0]:
            return {"iou": None, "reason": "touches_image_border"}, None
        if np.any(~valid & ndi.binary_dilation(mask, structure=CROSS)):
            return {"iou": None, "reason": "touches_exclusion"}, None
        centers.append(((x0 + x1) / 2, (y0 + y1) / 2))
        crops.append(Image.fromarray(mask[y0:y1, x0:x1]))
    reference, candidate = crops
    height = min(reference.height, candidate.height)
    widths = [max(1, round(im.width * height / im.height)) for im in crops]
    canvas_width = max(widths)
    aligned = []
    for crop, width in zip(crops, widths):
        canvas = np.zeros((height, canvas_width), dtype=bool)
        left = (canvas_width - width) // 2
        canvas[:, left:left + width] = np.asarray(
            crop.resize((width, height), Image.Resampling.NEAREST)
        )
        aligned.append(canvas)
    a, b = aligned
    union = np.count_nonzero(a | b)
    delta = [render - photo for photo, render in zip(*centers)]
    result = {
        "iou": float(np.count_nonzero(a & b) / union) if union else None,
        "comparison_height_px": height,
        "render_minus_photo_center_xy_px": delta,
        "render_to_photo_height_ratio": candidate.height / reference.height,
    }
    return result, aligned


def grid_size(value):
    try:
        cols, rows = map(int, value.lower().split("x"))
        if cols > 0 and rows > 0:
            return cols, rows
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("use positive COLSxROWS, e.g. 4x3")


def grid_scores(values, valid, grid):
    height, width = values.shape
    cols, rows = grid
    cells = []
    for row in range(rows):
        for col in range(cols):
            x0, x1 = col * width // cols, (col + 1) * width // cols
            y0, y1 = row * height // rows, (row + 1) * height // rows
            area = np.s_[y0:y1, x0:x1]
            cells.append(
                {"box_xyxy": [x0, y0, x1, y1], **average(values[area], valid[area])}
            )
    return cells


def compare(args):
    photo = load_pixels(args.photo)
    height, width = photo.shape[:2]
    size = width, height
    render = load_pixels(args.render, size=size)
    cols, rows = args.grid
    if cols > width or rows > height:
        raise ValueError("grid exceeds image dimensions")
    if args.overlay_dir is not None and not args.part:
        raise ValueError("--overlay-dir requires --part")
    if args.shape_diagnostic and not args.part:
        raise ValueError("--shape-diagnostic requires --part")
    valid = np.ones((height, width), dtype=bool)
    if args.exclude:
        valid &= ~load_pixels(args.exclude, mask=True, size=size)
    usable = supported(valid)
    values = ssim_map(photo, render)
    report = {
        "image_size": list(size),
        "grid_shape": [cols, rows],
        "overall": average(values, usable),
        "grid": grid_scores(values, usable, args.grid),
        "regions": {},
        "parts": {},
    }
    for name, path in args.region:
        if name in report["regions"]:
            raise ValueError(f"duplicate region: {name}")
        mask = load_pixels(path, mask=True, size=size)
        report["regions"][name] = average(values, usable & supported(mask))
    overlays = []
    for index, (name, reference, candidate) in enumerate(args.part, start=1):
        if name in report["parts"]:
            raise ValueError(f"duplicate part: {name}")
        a, b = (
            load_pixels(path, mask=True, size=size) for path in (reference, candidate)
        )
        metrics = contour_metrics(a, b, valid)
        metrics.update(average(values, usable & supported(a)))
        report["parts"][name] = metrics
        if args.shape_diagnostic:
            diagnostic, aligned = shape_diagnostic(a, b, valid)
            metrics["shape_diagnostic"] = diagnostic
            if aligned is not None and args.overlay_dir is not None:
                normalized_photo, normalized_render = aligned
                pixels = np.zeros((*normalized_photo.shape, 3), dtype=np.uint8)
                pixels[normalized_photo & normalized_render] = (200, 200, 200)
                pixels[normalized_photo & ~normalized_render] = (255, 70, 40)
                pixels[normalized_render & ~normalized_photo] = (0, 180, 255)
                filename = f"part-{index:03d}-shape.png"
                overlays.append((filename, Image.fromarray(pixels)))
                diagnostic["overlay"] = filename
        if args.overlay_dir is not None:
            pixels = photo // 2
            pixels[~valid] = 0
            pixels[valid & a & ~b] = (255, 70, 40)
            pixels[valid & b & ~a] = (0, 180, 255)
            filename = f"part-{index:03d}.png"
            overlays.append((filename, Image.fromarray(pixels)))
            metrics["overlay"] = filename
    ious = [m["iou"] for m in report["parts"].values() if m["iou"] is not None]
    report["macro_iou"] = sum(ious) / len(ious) if ious else None
    if overlays:
        args.overlay_dir.mkdir(parents=True, exist_ok=False)
        for name, image in overlays:
            image.save(args.overlay_dir / name)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: compare_views.py photo.png render.png --grid 4x3",
    )
    parser.add_argument("photo")
    parser.add_argument("render")
    parser.add_argument("--grid", type=grid_size, default=(4, 3), metavar="COLSxROWS")
    parser.add_argument(
        "--exclude", metavar="MASK", help="white pixels are excluded from all scores"
    )
    parser.add_argument(
        "--region",
        nargs=2,
        action="append",
        default=[],
        metavar=("NAME", "MASK"),
        help="SSIM in a reference region (repeatable)",
    )
    parser.add_argument(
        "--part",
        nargs=3,
        action="append",
        default=[],
        metavar=("NAME", "PHOTO_MASK", "RENDER_MASK"),
        help="visible silhouettes and reference-interior SSIM (repeatable)",
    )
    parser.add_argument(
        "--overlay-dir",
        type=Path,
        help="write missing/excess overlays into a new directory",
    )
    parser.add_argument("--shape-diagnostic", action="store_true",
                        help="also compare complete part silhouettes at a shared center and height")
    args = parser.parse_args(argv)
    try:
        report = compare(args)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"compare_views: {exc}\n")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    sys.exit(main())
