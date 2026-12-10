"""Generate an optional dense cloud and reference mesh with an installed OpenMVS build."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def model_count(folder):
    for suffix in ("bin", "txt"):
        if not all((folder / f"{name}.{suffix}").is_file() for name in ("cameras", "images", "points3D")):
            continue
        if suffix == "bin":
            with (folder / "images.bin").open("rb") as stream:
                return int.from_bytes(stream.read(8), "little")
        with (folder / "images.txt").open(encoding="utf-8-sig") as stream:
            count = 0
            while line := stream.readline():
                if line.strip() and not line.lstrip().startswith("#"):
                    if not re.match(r"\d+\s", line.lstrip()) or not stream.readline():
                        raise ValueError("images.txt must pair each image pose with a POINTS2D row")
                    count += 1
            return count
    raise ValueError("workspace needs a complete COLMAP sparse model under sparse/")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: %(prog)s rectified/ checks/mvs --openmvs-bin /path/to/bin --mesh --dry-run",
    )
    parser.add_argument("workspace", type=Path, help="rectified COLMAP workspace with images/ and sparse/")
    parser.add_argument("output", type=Path, help="fresh output directory")
    parser.add_argument("--openmvs-bin", required=True, type=Path, help="directory containing reviewed OpenMVS executables")
    parser.add_argument("--mesh", action="store_true", help="also reconstruct an untextured reference mesh")
    parser.add_argument("--max-resolution", type=int, default=1280, help="maximum depth estimation image edge")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=3600, help="time limit in seconds per external stage")
    parser.add_argument("--dry-run", action="store_true", help="print the plan without writing or running OpenMVS")
    args = parser.parse_args()
    workspace, output, tools = args.workspace.resolve(), args.output.resolve(), args.openmvs_bin.resolve()
    if not (workspace / "images").is_dir() or output.exists():
        parser.error("need a rectified images directory and a new output path")
    if not args.dry_run and not output.parent.is_dir():
        parser.error("create the output parent directory before running OpenMVS")
    if args.max_resolution < 64 or min(args.threads, args.timeout) < 1:
        parser.error("use positive threads and timeout and a maximum resolution of at least 64")
    try:
        count = model_count(workspace / "sparse")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if count < 2:
        parser.error("MVS requires at least two registered images")
    commands = [
        ("InterfaceCOLMAP", ["-i", str(workspace), "--image-folder", str(workspace / "images"), "-o", "scene.mvs"]),
        ("DensifyPointCloud", ["-i", "scene.mvs", "-o", "dense.mvs", "--max-threads", str(args.threads),
                              "--max-resolution", str(args.max_resolution),
                              "--min-resolution", str(min(640, args.max_resolution))]),
    ]
    if args.mesh:
        commands.append(("ReconstructMesh", ["-i", "dense.mvs", "-p", "dense.ply", "-o", "reference.mvs",
                                             "--max-threads", str(args.threads)]))
    executable_suffix = ".exe" if sys.platform == "win32" else ""
    plan = {
        "registered_images": count, "workspace": str(workspace), "output": str(output),
        "commands": [[str(tools / f"{name}{executable_suffix}"), *values] for name, values in commands],
    }
    if args.dry_run:
        print(json.dumps(plan, indent=2))
        return
    for executable, *_ in plan["commands"]:
        if not Path(executable).is_file() or not os.access(executable, os.X_OK):
            parser.error(f"missing executable: {executable}")
    output.mkdir()
    (output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    for name, command in zip((name for name, _ in commands), plan["commands"]):
        log_path = output / f"{name}.log"
        with log_path.open("wb") as log:
            try:
                subprocess.run(command, check=True, cwd=output, timeout=args.timeout, stdin=subprocess.DEVNULL,
                               stdout=log, stderr=subprocess.STDOUT)
            except (subprocess.SubprocessError, OSError) as exc:
                parser.exit(1, f"{name} failed ({exc}). See {log_path}. Retry to a new output directory.\n")
    artifacts = ["dense.mvs", "dense.ply"]
    if args.mesh:
        artifacts.append("reference.ply")
    missing = [name for name in artifacts if not (output / name).is_file() or not (output / name).stat().st_size]
    if missing:
        parser.exit(1, f"OpenMVS finished without the expected outputs: {', '.join(missing)}\n")
    report = {"registered_images": count, "depth_files_saved": len(list(output.rglob("*.dmap"))),
              "artifacts": artifacts, "reference_frame": "source"}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Reference output: {output / 'report.json'}")


if __name__ == "__main__":
    main()
