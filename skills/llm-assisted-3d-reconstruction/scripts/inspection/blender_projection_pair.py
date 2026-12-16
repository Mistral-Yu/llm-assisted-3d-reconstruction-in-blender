"""Project two saved revisions in one isolated background process."""
import json
from pathlib import Path
import sys
import time

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inspection.blender_inspection import run


if __name__ == "__main__":
    path = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    plan = json.loads(path.read_bytes())
    if not plan.get("objects"):
        raise ValueError("expected projection jobs")
    run(path)
    if time.time() < plan["until"]:
        after = path.parent.parent / "after" / "plan.json"
        after.parent.mkdir()
        scene = plan.pop("next_scene")
        after.write_text(json.dumps(plan), encoding="utf8")
        if "FINISHED" not in bpy.ops.wm.open_mainfile(filepath=scene, load_ui=False, use_scripts=False):
            raise RuntimeError("cannot open edited scene")
        run(after)
