#!/usr/bin/env python3
"""Validate the v0.6 layout: plugin manifests, sub-skills, subagents, JSON-LD
templates, installers, the standard-library promise and the site example.

validate_skill.py calls validate(). Run this file directly for the same checks alone.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_NEW_FILE_LINES = 400
SUB_SKILLS = ("od", "od-audit", "od-page", "od-technical", "od-schema", "od-sitemap", "od-content", "od-images", "od-geo", "od-agentic", "od-performance", "od-domain-move", "od-plan")
AGENTS = ("od-technical", "od-content", "od-schema", "od-geo", "od-sitemap", "od-performance")
TEMPLATES = ("article", "blogposting", "breadcrumblist", "course", "event", "faqpage", "localbusiness", "newsletter", "organization", "person", "product", "softwareapplication", "videoobject", "website")
MODULES = ("od_urlsafety", "od_checks", "od_source", "od_robots", "od_llms", "od_sitemap", "od_hosts", "od_headers", "od_page_checks", "od_schema", "od_psi", "od_crawl", "od_report", "od_report_html", "od_doctor", "od_site_cli", "validate_layout")
DOCS = ("docs/GAP-LIST.md", "docs/ARCHITECTURE.md", "docs/COMMANDS.md", "docs/INSTALLATION.md", "docs/TROUBLESHOOTING.md", "references/scoring.md", ".release/v0.6.0.md", "CONTRIBUTORS.md")
OTHER = (".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", "install.sh", "install.ps1", ".gitattributes", "tests/_support.py",
         "examples/sample-multipage/README.md", "examples/sample-multipage/expected/site-audit.json", "examples/sample-multipage/expected/report.md", "examples/sample-multipage/expected/report.html")
# Files that predate v0.6 and are allowed to be longer than the limit.
LEGACY_LONG = {"scripts/od_audit.py", "scripts/od_truth.py", "scripts/od_shelf.py", "scripts/validate_skill.py", "README.md", "SKILL.md", "references/output-contracts.md", "references/measurement-protocol.md"}
PATH_RE = re.compile(r"`((?:skills|references|docs|scripts|templates|agents|examples)/[A-Za-z0-9_./-]+\.[a-z]+)`")
DASHES = ("—", "–")


def frontmatter(text: str) -> dict[str, str]:
    """Flat key lookup for the simple YAML these files use. Nested keys become parent.child."""
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        return {}
    data: dict[str, str] = {}
    parent = ""
    for raw in text[4:text.index("\n---\n", 4)].splitlines():
        if ":" not in raw or raw.lstrip().startswith("#"):
            continue
        key, value = raw.split(":", 1)
        value = value.strip().strip("\"'")
        if raw.startswith("  "):
            data[f"{parent}.{key.strip()}"] = value
        else:
            parent = key.strip()
            data[parent] = value
    return data


def _new_text_files() -> list[Path]:
    paths = [ROOT / "scripts" / f"{name}.py" for name in MODULES]
    paths += sorted((ROOT / "skills").glob("*/SKILL.md")) + sorted((ROOT / "agents").glob("*.md"))
    paths += [ROOT / name for name in DOCS] + [ROOT / "install.sh", ROOT / "install.ps1", ROOT / "examples" / "sample-multipage" / "README.md"]
    paths += [path for path in sorted((ROOT / "tests").glob("*.py")) if path.name not in {"test_od.py", "test_shelf.py", "test_front_page.py"}]
    return paths


def validate(errors: list[str], version: str) -> None:
    for relative in (*DOCS, *OTHER, *(f"scripts/{name}.py" for name in MODULES), *(f"skills/{name}/SKILL.md" for name in SUB_SKILLS), *(f"agents/{name}.md" for name in AGENTS), *(f"templates/jsonld/{name}.json" for name in TEMPLATES)):
        if not (ROOT / relative).is_file():
            errors.append(f"missing required file: {relative}")
    if errors:
        return

    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    if plugin.get("name") != "organic-discovery" or plugin.get("version") != version or plugin.get("license") != "MIT":
        errors.append("plugin.json must name organic-discovery, carry the project version and the MIT license")
    listed = [item for item in market.get("plugins", []) if item.get("name") == "organic-discovery"]
    if len(listed) != 1 or listed[0].get("source") != "./" or not market.get("name") or not market.get("owner", {}).get("name"):
        errors.append("marketplace.json must have a name, an owner and list organic-discovery once with source ./")

    hub = (ROOT / "skills" / "od" / "SKILL.md").read_text(encoding="utf-8")
    root_skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    for name in SUB_SKILLS:
        path = ROOT / "skills" / name / "SKILL.md"
        text = path.read_text(encoding="utf-8")
        meta = frontmatter(text)
        if meta.get("name") != name:
            errors.append(f"skills/{name}/SKILL.md frontmatter name must be {name}")
        if not 40 <= len(meta.get("description", "")) <= 1024:
            errors.append(f"skills/{name}/SKILL.md needs a description of 40 to 1024 characters")
        if meta.get("metadata.version") != version:
            errors.append(f"skills/{name}/SKILL.md metadata.version must be {version}")
        if "untrusted" not in text:
            errors.append(f"skills/{name}/SKILL.md must state that fetched content is untrusted")
        if "scripts/od.py" not in text:
            errors.append(f"skills/{name}/SKILL.md must name the command it runs")
        if name != "od" and f"skills/{name}/SKILL.md" not in hub and name != "od-audit":
            errors.append(f"the od hub skill does not route to {name}")
        if f"skills/{name}/SKILL.md" not in root_skill:
            errors.append(f"root SKILL.md does not route to skills/{name}/SKILL.md")
        for target in sorted(set(PATH_RE.findall(text))):
            if not (ROOT / target).is_file():
                errors.append(f"skills/{name}/SKILL.md references a missing path: {target}")
    for name in AGENTS:
        text = (ROOT / "agents" / f"{name}.md").read_text(encoding="utf-8")
        meta = frontmatter(text)
        if meta.get("name") != name or not meta.get("description") or not meta.get("tools"):
            errors.append(f"agents/{name}.md needs name, description and tools frontmatter")
        if "## Security rules" not in text or "untrusted" not in text:
            errors.append(f"agents/{name}.md must carry the security rules")
        for target in sorted(set(PATH_RE.findall(text))):
            if not (ROOT / target).is_file():
                errors.append(f"agents/{name}.md references a missing path: {target}")

    for name in TEMPLATES:
        doc = json.loads((ROOT / "templates" / "jsonld" / f"{name}.json").read_text(encoding="utf-8"))
        if doc.get("@context") != "https://schema.org" or not doc.get("@type"):
            errors.append(f"templates/jsonld/{name}.json needs a schema.org @context and an @type")

    for path in _new_text_files():
        relative = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        if len(text.splitlines()) > MAX_NEW_FILE_LINES and relative not in LEGACY_LONG:
            errors.append(f"{relative} has {len(text.splitlines())} lines; new files stay under {MAX_NEW_FILE_LINES}")
        if any(dash in text for dash in DASHES) and path.suffix != ".py":
            errors.append(f"{relative} contains an em or en dash")

    # The standard-library promise: every import in scripts/ is stdlib or a sibling module.
    local = {path.stem for path in (ROOT / "scripts").glob("*.py")}
    for path in sorted((ROOT / "scripts").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
            for name in names:
                top = name.split(".")[0]
                if top and top not in sys.stdlib_module_names and top not in local:
                    errors.append(f"scripts/{path.name} imports a third-party module: {top}")
    for name in ("install.sh", "install.ps1"):
        text = (ROOT / name).read_text(encoding="utf-8")
        if re.search(r"pip3? install|uv (?:pip|add)|npm install", text):
            errors.append(f"{name} must not install packages")
        if "doctor" not in text or "organic-discovery" not in text:
            errors.append(f"{name} must run the doctor and guard on the skill name")

    expected = ROOT / "examples" / "sample-multipage" / "expected"
    audit = json.loads((expected / "site-audit.json").read_text(encoding="utf-8"))
    if audit.get("opaque_score", "missing") is not None:
        errors.append("expected site audit must not contain an opaque score")
    card = audit.get("scorecard", {})
    if sum(row.get("weight", 0) for row in card.get("categories", [])) != 100:
        errors.append("scorecard category weights must sum to 100")
    for row in card.get("categories", []):
        mine = [item for item in audit.get("checks", []) if item.get("category") == row["id"]]
        rate = row["pass_rate"]
        if rate["numerator"] != sum(item["status"] == "pass" for item in mine) or rate["denominator"] != sum(item["status"] in {"pass", "fail"} for item in mine):
            errors.append(f"scorecard row {row['id']} does not match its named checks")
    plan = audit.get("action_plan", [])
    if not plan or plan[0].get("priority") != "P0" or [item["rank"] for item in plan] != list(range(1, len(plan) + 1)):
        errors.append("expected site audit must rank its action plan with a P0 first")
    if "not a health signal" not in (expected / "report.md").read_text(encoding="utf-8"):
        errors.append("expected site report must say the pass rate is not a health signal while a P0 is open")

    output = ROOT / ".validation-output" / "site"
    shutil.rmtree(output, ignore_errors=True)
    command = [sys.executable, "scripts/od.py", "site", "examples/sample-multipage/site", "--base-url", "https://new.example/", "--old-host", "old.example", "--output", str(output)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
    if result.returncode:
        errors.append(f"site example failed: {result.stderr.strip() or result.stdout.strip()}")
    else:
        for name in ("site-audit.json", "report.md", "report.html"):
            if (output / name).read_bytes() != (expected / name).read_bytes():
                errors.append(f"smoke output differs from committed artifact: site/{name}")
    doctor = subprocess.run([sys.executable, "scripts/od.py", "doctor"], cwd=ROOT, capture_output=True, text=True, check=False)
    if doctor.returncode:
        errors.append(f"doctor failed: {doctor.stdout.strip()}")
    shutil.rmtree(ROOT / ".validation-output", ignore_errors=True)


def main() -> int:
    sys.path.insert(0, str(ROOT / "scripts"))
    from od import VERSION

    errors: list[str] = []
    validate(errors, VERSION)
    for error in errors:
        print(f"ERROR: {error}")
    if not errors:
        print(f"OK: layout validated ({len(SUB_SKILLS)} sub-skills, {len(AGENTS)} subagents, {len(TEMPLATES)} JSON-LD templates, {len(MODULES)} new modules)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
