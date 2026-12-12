"""Check view independence before selecting a split in Blender or the offline solver."""
import os
from pathlib import Path


def exposure_stops(row):
    value = float(row.get("ev", 0))
    if not -32 <= value <= 32:
        raise ValueError("Invalid relative EV offset")
    return value


def registered(plan, base=Path(".")):
    groups, cameras, photos, seen = {}, {}, set(), set()
    result = []
    for row in plan["views"]:
        if row.get("registration") in (None, "visual_only"):
            continue
        if row["registration"] != "verified":
            raise ValueError("Use verified or visual_only registration")
        exposure_stops(row)
        role = row["role"]
        if role not in {"fit", "check", "test"}:
            raise ValueError("Expected fit, check or test")
        key, group = row["id"], row.get("group", row["id"])
        if not all(isinstance(x, str) and x.strip() for x in (key, group, row["camera"], row["photo"])):
            raise ValueError("Each verified view needs string id, group, camera and photo names")
        entry = dict(row)
        for field in ("photo", "exclude"):
            if entry.get(field):
                entry[field] = str((base / entry[field]).resolve())
        path = os.path.normcase(entry["photo"])
        if (key in seen or path in photos or groups.setdefault(group, role) != role
                or cameras.setdefault(row["camera"], group) != group):
            raise ValueError("A view or camera group crosses splits or is repeated")
        seen.add(key)
        photos.add(path)
        result.append(entry)
    return result
