"""Environment check: is this install able to run every command?

No network by default. Prints one line per check and exits 1 if any required
check fails. The value of PAGESPEED_API_KEY is never printed.
"""
from __future__ import annotations

import importlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MIN_PYTHON = (3, 11)
MODULES = ("od_audit", "od_fetch", "od_urlsafety", "od_truth", "od_shelf", "od_checks", "od_source", "od_robots", "od_llms", "od_sitemap", "od_hosts", "od_headers", "od_page_checks", "od_schema", "od_psi", "od_crawl", "od_report", "od_report_html", "od_site_cli")
FILES = ("SKILL.md", "scripts/od.py", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", "skills/od/SKILL.md", "references/scoring.md")


def run_checks(*, network: bool = False) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(name: str, ok: bool | None, detail: str, required: bool = True) -> None:
        rows.append({"name": name, "status": "skip" if ok is None else "ok" if ok else ("fail" if required else "warn"), "detail": detail})

    version = sys.version_info
    add("python", version >= MIN_PYTHON, f"{version.major}.{version.minor}.{version.micro} at {sys.executable} (need {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer)")
    add("platform", True, f"{sys.platform}, stdout encoding {getattr(sys.stdout, 'encoding', None)}")
    failed = []
    for name in MODULES:
        try:
            importlib.import_module(name)
        except Exception as exc:  # any import failure is the finding
            failed.append(f"{name}: {exc}")
    add("modules", not failed, "all toolkit modules import" if not failed else "; ".join(failed))
    missing = [name for name in FILES if not (ROOT / name).is_file()]
    add("layout", not missing, f"toolkit root {ROOT}" if not missing else "missing: " + ", ".join(missing))
    bad = []
    templates = sorted((ROOT / "templates" / "jsonld").glob("*.json"))
    for path in templates:
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            bad.append(f"{path.name}: {exc}")
    add("templates", bool(templates) and not bad, f"{len(templates)} JSON-LD templates parse" if not bad else "; ".join(bad))
    try:
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        from od import VERSION

        add("version", manifest.get("version") == VERSION, f"plugin.json {manifest.get('version')}, od.py {VERSION}")
    except Exception as exc:
        add("version", False, f"cannot compare versions: {exc}")
    try:
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "probe.txt").write_text("ok", encoding="utf-8")
        add("temp_write", True, f"can write under {tempfile.gettempdir()}")
    except OSError as exc:
        add("temp_write", False, str(exc))
    add("git", bool(shutil.which("git")), shutil.which("git") or "git not found; only needed to install and update", required=False)
    add("pagespeed_key", True, "PAGESPEED_API_KEY is set" if os.environ.get("PAGESPEED_API_KEY") else "PAGESPEED_API_KEY is not set; `od.py psi` still works at the keyless quota", required=False)
    if network:
        try:
            from od_fetch import fetch_remote

            _final, status, _headers, _body, _redirects = fetch_remote("https://example.com/", timeout=10, max_bytes=200_000, max_redirects=3, user_agent="OrganicDiscovery-doctor")
            add("network", status == 200, f"https://example.com/ answered HTTP {status}", required=False)
        except Exception as exc:
            add("network", False, f"fetch failed: {exc}", required=False)
    else:
        add("network", None, "not tested; pass --network to fetch https://example.com/")
    return rows


def main(*, network: bool = False, as_json: bool = False) -> int:
    rows = run_checks(network=network)
    failed = [row for row in rows if row["status"] == "fail"]
    if as_json:
        print(json.dumps({"ok": not failed, "checks": rows}, indent=2))
    else:
        for row in rows:
            print(f"[{row['status']:>4}] {row['name']}: {row['detail']}")
        print("Doctor: " + ("all required checks passed." if not failed else f"{len(failed)} required check(s) failed."))
    return 1 if failed else 0
