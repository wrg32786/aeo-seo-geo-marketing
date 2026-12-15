"""Host consolidation: every other address for the site should 301 to one host.

This is the check for a domain move that half finished. An old or alternate
host that still answers 200 competes with the canonical host, which is how
Search Console ends up reporting "Alternate page with proper canonical tag".
It also covers http to https and www against the bare domain.
"""
from __future__ import annotations

import urllib.parse
from typing import Any

from od_checks import FAIL, PASS, REVIEW, UNKNOWN, check
from od_fetch import AuditError

PERMANENT = {301, 308}
CATEGORY = "hosts"


def variants(canonical_url: str, old_hosts: list[str] | None = None, paths: list[str] | None = None) -> list[dict[str, str]]:
    """Every address that should end at the canonical URL, with the check id it feeds."""
    try:
        parsed = urllib.parse.urlsplit(canonical_url)
        port = f":{parsed.port}" if parsed.port else ""
    except ValueError as exc:
        raise AuditError(f"invalid canonical URL: {exc}") from exc
    name = (parsed.hostname or "").lower()
    paths = [path if path.startswith("/") else "/" + path for path in paths or ["/"]]
    host = name + port
    other = (name[4:] if name.startswith("www.") else "www." + name) + port
    rows = []
    for path in paths or ["/"]:
        target = f"{parsed.scheme}://{host}{path}"
        if parsed.scheme == "https" and not port:
            rows.append({"id": "hosts.http_to_https", "label": "http", "url": f"http://{host}{path}", "target": target})
        rows.append({"id": "hosts.www_apex", "label": "www or bare domain", "url": f"{parsed.scheme}://{other}{path}", "target": target})
        for old in old_hosts or []:
            old_host = (urllib.parse.urlsplit(old).netloc if "://" in old else old.split("/")[0]).lower()
            # An old www host can keep serving 200 after the bare one redirects, so test both forms.
            twin = old_host[4:] if old_host.startswith("www.") else "www." + old_host
            for name in dict.fromkeys((old_host, twin)) if old_host else ():
                if name in {host, other} or any(seen["url"] == f"https://{name}{path}" for seen in rows):
                    continue
                rows.append({"id": "hosts.old_host", "label": "old host", "url": f"https://{name}{path}", "target": target})
                rows.append({"id": "hosts.old_host", "label": "old host", "url": f"http://{name}{path}", "target": target})
    return rows


def _same(left: str, right: str) -> bool:
    a, b = urllib.parse.urlsplit(left), urllib.parse.urlsplit(right)
    return (a.scheme, a.netloc.lower(), a.path.rstrip("/") or "/") == (b.scheme, b.netloc.lower(), b.path.rstrip("/") or "/")


def judge(row: dict[str, str], page: Any) -> dict[str, Any]:
    """Turn one fetched variant into a check record."""
    url, target, label = row["url"], row["target"], row["label"]
    hops = [{"from": hop["from"], "to": hop["to"], "status": hop["status"]} for hop in page.redirects]
    evidence = {"requested": url, "final_url": page.final_url, "final_status": page.status, "redirects": hops, "expected": target}
    old = row["id"] == "hosts.old_host"
    if not hops:
        if page.status < 400:
            return check(row["id"], CATEGORY, FAIL, f"The {label} address answers {page.status} instead of redirecting", f"{url} serves its own copy of the page. It should 301 to {target}.", url=url, priority="P0" if old else "P1", evidence=evidence, fix=[f"add a permanent 301 redirect from {urllib.parse.urlsplit(url).netloc} to the canonical host, keeping the path", "keep the redirect in place for at least a year after a domain move"])
        if old:
            return check(row["id"], CATEGORY, FAIL, f"The old host answers {page.status} with no redirect", f"{url} is an error page. Links and bookmarks to the old host are lost instead of being forwarded.", url=url, priority="P1", evidence=evidence, fix=["301 the old host to the same path on the canonical host"])
        return check(row["id"], CATEGORY, REVIEW, f"The {label} address answers {page.status}", f"{url} does not redirect to {target}. Confirm nothing links to it.", url=url, priority="P3", evidence=evidence)
    if not _same(page.final_url, target):
        return check(row["id"], CATEGORY, FAIL, f"The {label} address redirects somewhere else", f"{url} ends at {page.final_url}, not {target}.", url=url, priority="P1", evidence=evidence, fix=["send the redirect straight to the canonical URL for the same path"])
    temporary = [hop for hop in hops if hop["status"] not in PERMANENT]
    if temporary:
        return check(row["id"], CATEGORY, FAIL, f"The {label} address uses a temporary redirect", f"{url} redirects with HTTP {temporary[0]['status']}. A 301 or 308 tells search engines the move is permanent.", url=url, priority="P2", evidence=evidence, fix=["change the redirect to 301"])
    if len(hops) > 2:
        return check(row["id"], CATEGORY, FAIL, f"The {label} address takes {len(hops)} redirects", f"{url} reaches {target} after {len(hops)} hops.", url=url, priority="P3", evidence=evidence, fix=["redirect to the final URL in one hop"])
    return check(row["id"], CATEGORY, PASS, f"The {label} address permanently redirects {urllib.parse.urlsplit(url).path or '/'} to the same path on the canonical host", url=url, evidence=evidence)


def host_checks(source: Any, canonical_url: str, *, old_hosts: list[str] | None = None, paths: list[str] | None = None) -> list[dict[str, Any]]:
    """Fetch each variant through the source. A local source cannot measure redirects."""
    checks: list[dict[str, Any]] = []
    for row in variants(canonical_url, old_hosts, paths):
        if getattr(source, "kind", "remote") == "local":
            checks.append(check(row["id"], CATEGORY, UNKNOWN, f"The {row['label']} address was not measured", "Redirects cannot be observed from a local folder. Run this against the deployed site.", url=row["url"]))
            continue
        try:
            page = source.fetch(row["url"])
        except AuditError as exc:
            checks.append(check(row["id"], CATEGORY, UNKNOWN, f"The {row['label']} address could not be fetched", f"{exc}." + (" If this host has no DNS record there is nothing to redirect; if it should exist, fix it." if "DNS resolution failed" in str(exc) else ""), url=row["url"], evidence={"error": str(exc)}))
            continue
        checks.append(judge(row, page))
    return checks
