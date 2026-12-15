"""Shared test setup: put scripts/ on the path and offer a scripted fake source."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from od_fetch import AuditError  # noqa: E402
from od_source import Fetched  # noqa: E402


class FakeSource:
    """Answers fetch() from a dict. No network. A missing URL raises like a DNS failure."""

    kind = "remote"

    def __init__(self, pages: dict[str, Fetched]) -> None:
        self.pages = pages
        self.requested: list[str] = []

    def fetch(self, url: str, *, max_redirects: int | None = None) -> Fetched:
        self.requested.append(url)
        if url not in self.pages:
            raise AuditError(f"DNS resolution failed for {url}")
        return self.pages[url]


def page(url: str, text: str = "", status: int = 200, *, final: str | None = None, redirects: list[dict] | None = None, headers: dict[str, str] | None = None) -> Fetched:
    return Fetched(url, final or url, status, headers or {"content-type": "text/html; charset=utf-8"}, text, redirects or [])


def by_id(checks: list[dict]) -> dict[str, dict]:
    return {row["id"]: row for row in checks}
