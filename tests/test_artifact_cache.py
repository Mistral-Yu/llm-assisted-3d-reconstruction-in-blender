"""Byte preservation and conservative reuse of staged intermediates."""

import hashlib
import json
from pathlib import Path
import random
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZIP_STORED, ZipFile

from skill_paths import SKILL_SCRIPTS

sys.path.insert(0, str(SKILL_SCRIPTS))
from cache import artifact_cache


class ArtifactCacheTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.project = Path(scratch.name).resolve()
        self.cache = artifact_cache.Cache(self.project, "work/cache/lossless")

    def test_npz_shares_members_and_preserves_original_metadata(self):
        shared = bytes(range(256)) * 1024
        shared_digest = hashlib.sha256(shared).hexdigest()
        for name, changed in [("first", b"a" * 900), ("second", b"b" * 1700)]:
            source = self.project / f"{name}.npz"
            with ZipFile(source, "w", compression=ZIP_STORED) as zipped:
                zipped.writestr("changed.npy", changed)
                with zipped.open("shared.npy", "w", force_zip64=True) as payload:
                    payload.write(shared)
                zipped.comment = name.encode()
            summary = self.cache.put(name, source)
            manifest = self.cache.read_manifest(name, None)
            self.assertIn([shared_digest, len(shared)], manifest["chunks"])
            restored = self.project / f"restored-{name}.npz"
            self.assertEqual(self.cache.restore(name, restored)["sha256"], summary["sha256"])
            self.assertEqual(source.read_bytes(), restored.read_bytes())
            if name == "second":
                self.assertLess(summary["new_object_bytes"], 500)
        self.assertEqual(self.cache.object_path(shared_digest).read_bytes()[:1], b"z")

    def test_empty_and_incompressible_inputs(self):
        for name, payload in [("empty", b""), ("raw", random.Random(1).randbytes(4000))]:
            source = self.project / f"{name}.bin"
            source.write_bytes(payload)
            stored = self.cache.put(name, source)
            self.assertEqual(self.cache.put(name, source)["new_object_bytes"], 0)
            self.assertEqual(stored["logical_bytes"], len(payload))
            self.assertEqual(self.cache.read(self.cache.read_manifest(name, None))["sha256"], stored["sha256"])
            restored = self.project / f"{name}.restored"
            self.cache.restore(name, restored)
            self.assertEqual(restored.read_bytes(), payload)
        self.assertEqual(self.cache.object_path(stored["sha256"]).read_bytes(), b"r" + payload)

    def test_input_can_have_different_path_and_handle_ctime(self):
        source = self.project / "source"
        source.write_bytes(b"unchanged")
        fstat = artifact_cache.os.fstat

        def descriptor_stat(fd):
            info = fstat(fd)
            return SimpleNamespace(
                st_dev=info.st_dev, st_ino=info.st_ino, st_size=info.st_size,
                st_mtime_ns=info.st_mtime_ns, st_ctime_ns=info.st_ctime_ns + 1,
            )

        with patch.object(artifact_cache.os, "fstat", side_effect=descriptor_stat):
            stored = self.cache.put("entry", source)
        self.assertEqual(stored["sha256"], hashlib.sha256(b"unchanged").hexdigest())

    def test_input_size_change_during_read_is_rejected(self):
        source = self.project / "source"
        source.write_bytes(b"original")
        with self.assertRaisesRegex(ValueError, "Input changed while reading"):
            with artifact_cache.stable_input(source) as (stream, _):
                self.assertEqual(stream.read(), b"original")
                source.write_bytes(b"new length")

    def test_corruption_and_conflicts_never_replace_files(self):
        source = self.project / "source"
        source.write_bytes(b"original")
        stored = self.cache.put("entry", source)
        target = self.project / "target"
        target.write_bytes(b"another in-use file")
        with self.assertRaises(FileExistsError):
            self.cache.restore("entry", target)
        self.assertEqual(target.read_bytes(), b"another in-use file")
        source.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "different data"):
            self.cache.put("entry", source)
        self.assertEqual(self.cache.read_manifest("entry", None)["sha256"], stored["sha256"])
        self.cache.object_path(stored["sha256"]).write_bytes(b"rbad bytes")
        missing = self.project / "missing"
        with self.assertRaisesRegex(ValueError, "Chunk verification failed"):
            self.cache.restore("entry", missing)
        self.assertFalse(missing.exists())
        self.assertFalse(list(self.project.glob(".pending-*")))

    def test_recipe_reuse_requires_ordered_inputs_and_matching_execution_conditions(self):
        source = self.project / "input"
        source.write_bytes(b"first")
        self.project.joinpath("code.py").write_bytes(b"code")
        recipe_file = self.project / "recipe.json"
        spec = dict(inputs=["code.py", "input"], parameters={"seed": 0}, environment={"backend": "CPU"})
        recipe_file.write_text(json.dumps(spec))
        key = artifact_cache.recipe_key(self.project, recipe_file)
        result = self.project / "result"
        result.write_bytes(b"firstcode")
        with self.assertRaisesRegex(ValueError, "changed since"):
            self.cache.put("stale", result, recipe_file, "0" * 64)
        self.cache.put("result", result, recipe_file, key)
        restored = self.project / "restored"
        with self.assertRaisesRegex(ValueError, "Supply --recipe"):
            self.cache.restore("result", restored)
        for change in [
            dict(inputs=list(reversed(spec["inputs"]))),
            dict(parameters={"seed": 1}),
            dict(environment={"backend": "GPU"}),
        ]:
            recipe_file.write_text(json.dumps({**spec, **change}))
            with self.assertRaisesRegex(ValueError, "Cache miss"):
                self.cache.restore("result", restored, recipe_file)
        recipe_file.write_text(json.dumps(spec, sort_keys=True, indent=2))
        source.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "Cache miss"):
            self.cache.restore("result", restored, recipe_file)
        self.assertFalse(restored.exists())
        source.write_bytes(b"first")
        self.cache.restore("result", restored, recipe_file)
        self.assertEqual(restored.read_bytes(), result.read_bytes())

    def test_paths_stay_inside_project(self):
        with self.assertRaisesRegex(ValueError, "outside the project"):
            artifact_cache.Cache(self.project, "../another-location")
        with self.assertRaisesRegex(ValueError, "Invalid entry name"):
            self.cache.manifest_path("../entry")
        with self.assertRaisesRegex(ValueError, "outside the project"):
            self.cache.restore("entry", "../elsewhere")
        with self.assertRaisesRegex(ValueError, "outside the cache"):
            self.cache.restore("entry", self.cache.root / "output")
