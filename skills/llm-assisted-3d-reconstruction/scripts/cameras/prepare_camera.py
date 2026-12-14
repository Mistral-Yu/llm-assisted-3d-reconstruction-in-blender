"""Prepare one calibrated view and, only when needed, rectify its photograph."""

import argparse
import csv
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def numbers(text, count):
    values = np.array([float(v) for v in (text or "").split()])
    if len(values) != count or not np.isfinite(values).all():
        raise ValueError(f"expected {count} finite numbers")
    return values


def pose(rotation, center):
    if not np.isfinite(center).all():
        raise ValueError("invalid camera center")
    rotation = np.asarray(rotation)
    if not (
        np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5)
        and np.isclose(np.linalg.det(rotation), 1, atol=1e-5)
    ):
        raise ValueError("camera basis is not a proper rotation")
    transform = np.eye(4)
    transform[:3, :3] = rotation @ np.diag([1, -1, -1])
    transform[:3, 3] = center
    return transform.tolist()


def colmap(folder, name):
    """Read COLMAP text output without materializing all observations."""
    with (folder / "images.txt").open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            record = line.strip().split(maxsplit=9)
            if len(record) != 10:
                raise ValueError("invalid COLMAP image record")
            features = next(stream, None)
            points = features.split() if features is not None else []
            if features is None or len(points) % 3 or (
                points and not points[-1].lstrip("-").isdigit()
            ):
                raise ValueError(
                    "invalid COLMAP images.txt: each pose needs a POINTS2D row "
                    "(an empty line is valid). Use colmap model_converter."
                )
            if record[-1] == name:
                break
        else:
            raise ValueError(f"image not registered: {name}")
    row = next(
        (
            l.split()
            for l in (folder / "cameras.txt").read_text(encoding="utf-8-sig").splitlines()
            if l.split() and l.split()[0] == record[8]
        ),
        None,
    )
    if row is None:
        raise ValueError("missing COLMAP camera")
    _, model, w, h, *params = row
    if model in ("PINHOLE", "OPENCV", "FULL_OPENCV"):
        fx, fy, cx, cy = map(float, params[:4])
        tail = params[4:]
    elif model in ("SIMPLE_PINHOLE", "SIMPLE_RADIAL", "RADIAL"):
        f, cx, cy = map(float, params[:3])
        fx = fy = f
        tail = params[3:]
    else:
        raise ValueError(
            f"unsupported COLMAP lens {model}; export an undistorted PINHOLE workspace"
        )
    keys = {
        "PINHOLE": (),
        "SIMPLE_PINHOLE": (),
        "SIMPLE_RADIAL": ("k1",),
        "RADIAL": ("k1", "k2"),
        "OPENCV": ("k1", "k2", "p1", "p2"),
        "FULL_OPENCV": ("k1", "k2", "p1", "p2", "k3", "den1", "den2", "den3"),
    }[model]
    distortion = dict(zip(keys, map(float, tail), strict=True))
    q = numbers(" ".join(record[1:5]), 4)
    if not np.isclose(np.linalg.norm(q), 1, atol=1e-5):
        raise ValueError("non-unit COLMAP quaternion")
    # COLMAP stores a scalar-first world-to-camera quaternion.
    wq, x, y, z = q / np.linalg.norm(q)
    r = np.array([
        [1 - 2 * (y*y + z*z), 2 * (x*y - wq*z), 2 * (x*z + wq*y)],
        [2 * (x*y + wq*z), 1 - 2 * (x*x + z*z), 2 * (y*z - wq*x)],
        [2 * (x*z - wq*y), 2 * (y*z + wq*x), 1 - 2 * (x*x + y*y)],
    ]).T
    return (
        (int(w), int(h)),
        (fx, fy, cx, cy),
        distortion,
        pose(r, -r @ numbers(" ".join(record[5:8]), 3)),
    )


