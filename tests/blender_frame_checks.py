"""Run with blender -b --factory-startup --python-exit-code 1 -P tests/blender_frame_checks.py."""

import json
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from cameras.blender_camera import apply_camera, check_points
from alignment.fit_world_frame import fit_frame


def run():
    scene = bpy.context.scene
    frames = [
        (640, 480, 640, 540, 210, 284),
        (481, 853, 620, 810, 179.7, 521.3),
        (1023, 257, 1780, 695, 620, 80),
        (511, 511, 380, 400, 242, 251),
        (1920, 1080, 1140, 942, 1130, 480),
    ]
    # Inputs are independently constructed in source-camera axes (right, down, forward).
    pixels = np.array(
        [[0.18, 0.23], [0.62, 0.33], [0.81, 0.78], [0.21, 0.84], [0.52, 0.58]]
    )
    z = np.array([2.0, 4.0, 3.0, 5.0, 7.0])
    center = np.array([1.3, -2.7, 3.2])
    control = np.array(
        [[0.0, 0, 0], [2, 0, 0], [0, 3, 0], [0, 0, 4], [1, 2, 3], [-1, 0, 3]]
    )
    worst = 0.0
    count = 0
    working_r = np.array(Euler((0.54, -0.71, 1.1)).to_matrix())
    origin = np.array([40.0, -17.0, 9.0])
    with tempfile.TemporaryDirectory() as tmp:
        measurements = Path(tmp) / "points.json"
        for w, h, fx, fy, cx, cy in frames:
            uv = pixels * [w, h]
            rays = np.column_stack(
                ((uv[:, 0] - cx) / fx * z, (uv[:, 1] - cy) / fy * z, z)
            )
            for angles in [
                (0.0, 0.0, 0.0),
                (0.0, 0.0, np.pi / 2),
                (0.28, -0.97, 0.67),
                (np.pi, 0.0, 0.0),
            ]:
                rot = np.array(Euler(angles).to_matrix())
                xyz = rays @ rot.T + center
                pose = np.eye(4)
                pose[:3, :3] = rot @ np.diag([1, -1, -1])
                pose[:3, 3] = center
                record = {
                    "schema": 1,
                    "name": "Frame check",
                    "size": [w, h],
                    "intrinsics": [fx, fy, cx, cy],
                    "camera_to_world_blender": pose.tolist(),
                }
                for scale in [0.01, 1.0, 100.0]:
                    target = scale * (control @ working_r.T) + origin
                    pairs = np.column_stack((control, target))
                    frame = fit_frame({"fit": pairs[:4], "check": pairs[4:]})
                    assert max(frame["check_errors"]) < 2e-5
                    world = scale * (xyz @ working_r.T) + origin
                    measurements.write_text(
                        json.dumps(np.column_stack((world, uv)).tolist())
                    )
                    camera = apply_camera(scene, record, frame)
                    camera.data.clip_start = 0.0001
                    camera.data.clip_end = 2000
                    report = check_points(scene, camera, measurements)
                    assert report["visible_in_frustum"] == len(uv), report
                    tolerance = 0.5 if scale == 0.01 else 0.015
                    assert report["max_px"] < tolerance, (w, h, angles, scale, report)
                    worst = max(worst, report["max_px"])
                    count += 1
    print(f"Blender camera checks: {count} combinations; maximum {worst:.6f} px")


if __name__ == "__main__":
    run()
