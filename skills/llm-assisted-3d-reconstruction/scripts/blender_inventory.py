"""Export the active scene's authored geometry and lights, including hidden items, without saving."""
import json
from pathlib import Path
import sys

import bpy


def main(scene, dest):
    objects = [o for o in scene.objects if o.type not in {"CAMERA", "SPEAKER", "EMPTY"}
               or o.instance_type == "COLLECTION"]
    # A registered assembly can be an Empty parenting real scene geometry.
    # Exclude bare markers and camera-only rigs.
    members = set(scene.objects)
    parents = set()
    for obj in objects:
        parent = obj.parent
        while parent in members and parent not in parents:
            parents.add(parent)
            parent = parent.parent
    objects = set(objects) | {p for p in parents if p.type == "EMPTY"}
    names = sorted(o.name for o in objects)
    if len(names) != len(set(names)):
        raise ValueError("Use unique names across linked libraries before name-based matching")
    dest.mkdir(parents=True, exist_ok=False)
    parts = {}
    for obj in sorted(objects, key=lambda o: o.name):
        key = obj.get("inventory_id")
        if isinstance(key, str) and key.strip():
            parts.setdefault(key.strip(), []).append(obj.name)
    for filename, data in (("scene.json", names), ("mapping.json", parts)):
        (dest/filename).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main(bpy.context.scene, Path(sys.argv[sys.argv.index("--") + 1]))