def metashape(path, name, frame):
    chunks = ET.parse(path).getroot().findall("./chunk")
    if len(chunks) != 1:
        raise ValueError("export one Metashape chunk at a time")
    chunk = chunks[0]
    cameras = [c for c in chunk.findall(".//cameras//camera") if c.get("label") == name]
    if len(cameras) != 1:
        raise ValueError(f"expected one registered camera labeled {name}")
    camera = cameras[0]
    sensor = chunk.find(f"./sensors/sensor[@id='{camera.attrib['sensor_id']}']")
    pose_owner = camera
    if camera.find("transform") is None and camera.get("master_id") is not None:
        pose_owner = chunk.find(
            f".//cameras//camera[@id='{camera.attrib['master_id']}']"
        )
    if pose_owner is None or pose_owner.find("transform") is None:
        raise ValueError("missing aligned camera or rig pose")
    m = numbers(pose_owner.findtext("transform"), 16).reshape(4, 4)
    if not np.allclose(m[3], [0, 0, 0, 1]):
        raise ValueError("invalid camera transform")
    if sensor is not None and sensor.get("master_id") is not None:
        offset = np.eye(4)
        offset[:3, :3] = numbers(sensor.findtext("rotation"), 9).reshape(3, 3)
        offset[:3, 3] = numbers(sensor.findtext("location"), 3)
        m = m @ offset
    if frame == "export":
        component_id = camera.get("component_id", pose_owner.get("component_id"))
        similarity = None
        if component_id is not None:
            similarity = chunk.find(
                f"./components/component[@id='{component_id}']/transform"
            )
        if similarity is None:
            similarity = chunk.find("transform")
        if similarity is not None:
            r = numbers(similarity.findtext("rotation"), 9).reshape(3, 3)
            scale = float(similarity.findtext("scale", "1"))
            if not np.isfinite(scale) or scale <= 0:
                raise ValueError("invalid component scale")
            m[:3, 3] = scale * (r @ m[:3, 3]) + numbers(
                similarity.findtext("translation"), 3
            )
            m[:3, :3] = r @ m[:3, :3]
    if sensor is None or sensor.get("type") != "frame":
        raise ValueError("only Metashape frame cameras are supported")
    cal = sensor.find("calibration[@class='adjusted']")
    if cal is None or cal.get("type", "frame") != "frame":
        raise ValueError("missing adjusted frame calibration")
    known = {
        "resolution",
        "f",
        "cx",
        "cy",
        "b1",
        "b2",
        "k1",
        "k2",
        "k3",
        "k4",
        "p1",
        "p2",
    }
    for param in cal:
        if param.tag not in known and (param.text or "").strip() not in ("0", "0.0"):
            raise ValueError(f"unsupported calibration field: {param.tag}")
    res = cal.find("resolution")
    if res is None:
        raise ValueError("missing calibration size")
    w, h = int(res.attrib["width"]), int(res.attrib["height"])
    f = float(cal.findtext("f"))

    def val(k):
        return float(cal.findtext(k, "0"))

    # Agisoft P1 multiplies the horizontal r²+2x² term; OpenCV calls it p2.
    lens = {k: val(k) for k in ("k1", "k2", "k3", "k4")}
    lens.update(p1=val("p2"), p2=val("p1"), skew=val("b2"))
    return (
        (w, h),
        (f + val("b1"), f, w / 2 + val("cx"), h / 2 + val("cy")),
        lens,
        pose(m[:3, :3], m[:3, 3]),
    )


def realityscan_intrinsics(size, f_35mm, px, py):
    w, h = size
    scale = max(size)
    f = f_35mm * scale / 36
    return f, f, w / 2 + px * scale, h / 2 + py * scale


def realityscan(path, size):
    ns = "{http://www.capturingreality.com/ns/xcr/1.1#}"
    desc = (
        ET.parse(path)
        .getroot()
        .find(".//{http://www.w3.org/1999/02/22-rdf-syntax-ns#}Description")
    )
    if desc is None:
        raise ValueError("no XMP camera description")

    def field(key):
        return desc.get(ns + key) or desc.findtext(ns + key)

    model = field("DistortionModel")
    coeff = field("DistortionCoeficients") or field("DistortionCoefficients")
    if model not in ("perspective", "brown3"):
        raise ValueError(
            f"unsupported RealityScan lens {model}; export an undistorted image and matching perspective XMP"
        )
    if model == "brown3" and not coeff:
        raise ValueError("missing Brown3 coefficients")
    values = numbers(coeff, 6) if coeff else np.zeros(6)
    if np.any(values[3:]) or (model == "perspective" and np.any(values)):
        raise ValueError(f"unexpected nonzero coefficients for {model}")
    distortion = dict(zip(("k1", "k2", "k3"), values[:3], strict=True))
    if (
        abs(float(field("Skew") or 0)) > 1e-10
        or abs(float(field("AspectRatio") or 1) - 1) > 1e-10
    ):
        raise ValueError("only square-pixel, zero-skew RealityScan XMP is supported")
    k = realityscan_intrinsics(
        size,
        float(field("FocalLength35mm")),
        float(field("PrincipalPointU") or 0),
        float(field("PrincipalPointV") or 0),
    )
    return (
        size,
        k,
        distortion,
        pose(
            numbers(field("Rotation"), 9).reshape(3, 3).T, numbers(field("Position"), 3)
        ),
    )


