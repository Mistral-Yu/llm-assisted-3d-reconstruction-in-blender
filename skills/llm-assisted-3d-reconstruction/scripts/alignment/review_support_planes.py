"""Show observed tracks or matched landmarks for candidate support planes."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alignment.estimate_part_placements import image_tracks, read_points
from cameras.prepare_camera import colmap as camera_record
from view_registration import require_registered

COLORS = ((54, 238, 250), (255, 153, 48), (240, 92, 223), (145, 249, 141))


def colmap_observations(colmap, names, definitions):
    tracks = image_tracks(colmap / "images.txt", names)
    points = read_points(colmap / "points3D.txt", {
        point for items in tracks.values() for _, _, point in items
    })
    ids = np.asarray(list(points))
    xyz = np.asarray(list(points.values()), dtype=float).reshape(-1, 3)
    if not np.isfinite(xyz).all():
        raise ValueError("nonfinite COLMAP point coordinates")
    inliers = [set(ids[np.abs((xyz - origin) @ normal) <= tol])
               for origin, normal, tol in definitions]

    def observations(name):
        size, _, _, _ = camera_record(colmap, name)
        return size, (
            (u, v, [j for j, members in enumerate(inliers) if point in members])
            for u, v, point in tracks[name]
        )
    return observations


def landmark_observations(base, view, definitions):
    bundle = base / view["camera"]
    camera = json.loads(bundle.read_bytes())
    if camera["schema"] != 1:
        raise ValueError(f"{bundle}: unsupported prepared camera schema")
    source = base / view["observations"]
    points = np.asarray(json.loads(source.read_bytes()), dtype=float)
    if points.ndim != 2 or points.shape[1] != 5 or not len(points) or not np.isfinite(points).all():
        raise ValueError(f"{source}: expected nonempty finite rows [X,Y,Z,u,v]")
    memberships = np.column_stack([
        np.abs((points[:, :3] - origin) @ normal) <= tol
        for origin, normal, tol in definitions
    ])
    observations = ((u, v, np.flatnonzero(inliers).tolist())
                    for (u, v), inliers in zip(points[:, 3:], memberships))
    return bundle.parent / "photo.png", tuple(camera["size"]), observations


def annotate(colmap, manifest, output):
    data = json.loads(manifest.read_bytes())
    views = data["views"]
    planes = data["planes"]
    for view in views:
        require_registered(view)
    names = {view["image"] for view in views}
    if not names or len(names) != len(views) or any(
        view.get("role", "review") not in {"fit", "review"} for view in views
    ):
        raise ValueError("supply distinct fitting or review photos")
    if not 1 <= len(planes) <= len(COLORS) or len({p["id"] for p in planes}) != len(planes):
        raise ValueError("supply one to four uniquely named plane candidates")
    definitions = []
    for plane in planes:
        origin, normal = np.asarray([plane["origin"], plane["normal"]], dtype=float)
        norm = np.linalg.norm(normal)
        tol = float(plane["tolerance"])
        if origin.shape != (3,) or not np.isfinite([*origin, *normal, norm, tol]).all() or min(norm, tol) <= 0:
            raise ValueError(f"{plane['id']}: expected finite 3D origin, nonzero normal and positive tolerance")
        definitions.append((origin, normal / norm, tol))
    if colmap is not None:
        matches = colmap_observations(colmap, names, definitions)
        method, count_key = "observed COLMAP coordinates", "tracks"
    else:
        method, count_key = "matched landmark observations", "landmarks"

    output.mkdir(parents=True, exist_ok=False)
    results = []
    for index, view in enumerate(views):
        if colmap is not None:
            size, observations = matches(view["image"])
            photo = manifest.parent / view["photo"]
        else:
            photo, size, observations = landmark_observations(manifest.parent, view, definitions)
        with Image.open(photo) as source:
            if source.getexif().get(274, 1) != 1:
                raise ValueError(f"{photo}: supply a raster in the camera observation orientation")
            image = source.convert("RGB")
        if image.size != size:
            raise ValueError(f"{photo}: expected matching camera raster {size}, got {image.size}")
        image.thumbnail((1100, 780), Image.Resampling.LANCZOS)
        sx, sy = image.width / size[0], image.height / size[1]
        layers = Image.new("RGBA", image.size)
        dots = ImageDraw.Draw(layers)
        counts = [0] * len(planes)
        overlaps = 0
        for u, v, matched in observations:
            if not (0 <= u < size[0] and 0 <= v < size[1]):
                continue
            if not matched:
                continue
            for j in matched:
                counts[j] += 1
            overlaps += len(matched) > 1
            x, y = sx * u, sy * v
            rgb = COLORS[matched[0]] if len(matched) == 1 else (255, 255, 255)
            dots.ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), fill=(*rgb, 200))
        sheet = Image.new("RGB", (image.width * 2, image.height + 22), "#171a1e")
        sheet.paste(image, (0, 22))
        sheet.paste(Image.alpha_composite(image.convert("RGBA"), layers), (image.width, 22))
        labels = ImageDraw.Draw(sheet)
        labels.text((6, 5), "Original photo", fill="white")
        labels.text((image.width + 6, 5), "Observed points | overlaps in white", fill="white")
        filename = f"view-{index + 1:02d}.jpg"
        sheet.save(output / filename, quality=90)
        results.append({"image": view["image"], "comparison": filename, f"overlap_{count_key}": overlaps,
                        count_key: {p["id"]: n for p, n in zip(planes, counts)}})
    summary = {
        "status": "visual_review_required",
        "method": f"{method}; candidate geometry and semantic labels are unverified",
        "planes": [{"id": p["id"], "rgb": rgb} for p, rgb in zip(planes, COLORS)],
        "views": results,
    }
    (output / "review.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("colmap", nargs="?", type=Path, help="matching COLMAP text reconstruction; omit to use matched landmarks")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="new output directory")
    args = parser.parse_args()
    try:
        annotate(args.colmap, args.manifest, args.output)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
