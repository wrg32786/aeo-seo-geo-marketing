"""Where pages come from: the live web or a local build directory.

Both sources answer fetch(url) with the same Fetched record, so every site
check runs the same way against a deployed site, a folder of HTML before it
ships, or a test fixture. Neither source follows instructions found in a page.
"""
from __future__ import annotations

import hashlib
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from od_fetch import DEFAULT_MAX_BYTES, DEFAULT_MAX_REDIRECTS, DEFAULT_TIMEOUT, DEFAULT_USER_AGENT, AuditError, TargetDocument, _decode, fetch_remote

_TYPES = {".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".xml": "application/xml", ".txt": "text/plain; charset=utf-8", ".json": "application/json", ".md": "text/markdown; charset=utf-8"}


@dataclass
class Fetched:
    url: str
    final_url: str
    status: int
    headers: dict[str, str]
    text: str
    redirects: list[dict[str, Any]] = field(default_factory=list)
    sha256: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


class RemoteSource:
    """Bounded, public-network-only fetches through od_fetch."""

    kind = "remote"

    def __init__(self, *, timeout: float = DEFAULT_TIMEOUT, max_bytes: int = DEFAULT_MAX_BYTES, max_redirects: int = DEFAULT_MAX_REDIRECTS, user_agent: str = DEFAULT_USER_AGENT, delay: float = 0.5) -> None:
        self.timeout, self.max_bytes, self.max_redirects, self.user_agent, self.delay = timeout, max_bytes, max_redirects, user_agent, delay
        self._last = 0.0

    def fetch(self, url: str, *, max_redirects: int | None = None) -> Fetched:
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        try:
            final, status, headers, body, redirects = fetch_remote(url, timeout=self.timeout, max_bytes=self.max_bytes, max_redirects=self.max_redirects if max_redirects is None else max_redirects, user_agent=self.user_agent)
        finally:
            self._last = time.monotonic()
        return Fetched(url, final, status, headers, _decode(body, headers), redirects, hashlib.sha256(body).hexdigest())


class LocalSource:
    """Serve a directory as if it were deployed at base_url. No network."""

    kind = "local"

    def __init__(self, root: Path, base_url: str, *, max_bytes: int = DEFAULT_MAX_BYTES) -> None:
        parsed = urllib.parse.urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise AuditError("--base-url must be an http(s) URL")
        if parsed.path not in {"", "/"}:
            raise AuditError("--base-url must be the site root (no path); point the command at the folder that maps to it")
        self.root = root.resolve()
        if not self.root.is_dir():
            raise AuditError(f"local site is not a directory: {root}")
        self.origin = f"{parsed.scheme}://{parsed.netloc}"
        self.max_bytes = max_bytes

    def _path(self, url: str) -> Path | None:
        try:
            return self._resolve(url)
        except (ValueError, OSError):  # null bytes, over-long names, malformed URLs
            return None

    def _resolve(self, url: str) -> Path | None:
        parsed = urllib.parse.urlsplit(url)
        if f"{parsed.scheme}://{parsed.netloc}" != self.origin:
            return None
        relative = urllib.parse.unquote(parsed.path).lstrip("/")
        base = (self.root / relative).resolve()
        for candidate in ((base / "index.html") if relative == "" or parsed.path.endswith("/") else base, base.with_name(base.name + ".html"), base / "index.html"):
            try:
                candidate.relative_to(self.root)  # never read outside the site folder
            except ValueError:
                return None
            if candidate.is_file():
                return candidate
        return None

    def fetch(self, url: str, *, max_redirects: int | None = None) -> Fetched:
        url = urllib.parse.urldefrag(url)[0]
        path = self._path(url)
        if path is None:
            return Fetched(url, url, 404, {"content-type": "text/plain"}, "")
        if path.stat().st_size > self.max_bytes:
            raise AuditError(f"file exceeds --max-bytes ({self.max_bytes})")
        body = path.read_bytes()
        headers = {"content-type": _TYPES.get(path.suffix.lower(), "application/octet-stream")}
        return Fetched(url, url, 200, headers, body.decode("utf-8", errors="replace"), [], hashlib.sha256(body).hexdigest())


def origin_of(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def bare_host(value: str) -> str:
    """Hostname without a leading www, lowercased. Accepts a URL or a host."""
    try:
        host = (urllib.parse.urlsplit(value).hostname or "") if "://" in value else value.split("/")[0]
    except ValueError:  # a malformed URL from a page has no host to compare
        return ""
    host = host.lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def to_document(page: Fetched, *, robots_text: str | None, robots_source: str | None, sitemap_text: str | None, sitemap_source: str | None) -> TargetDocument:
    """Shape one fetched page for the existing single-page auditor."""
    return TargetDocument(page.url, page.final_url, "remote", page.final_url, None, page.status, page.headers, page.redirects, page.text, page.sha256, robots_text, robots_source, sitemap_text, sitemap_source, [])