def realityscan_csv(path, name, size, lens_model):
    """Read the standard Internal/External camera parameters CSV in Cartesian coordinates."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, skipinitialspace=True, strict=True)
        fields = [field.strip().lower() for field in next(reader, [])]
        if fields:
            fields[0] = fields[0].lstrip("#").strip()
        legacy = {"heading", "f", "px", "py"}
        current = {"yaw", "f_35mm", "px_norm", "py_norm"}
        terms = ("k1", "k2", "k3", "k4", "t1", "t2")
        required = {"name", "x", "y", "alt", "pitch", "roll", *terms}
        columns = set(fields)
        if len(fields) != len(columns) or not required <= columns or not (
            legacy <= columns or current <= columns
        ):
            raise ValueError("expected a RealityScan Internal/External camera parameters CSV")
        if legacy & columns and current & columns:
            raise ValueError("mixed legacy and current RealityScan CSV calibration headers")

        matched = None
        name_index = fields.index("name")
        for values in reader:
            if not values:
                continue
            if len(values) != len(fields):
                raise ValueError(f"RealityScan CSV row {reader.line_num} has the wrong column count")
            if values[name_index] == name:
                if matched is not None:
                    raise ValueError(f"duplicate RealityScan camera name: {name}")
                matched = dict(zip(fields, values, strict=True))
    if matched is None:
        raise ValueError(f"image not registered in RealityScan CSV: {name}")

    def value(field):
        number = float(matched[field])
        if not np.isfinite(number):
            raise ValueError(f"nonfinite RealityScan CSV field: {field}")
        return number

    for field, neutral in (("aspect", 1), ("skew", 0)):
        if field in matched and abs(value(field) - neutral) > 1e-10:
            raise ValueError("RealityScan CSV requires square pixels and zero skew")
    heading, focal, px, py = (
        ("yaw", "f_35mm", "px_norm", "py_norm") if current <= columns
        else ("heading", "f", "px", "py")
    )
    k = realityscan_intrinsics(size, value(focal), value(px), value(py))
    coeff = {field: value(field) for field in terms}
    if lens_model == "pinhole" and any(coeff.values()):
        raise ValueError(
            "CSV contains lens coefficients; export matching undistorted images and calibration "
            "or specify --realityscan-csv-lens brown for a confirmed Brown model"
        )
    # RealityScan Brown t1 is the horizontal r²+2x² term, opposite OpenCV's p1.
    distortion = {field: coeff[field] for field in terms[:4]}
    distortion.update(p1=coeff["t2"], p2=coeff["t1"])

    # Convert global YPR in the default camera mount to the Blender camera basis.
    # NED-to-XYZ changes the signs/axes to Z(-yaw), X(pitch), Y(roll).
    angles = np.deg2rad([-value(heading), value("pitch"), value("roll")])
    (cz, cx, cy), (sz, sx, sy) = np.cos(angles), np.sin(angles)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    camera_to_world = np.eye(4)
    camera_to_world[:3, :3] = rz @ rx @ ry
    camera_to_world[:3, 3] = [value(field) for field in ("x", "y", "alt")]
    return size, k, distortion, camera_to_world.tolist()


def source_pixels(x, y, k, d):
    """Forward lens model used for inverse image resampling. Coordinates use pixel corners."""
    fx, fy, cx, cy = k
    r2 = x * x + y * y
    k1, k2, k3, k4 = (d.get(key, 0) for key in ("k1", "k2", "k3", "k4"))
    d1, d2, d3 = (d.get(key, 0) for key in ("den1", "den2", "den3"))
    numerator = 1 + r2 * (k1 + r2 * (k2 + r2 * (k3 + r2 * k4)))
    denominator = 1 + r2 * (d1 + r2 * (d2 + r2 * d3))
    if np.any(denominator <= 1e-12):
        raise ValueError(
            "lens pole within the requested frame; use a calibrated crop or a producer-rectified image and camera"
        )
    radial = numerator / denominator
    p1, p2 = d.get("p1", 0), d.get("p2", 0)
    # The normalized Brown map has a symmetric Jacobian. Reject a folded
    # branch even when its sample coordinates fall back inside the photograph.
    dn = k1 + r2 * (2 * k2 + r2 * (3 * k3 + r2 * 4 * k4))
    dd = d1 + r2 * (2 * d2 + r2 * 3 * d3)
    dr = (dn - radial * dd) / denominator
    jxx = radial + 2 * x * x * dr + 2 * p1 * y + 6 * p2 * x
    jyy = radial + 2 * y * y * dr + 6 * p1 * y + 2 * p2 * x
    jxy = 2 * x * y * dr + 2 * p1 * x + 2 * p2 * y
    if np.any(jxx <= 0) or np.any(jxx * jyy - jxy * jxy <= 0):
        raise ValueError(
            "lens map folds within the requested frame; use a calibrated crop or a producer-rectified image and camera"
        )
    xd = x * radial + 2 * p1 * x * y + p2 * (r2 + 2 * x * x)
    yd = y * radial + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y
    return fx * xd + d.get("skew", 0) * yd + cx, fy * yd + cy


def rectify(rgb, k, d):
    try:
        from scipy.ndimage import map_coordinates
    except ModuleNotFoundError as error:
        if error.name != "scipy":
            raise
        raise ValueError("lens rectification requires SciPy. Use the project's isolated "
                         "Python environment with the skill's requirements.txt, or use a "
                         "matching photo and pinhole camera already rectified by the producer.") from error

    h, w = rgb.shape[:2]
    fx, fy, cx, cy = k
    x = (np.arange(w)[None, :] + 0.5 - cx) / fx
    out = np.zeros_like(rgb)
    outside = np.zeros((h, w), np.uint8)
    for start in range(0, h, 128):
        stop = min(start + 128, h)
        y = (np.arange(start, stop)[:, None] + 0.5 - cy) / fy
        u, v = source_pixels(x, y, k, d)
        uv = np.stack((v - 0.5, u - 0.5))
        outside[start:stop] = 255 * (
            ~np.isfinite(u)
            | ~np.isfinite(v)
            | (u < 0.5)
            | (u > w - 0.5)
            | (v < 0.5)
            | (v > h - 0.5)
        )
        uv = np.nan_to_num(uv, nan=-1, posinf=-1, neginf=-1)
        for channel in range(3):
            out[start:stop, :, channel] = map_coordinates(
                rgb[:, :, channel], uv, order=1, mode="constant", prefilter=False
            )
    return out, outside


def prepare(args):
    with Image.open(args.image) as im:
        exif_orientation = im.getexif().get(274, 1)
        if exif_orientation not in range(1, 9):
            raise ValueError("invalid EXIF orientation")
        if exif_orientation != 1:
            if args.orientation is None:
                raise ValueError(
                    "nontrivial EXIF orientation; specify whether calibration uses --orientation stored or upright"
                )
            if args.orientation == "upright":
                im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "L"):
            raise ValueError("expected an 8-bit RGB or grayscale photograph")
        w, h = im.size
        name = args.name or (
            args.image.stem if args.format == "metashape" else args.image.name
        )
        basename = name.replace("\\", "/").rsplit("/", 1)[-1]
        matches = basename == args.image.name or (
            args.format == "metashape" and basename == args.image.stem
        )
        if not matches:
            print(f"prepare_camera: check pairing of {args.image.name!r} with {name!r}; "
                  "track reprojection alone cannot verify the photograph", file=sys.stderr)
        if args.format in ("realityscan", "realityscan-csv"):
            if args.crop and not args.source_size:
                raise ValueError("RealityScan exports have no image dimensions: cropping needs --source-size")
            size = tuple(args.source_size or (w, h))
            if args.format == "realityscan-csv":
                size, k, d, m = realityscan_csv(args.source, name, size, args.realityscan_csv_lens)
            else:
                if args.source.stem != args.image.stem:
                    raise ValueError("use the matching same-stem XMP and photograph")
                size, k, d, m = realityscan(args.source, size)
        elif args.format == "colmap":
            size, k, d, m = colmap(args.source, name)
        else:
            size, k, d, m = metashape(args.source, name, args.metashape_frame)
        if args.source_size and tuple(args.source_size) != size:
            raise ValueError("source size disagrees with calibration")
        left, top, cw, ch = args.crop or (0, 0, *size)
        if (
            min(cw, ch) <= 0
            or min(left, top) < 0
            or left + cw > size[0]
            or top + ch > size[1]
        ):
            raise ValueError("crop lies outside calibration frame")
        if (w, h) != (cw, ch) and not args.resized_input:
            raise ValueError(
                f"calibrated region {(cw, ch)} vs photo {(w, h)}; declare a known resize with --resized-input"
            )
        sx, sy = w / cw, h / ch
        fx, fy, cx, cy = k
        k = fx * sx, fy * sy, (cx - left) * sx, (cy - top) * sy
        if "skew" in d:
            d["skew"] *= sx
        if not np.isfinite([*k, *d.values()]).all() or min(k[:2]) <= 0:
            raise ValueError("invalid intrinsics")
        warped = any(abs(v) > 1e-14 for v in d.values())
        if args.out.exists():
            raise FileExistsError(args.out)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
            bundle = Path(tmp) / "view"
            bundle.mkdir()
            if warped:
                rgb, mask = rectify(np.asarray(im.convert("RGB")), k, d)
                Image.fromarray(rgb).save(bundle / "photo.png")
                Image.fromarray(mask).save(bundle / "exclude.png")
            else:
                im.convert("RGB").save(bundle / "photo.png")
            record = {
                "schema": 1,
                "name": name,
                "source_format": args.format,
                "source_filename": args.image.name,
                "basename_matches": matches,
                "size": [w, h],
                "intrinsics": k,
                "calibration_size": list(size),
                "source_exif_orientation": exif_orientation,
                "orientation_frame": args.orientation or "stored",
                "crop": [left, top, cw, ch],
                "resize": [sx, sy],
                "lens_terms": d,
                "camera_to_world_blender": m,
                "world_frame": args.metashape_frame
                if args.format == "metashape"
                else "source",
                "rectified": warped,
                "photo": "photo.png",
                "exclude": "exclude.png" if warped else None,
            }
            (bundle / "camera.json").write_text(
                json.dumps(record, indent=2, allow_nan=False) + "\n", encoding="utf-8"
            )
            bundle.rename(args.out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("format", choices=("colmap", "metashape", "realityscan", "realityscan-csv"))
    p.add_argument(
        "source",
        type=Path,
        help="COLMAP text model directory, Metashape XML, or RealityScan XMP or CSV",
    )
    p.add_argument("image", type=Path)
    p.add_argument("out", type=Path, help="new output directory")
    p.add_argument("--name", help="exact registered image name or Metashape camera label")
    p.add_argument(
        "--resized-input",
        action="store_true",
        help="input is a known whole-frame resize of the calibrated image",
    )
    p.add_argument(
        "--metashape-frame",
        choices=("local", "export"),
        default="local",
        help="camera component-local or similarity-transformed coordinates (no CRS reprojection)",
    )
    p.add_argument(
        "--realityscan-csv-lens",
        choices=("pinhole", "brown"),
        default="pinhole",
        help="choose brown only when the raw RealityScan CSV uses a confirmed Brown lens",
    )
    p.add_argument(
        "--source-size",
        nargs=2,
        type=int,
        metavar=("WIDTH", "HEIGHT"),
        help="original calibrated resolution, especially for an XMP with a crop or anisotropic resize",
    )
    p.add_argument(
        "--crop",
        nargs=4,
        type=int,
        metavar=("LEFT", "TOP", "WIDTH", "HEIGHT"),
        help="known crop in calibration pixels, before resize",
    )
    p.add_argument(
        "--orientation",
        choices=("stored", "upright"),
        help="frame used by calibration for an EXIF-tagged image",
    )
    args = p.parse_args()
    try:
        prepare(args)
    except (ValueError, OSError, KeyError, TypeError, ET.ParseError, csv.Error) as exc:
        p.exit(2, f"prepare_camera: {exc}\n")


if __name__ == "__main__":
    main()
