"""Review a candidate texture crop before reuse. All inputs share the crop's grid."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import find_objects, gaussian_filter, label, sobel

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from image_pixels import load_pixels


def screen(patch, mask=None, depth=None, peer=None):
    h, w = patch.shape[:2]
    if min(h, w) < 8:
        raise ValueError("use a patch at least 8 pixels across")
    flags = []
    result = dict(review=flags, size=[w, h])

    rgb = patch.astype(np.float32) / 255
    # Look for connected, unusually strong boundaries within a textured patch.
    def edges(channel):
        smoothed = gaussian_filter(channel, 1.2)
        return np.hypot(sobel(smoothed, 0), sobel(smoothed, 1)) / 8

    grad = np.maximum.reduce([edges(channel) for channel in rgb.transpose(2, 0, 1)])
    median = np.median(grad)
    limit = max(.03, median + 8 * np.median(abs(grad - median)))
    components, _ = label(grad > limit, structure=np.ones((3, 3)))
    largest = int(np.bincount(components.ravel())[1:].max(initial=0))
    result["largest_edge_pixels"] = largest
    # Isolated speckles can contain many edge pixels in a small area.
    extent = max((max(s.stop - s.start for s in box) for box in find_objects(components)), default=0)
    result["longest_edge_span_px"] = extent
    if extent >= max(6, .15 * min(w, h)):
        flags.append("strong_internal_edge")
    if mask is not None:
        result["target_fraction"] = float(mask.mean())
        if not mask.all():
            flags.append("outside_target")
    if depth is not None:
        if depth.shape != (h, w) or depth.dtype.kind not in "fiu":
            raise ValueError("expected a numeric depth raster matching the crop")
        valid = np.isfinite(depth) & (depth > 0)
        if not valid.all():
            flags.append("missing_depth")
        jumps = 0
        for z, ok in ((depth, valid), (depth.T, valid.T)):
            keep = ok[:-1] & ok[1:]
            a, b = z[:-1][keep].astype(float), z[1:][keep].astype(float)
            jumps += int((abs(a - b) > .05 * np.minimum(a, b)).sum())
        result["depth_jumps"] = jumps
        if jumps:
            flags.append("depth_discontinuity")
    if peer is not None:
        other = peer.astype(np.float32) / 255
        a, b = (x - x.mean(axis=(0, 1)) for x in (rgb, other))
        if min(a.std(), b.std()) < .01:
            flags.append("weak_texture")
        else:
            result["peer_correlation"] = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
            if result["peer_correlation"] < .65:
                flags.append("check_alignment_or_pattern")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patch", type=Path)
    parser.add_argument("--mask", type=Path, help="white = target surface")
    parser.add_argument("--depth", type=Path, help="positive camera depth NPY")
    parser.add_argument("--peer", type=Path, help="already aligned independent working crop")
    parser.add_argument("--tile", type=Path, help="new PNG path for a 3 by 3 repeat preview")
    args = parser.parse_args()
    try:
        patch = load_pixels(args.patch)
        size = patch.shape[1::-1]
        mask = load_pixels(args.mask, mask=True, size=size) if args.mask else None
        peer = load_pixels(args.peer, size=size) if args.peer else None
        depth = np.load(args.depth, allow_pickle=False) if args.depth else None
        result = screen(patch, mask, depth, peer)
        if args.tile:
            tile = Image.fromarray(patch)
            tile.thumbnail((512, 512), Image.Resampling.LANCZOS)
            preview = Image.fromarray(np.tile(np.asarray(tile), (3, 3, 1)))
            with args.tile.open("xb") as out:
                preview.save(out, format="PNG")
        print(json.dumps(result, allow_nan=False))
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
