from __future__ import annotations

import json
import re
import unittest

import _support
import validate_layout

ROOT = _support.ROOT


class LayoutTests(unittest.TestCase):
    def test_layout_validator_passes(self) -> None:
        import od

        errors: list[str] = []
        validate_layout.validate(errors, od.VERSION)
        self.assertEqual(errors, [])

    def test_frontmatter_parser_reads_nested_metadata(self) -> None:
        meta = validate_layout.frontmatter('---\nname: x\ndescription: "a: b"\nmetadata:\n  version: "1.2.3"\n---\nbody\n')
        self.assertEqual(meta, {"name": "x", "description": "a: b", "metadata": "", "metadata.version": "1.2.3"})
        self.assertEqual(validate_layout.frontmatter("no frontmatter"), {})

    def test_versions_agree_everywhere(self) -> None:
        import od

        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["version"], od.VERSION)
        self.assertIn(f"## {od.VERSION} ", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        self.assertIn(f"OrganicDiscovery/{od.VERSION}", od.DEFAULT_USER_AGENT)

    def test_hub_skill_routes_every_command(self) -> None:
        hub = (ROOT / "skills" / "od" / "SKILL.md").read_text(encoding="utf-8")
        for command in ("audit", "page", "technical", "schema", "sitemap", "content", "images", "geo", "llms", "agentic", "performance", "hosts", "plan", "doctor"):
            self.assertIn(f"`/od {command}", hub)
        self.assertIn("user-invocable: true", hub)

    def test_new_markdown_has_no_dashes_or_hype(self) -> None:
        hype = re.compile(r"\b(seamless(ly)?|leverag(e|es|ing)|robust|cutting-edge|world-class|game-chang\w+|supercharge|unlock|effortless(ly)?)\b", re.IGNORECASE)
        paths = sorted((ROOT / "skills").glob("*/SKILL.md")) + sorted((ROOT / "agents").glob("*.md"))
        paths += [ROOT / name for name in validate_layout.DOCS] + [ROOT / "examples" / "sample-multipage" / "README.md", ROOT / "README.md"]
        for path in paths:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertNotIn("—", text)
                self.assertNotIn("–", text)
                self.assertIsNone(hype.search(text), hype.search(text))

    def test_adapted_files_credit_claude_seo(self) -> None:
        credits = (ROOT / "CONTRIBUTORS.md").read_text(encoding="utf-8")
        for name in ("od_urlsafety.py", "od_robots.py", "od_sitemap.py", "od_headers.py", "od_crawl.py", "od_schema.py"):
            text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                self.assertIn("AgriciDaniel/claude-seo", text)
                self.assertIn("MIT License", text)
                self.assertIn(f"scripts/{name}", credits)
        for name in ("install.sh", "install.ps1"):
            self.assertIn("AgriciDaniel/claude-seo", (ROOT / name).read_text(encoding="utf-8"))
        self.assertIn("claude-seo", (ROOT / "README.md").read_text(encoding="utf-8").split("## Credits")[1])

    def test_ci_keeps_the_original_steps_and_the_proposed_additions_apply(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
        for needle in (
            "cmp /tmp/organic-discovery-example/audit.json examples/sample-site/expected/audit.json",
            "cmp /tmp/organic-discovery-shelf/wedge-plan.json examples/sample-shelf/expected/wedge-plan.json",
        ):
            self.assertIn(needle, workflow)
        # The site example, doctor, installer and Windows steps wait in a patch the owner applies.
        patch = (ROOT / "docs" / "ci-workflow-additions.patch").read_text(encoding="utf-8")
        for needle in ("cmp /tmp/organic-discovery-site/site-audit.json", "runs-on: windows-latest", "bash install.sh", "./install.ps1"):
            self.assertIn(needle, patch)


if __name__ == "__main__":
    unittest.main()
