"""Check that the installed skill can be navigated without the repository."""

import re
import unittest

from skill_paths import SKILL_SCRIPTS


def local_links(page):
    text = re.sub(r"(?ms)^```.*?^```", "", page.read_text(encoding="utf-8"))
    for url in re.findall(r"\]\(([^)\s]+)\)", text):
        if "://" not in url:
            path = url.partition("#")[0]
            yield (page.parent / path).resolve() if path else page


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
        commands = {p for p in SKILL_SCRIPTS.rglob("*.py")
                    if re.search(r"(?m)^if __name__ == [\"']__main__[\"']", p.read_text(encoding="utf-8"))}
        self.assertTrue(commands)
        self.assertEqual(commands - set(local_links(SKILL_SCRIPTS / "README.md")), set())
