"""Link successive full-frame screens in one production. Never search by dataset."""

import hashlib
import json
from pathlib import Path

from image_pixels import load_pixels


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Checkpoint:
    """One writer per run. Only the most recent completed screen is eligible."""

    def __init__(self, output, mode):
        self.output = output.resolve()
        self.head = self.output.parent / "latest-review.json"
        self.root = digest(str(self.head.parent).encode())
        self.frames = {}
        self.matched = []
        self.skipped = {}
        self.previous = None
        self.prior = {}
        self.items = []
        if mode == "start":
            if self.head.exists():
                raise ValueError("existing run: start in a fresh directory or continue with --track next")
            return
        if mode != "next" or not self.head.is_file():
            raise ValueError("no previous screen here: use --track start for a new production")
        head = json.loads(self.head.read_bytes())
        name = head["checkpoint"]
        if head.get("root") != self.root or Path(name).name != name or name in ("", ".", ".."):
            raise ValueError("previous screen belongs to a different run directory")
        path = self.head.parent / name / "review.json"
        data = path.read_bytes()
        if digest(data) != head["sha256"]:
            raise ValueError("previous review changed: restore the report or start a fresh run")
        report = json.loads(data)
        self.previous = name
        self.prior = report["checkpoint"]["frames"]
        self.items = report["items"]

    def register(self, base, view, pair):
        """Check provenance before opening any prior render. Never retain full arrays."""
        _, pixels, valid, stamp = pair
        key = view["id"]
        frame = dict(reference=stamp, projection=view.get("projection"),
                     render_settings=view.get("render_settings"),
                     render=str((base / view["render"]).resolve()), sha256=digest(pixels))
        self.frames[key] = frame
        old = self.prior.get(key)
        if not frame["projection"] or not frame["render_settings"]:
            self.skipped[key] = "missing_projection_or_settings"
        elif not old:
            self.skipped[key] = "no_previous_view"
        elif old["reference"] != stamp:
            self.skipped[key] = "reference_changed"
        elif any(old[k] != frame[k] for k in ("projection", "render_settings")):
            self.skipped[key] = "projection_or_settings_changed"
        else:
            try:
                previous = self.load(key, valid.shape[::-1])
            except (OSError, ValueError):
                self.skipped[key] = "previous_render_missing_or_changed"
            else:
                self.matched.append(key)
                return previous
        return None

    def load(self, key, size):
        old = self.prior[key]
        pixels = load_pixels(Path(old["render"]), size=size)
        if digest(pixels) != old["sha256"]:
            raise ValueError("previous render overwritten")
        return pixels

    def summary(self):
        matched = set(self.matched)
        return dict(previous=self.previous, frames=self.frames, paired=self.matched, skipped=self.skipped,
                    deferred=[dict(view=r["view"], box=r["box"],
                                   reason=self.skipped.get(r["view"], "view_not_screened"))
                              for r in self.items if r["view"] not in matched])

    def commit(self, report):
        # Never advance on a failed screen or copy renders into the history.
        pointer = json.dumps(dict(checkpoint=self.output.name, root=self.root, sha256=digest(report)))
        if self.previous is None:
            with self.head.open("x", encoding="utf-8") as f:
                f.write(pointer)
        else:
            temp = self.output / "next-review.tmp"
            temp.write_text(pointer, encoding="utf-8")
            temp.replace(self.head)
