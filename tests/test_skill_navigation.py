"""Check the standalone skill, examples and command entry points."""

import os
import re
import subprocess
import sys
import tempfile
import unittest

from skill_paths import SKILL_SCRIPTS


def local_links(page):
    text = re.sub(r"(?ms)^```.*?^```", "", page.read_text(encoding="utf-8"))
    for url in re.findall(r"\]\(([^)\s]+)\)", text):
        if "://" not in url:
            path = url.partition("#")[0]
            yield (page.parent / path).resolve() if path else page


def commands():
    for path in sorted(SKILL_SCRIPTS.rglob("*.py")):
        if re.search(r"(?m)^if __name__ == [\"']__main__[\"']", path.read_text(encoding="utf-8")):
            yield path


class SkillNavigationTests(unittest.TestCase):
    def test_stage_routes_and_reachable_guides(self):
        root = SKILL_SCRIPTS.parent
        entry = root / "SKILL.md"
        stages = root / "references" / "stages"
        routes = {p for p in local_links(entry) if p.parent == stages}
        self.assertTrue(routes)
        self.assertEqual(routes, set(stages.glob("*.md")))

        seen = set()
        pending = [entry]
        while pending:
            page = pending.pop()
            if page in seen:
                continue
            seen.add(page)
            for target in local_links(page):
                self.assertTrue(target.is_relative_to(root) and target.exists(), (page, target))
                if target.suffix == ".md":
                    pending.append(target)
        self.assertEqual(set((root / "references").rglob("*.md")) - seen, set())

    def test_index_covers_commands(self):
        paths = set(commands())
        self.assertTrue(paths)
        self.assertEqual(paths - set(local_links(SKILL_SCRIPTS / "README.md")), set())

    def test_command_examples_use_installed_paths(self):
        root = SKILL_SCRIPTS.parent
        paths = set(commands())
        examples = set()
        for page in root.rglob("*.md"):
            for ref in re.findall(r"\$SKILL_DIR/scripts/([\w./-]+\.py)\b", page.read_text(encoding="utf-8")):
                self.assertIn(SKILL_SCRIPTS / ref, paths, (page, ref))
                examples.add(ref)
        self.assertTrue(examples)

    def test_modules_load_from_the_scripts_root(self):
        # A clean process prevents imports in other tests from hiding a stale path.
        modules = [
            ".".join(path.relative_to(SKILL_SCRIPTS).with_suffix("").parts)
            for path in sorted(SKILL_SCRIPTS.rglob("*.py"))
            if not path.name.startswith(("blender_", "__"))
        ]
        probe = (
            "import importlib, sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "for name in sys.argv[2:]:\n"
            "    importlib.import_module(name)\n"
        )
        with tempfile.TemporaryDirectory() as project:
            run = subprocess.run(
                [sys.executable, "-B", "-E", "-c", probe, str(SKILL_SCRIPTS), *modules],
                cwd=project, capture_output=True, timeout=60,
            )
            self.assertEqual(run.returncode, 0, run.stderr[-1500:])

    def test_python_commands_start_outside_skill(self):
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        with tempfile.TemporaryDirectory(prefix="test project ") as project:
            for path in commands():
                if path.name.startswith("blender_"):
                    continue
                with self.subTest(command=path.name):
                    run = subprocess.run(
                        [sys.executable, "-B", str(path), "--help"], cwd=project,
                        env=env, capture_output=True, timeout=60,
                    )
                    self.assertEqual(run.returncode, 0, run.stderr[-1500:])
                    self.assertIn(b"--help", run.stdout)
