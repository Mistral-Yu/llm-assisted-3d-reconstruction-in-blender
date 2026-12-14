"""Describe working photographs without fitting a response or changing the scene."""
import argparse
import html
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from image_pixels import load_pixels
from appearance.observations import registered


SAMPLE_LIMIT = 262144
LABELS = {
    "en": (
        "Working photographs",
        "Photo | Pixels sampled | EV100 | P05 | P50 | P95 | Span | Dark | White | Any high | S",
        "P05–P95 describe displayed brightness Y′ (0–255). Span is P95 − P05. "
        "Dark and white count all channels ≤3 or ≥252. Any high counts at least one channel ≥252. "
        "S is median HSV saturation at 16 ≤ Y′ ≤ 235. EV100 uses EXIF when available. "
        "Framing and illumination affect these values. They cannot establish a tone curve or clipping.",
    ),
    "ja": (
        "制作写真の計測",
        "写真 | 標本画素数 | EV100 | P05 | P50 | P95 | 明暗幅 | 黒付近 | 白付近 | 高値あり | 彩度",
        "P05・P50・P95 は表示上の明るさ Y′（0〜255）の百分位点です。明暗幅は P95 − P05 です。"
        "黒付近は全チャンネルが3以下、白付近は全て252以上、高値ありはどれかが252以上の割合です。"
        "彩度は 16 ≤ Y′ ≤ 235 での HSV 彩度の中央値です。EV100 は EXIF がそろう場合に算出します。"
        "構図や光の当たり方でも値が変わるため、現像カーブや階調の消失はこの表だけでは判定できません。",
    ),
    "zh": (
        "制作照片的测量结果",
        "照片 | 采样像素数 | EV100 | P05 | P50 | P95 | 明暗跨度 | 近黑 | 近白 | 高值 | 饱和度",
        "P05、P50、P95 是显示亮度 Y′（0–255）的百分位数。明暗跨度为 P95 − P05。"
        "近黑表示所有通道均 ≤3，近白表示所有通道均 ≥252，高值表示至少一个通道 ≥252。"
        "饱和度取 16 ≤ Y′ ≤ 235 范围内 HSV 饱和度的中位数。用可用的 EXIF 计算 EV100。"
        "构图和光照也会影响结果，仅凭此表无法确定色调曲线或是否发生截断。",
    ),
}


def exposure_value(path):
    """Read capture settings only. Missing metadata is common in derived images."""
    with Image.open(path) as image:
        try:
            exif = image.getexif()
            tags = exif.get_ifd(34665) if 34665 in exif else exif
            aperture, seconds, iso = (float(tags[k]) for k in (33437, 33434, 34855))
            if all(v > 0 and math.isfinite(v) for v in (aperture, seconds, iso)):
                return 2 * math.log2(aperture) - math.log2(seconds) - math.log2(iso / 100)
        except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError, OSError):
            pass
    return None


def measure(row):
    """Sample original code values. Resizing would blend away small highlights."""
    rgb = load_pixels(row["photo"])
    if row.get("exclude"):
        rgb = rgb[~load_pixels(row["exclude"], mask=True, size=rgb.shape[1::-1])]
    rgb = rgb.reshape(-1, 3)
    if not len(rgb):
        raise ValueError(f"{row['id']}: no unmasked pixels")
    if len(rgb) > SAMPLE_LIMIT:
        # One reproducible sample per interval without a fixed pixel stride.
        positions = np.arange(SAMPLE_LIMIT) + np.random.default_rng(0).random(SAMPLE_LIMIT)
        rgb = rgb[(positions * (len(rgb) / SAMPLE_LIMIT)).astype(np.intp)]
    y = rgb.astype(np.float32) @ np.array([.2126, .7152, .0722], dtype=np.float32)
    p05, p50, p95 = np.percentile(y, [5, 50, 95])
    lo, hi = rgb.min(axis=1), rgb.max(axis=1)
    mid = (y >= 16) & (y <= 235)
    sat = np.median(1 - lo[mid] / hi[mid]) if mid.any() else None
    return (len(rgb), exposure_value(row["photo"]), p05, p50, p95, p95 - p05,
            np.mean(hi <= 3), np.mean(lo >= 252), np.mean(hi >= 252), sat)


def report(rows, language):
    if not rows:
        raise ValueError("No verified fit photos. Supply working photos explicitly with --photos.")
    title, header, description = LABELS[language]
    lines = [f"# {title}", "", f"| {header} |", "| --- |" + " ---: |" * header.count("|")]
    for row in rows:
        name = html.escape(row["id"]).replace("|", "&#124;").replace("\n", " ").replace("\r", " ")
        n, ev, p05, p50, p95, span, dark, white, high, sat = measure(row)
        fields = ["—" if v is None else f"{v:.1f}" for v in (ev, p05, p50, p95, span)]
        fields.extend("—" if v is None else f"{v:.2%}" for v in (dark, white, high, sat))
        lines.append(" | ".join([f"| {name}", str(n), *fields]) + " |")
    return "\n".join([*lines, "", description, ""])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--photos", type=Path, nargs="+", help="Working photos only, even without poses")
    group.add_argument("--task", type=Path, help="Appearance task.json, verified fit rows only")
    parser.add_argument("--out", type=Path, default=Path("research/capture-measurements.md"))
    parser.add_argument("--lang", choices=LABELS, default="en")
    args = parser.parse_args(argv)
    try:
        if args.task:
            rows = registered(json.loads(args.task.read_bytes()), args.task.parent)
            rows = [r for r in rows if r["role"] == "fit"]
        else:
            rows = [dict(id=p.name, photo=p) for p in args.photos]
        content = report(rows, args.lang)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as out:
            out.write(content)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
