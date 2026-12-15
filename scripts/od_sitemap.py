"""XML sitemap validation against the sitemaps.org protocol limits.

The check list (50,000 URL and 50 MB limits, index nesting, cross-host URLs,
duplicate and malformed locations, lastmod format and identical lastmod) is
modeled on scripts/sitemap_discovery.py in AgriciDaniel/claude-seo
(MIT License). This version is standard library only.
"""
from __future__ import annotations

import re
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from typing import Any

from od_checks import FAIL, PASS, UNKNOWN, check
from od_source import bare_host

MAX_URLS = 50_000
MAX_BYTES = 50 * 1024 * 1024
# W3C Datetime: YYYY, YYYY-MM, YYYY-MM-DD, or a full timestamp with a zone.
LASTMOD_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2}))?)?)?$")
HTML_RE = re.compile(r"(?is)^\s*(?:<!doctype\s+html\b|<html\b)")
CATEGORY = "crawl_index"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_sitemap_file(text: str, *, content_type: str | None = None) -> dict[str, Any]:
    """Parse one file into {"kind": urlset|sitemapindex|html|invalid, "entries": [...]}."""
    media = (content_type or "").partition(";")[0].strip().lower()
    head = text.lstrip("﻿")[:512]
    if media == "text/html" or HTML_RE.search(head):
        return {"kind": "html", "entries": [], "error": "the URL returned an HTML page, not XML"}
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        return {"kind": "invalid", "entries": [], "error": "DOCTYPE and ENTITY declarations are refused"}
    try:
        root = ET.fromstring(text.lstrip("﻿"))
    except ET.ParseError as exc:
        return {"kind": "invalid", "entries": [], "error": str(exc)}
    kind = _local(root.tag)
    if kind not in {"urlset", "sitemapindex"}:
        return {"kind": "invalid", "entries": [], "error": f"root element is <{kind}>, expected <urlset> or <sitemapindex>"}
    entries = []
    for node in root:
        if _local(node.tag) not in {"url", "sitemap"}:
            continue
        fields = {_local(child.tag): (child.text or "").strip() for child in node}
        entries.append({"loc": fields.get("loc", ""), "lastmod": fields.get("lastmod"), "has_priority": "priority" in fields, "has_changefreq": "changefreq" in fields})
    return {"kind": kind, "entries": entries, "error": None}


def sitemap_checks(files: list[dict[str, Any]], site_url: str, *, old_hosts: list[str] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """files: [{"url", "status", "text", "content_type", "bytes"}], one per fetched sitemap."""
    checks: list[dict[str, Any]] = []
    if not files:
        checks.append(check("sitemap.present", CATEGORY, FAIL, "No sitemap was found", "robots.txt names none and /sitemap.xml did not answer with a sitemap.", url=site_url, priority="P2", fix=["publish an XML sitemap of canonical URLs and name it in robots.txt"]))
        return checks, {"files": [], "urls": []}
    site_host = bare_host(site_url)
    site_scheme = urllib.parse.urlsplit(site_url).scheme
    old = {bare_host(host) for host in old_hosts or []}
    urls: list[str] = []
    summaries = []
    for item in files:
        url = item["url"]
        if item.get("status") is None:
            checks.append(check("sitemap.reachable", CATEGORY, UNKNOWN, "Sitemap could not be fetched", f"{item.get('error') or 'The request failed'}. Not measured.", url=url))
            summaries.append({"url": url, "status": None, "kind": None, "url_count": 0})
            continue
        if url.lower().split("?")[0].endswith(".gz") or (item.get("text") or "").startswith("\x1f"):
            checks.append(check("sitemap.well_formed", CATEGORY, UNKNOWN, "Compressed sitemap was not read", "gzip sitemaps are valid but this tool does not decompress them. Not measured.", url=url))
            summaries.append({"url": url, "status": item.get("status"), "kind": "gzip", "url_count": 0})
            continue
        if item.get("status") != 200 or item.get("text") is None:
            checks.append(check("sitemap.reachable", CATEGORY, FAIL, "Sitemap does not return 200", f"HTTP {item.get('status')}.", url=url, priority="P1", evidence={"status": item.get("status")}, fix=["serve the sitemap with HTTP 200 or remove the reference to it"]))
            summaries.append({"url": url, "status": item.get("status"), "kind": None, "url_count": 0})
            continue
        checks.append(check("sitemap.reachable", CATEGORY, PASS, "Sitemap returns 200", url=url))
        parsed = parse_sitemap_file(item["text"], content_type=item.get("content_type"))
        entries = parsed["entries"]
        summaries.append({"url": url, "status": 200, "kind": parsed["kind"], "url_count": len(entries)})
        if parsed["kind"] in {"html", "invalid"}:
            checks.append(check("sitemap.well_formed", CATEGORY, FAIL, "Sitemap is not valid sitemap XML", parsed["error"], url=url, priority="P1", evidence={"kind": parsed["kind"]}, fix=["serve well-formed XML with a <urlset> or <sitemapindex> root", "keep the sitemap path out of any catch-all route"]))
            continue
        checks.append(check("sitemap.well_formed", CATEGORY, PASS, "Sitemap XML parses", url=url, evidence={"kind": parsed["kind"], "entries": len(entries)}))
        size = item.get("bytes", len(item["text"].encode("utf-8")))
        if len(entries) > MAX_URLS or size > MAX_BYTES:
            checks.append(check("sitemap.size_limits", CATEGORY, FAIL, "Sitemap is over the protocol limits", f"{len(entries)} entries and {size} bytes. The limits are 50,000 entries and 50 MB per file.", url=url, priority="P1", evidence={"entries": len(entries), "bytes": size}, fix=["split the file and list the parts in a sitemap index"]))
        else:
            checks.append(check("sitemap.size_limits", CATEGORY, PASS, "Sitemap is inside the 50,000 URL and 50 MB limits", url=url, evidence={"entries": len(entries), "bytes": size}))
        locs = [entry["loc"] for entry in entries]
        bad = [loc for loc in locs if not bare_host(loc) or not re.match(r"(?i)^https?://", loc)]
        if bad or not entries:
            checks.append(check("sitemap.loc_valid", CATEGORY, FAIL, "Sitemap has empty or non-absolute locations", f"{len(bad)} of {len(locs)} <loc> values are not absolute http(s) URLs." if entries else "The file lists no URLs.", url=url, priority="P1", evidence={"examples": bad[:5]}, fix=["write every <loc> as a full https URL"]))
        else:
            checks.append(check("sitemap.loc_valid", CATEGORY, PASS, "Every <loc> is an absolute URL", url=url))
        good = [loc for loc in locs if loc not in bad]
        if parsed["kind"] == "sitemapindex":
            continue
        urls += good
        foreign = [loc for loc in good if bare_host(loc) != site_host]
        stale = [loc for loc in foreign if bare_host(loc) in old]
        if foreign:
            checks.append(check("sitemap.cross_host", "hosts", FAIL, "Sitemap lists URLs on another host", f"{len(foreign)} of {len(good)} URLs are not on {site_host}." + (f" {len(stale)} of them on an old host." if stale else "") + " Search engines ignore sitemap entries for a host the sitemap does not belong to.", url=url, priority="P0" if stale or len(foreign) == len(good) else "P1", evidence={"examples": foreign[:5], "count": len(foreign)}, fix=["regenerate the sitemap with the canonical host in every <loc>"]))
        else:
            checks.append(check("sitemap.cross_host", "hosts", PASS, "Every sitemap URL is on the site host", url=url))
        insecure = [loc for loc in good if site_scheme == "https" and loc.startswith("http://")]
        if insecure:
            checks.append(check("sitemap.https", "hosts", FAIL, "Sitemap lists http URLs on an https site", f"{len(insecure)} URLs use http.", url=url, priority="P2", evidence={"examples": insecure[:5]}, fix=["list the https URL each page redirects to"]))
        else:
            checks.append(check("sitemap.https", "hosts", PASS, "Sitemap URLs use the site scheme", url=url))
        repeats = [loc for loc, count in Counter(good).items() if count > 1]
        if repeats:
            checks.append(check("sitemap.duplicates", CATEGORY, FAIL, "Sitemap lists the same URL more than once", f"{len(repeats)} URLs repeat.", url=url, priority="P3", evidence={"examples": repeats[:5]}, fix=["list each canonical URL once"]))
        else:
            checks.append(check("sitemap.duplicates", CATEGORY, PASS, "No URL is listed twice", url=url))
        lastmods = [entry["lastmod"] for entry in entries if entry["lastmod"]]
        invalid = [value for value in lastmods if not LASTMOD_RE.match(value)]
        if not lastmods:
            checks.append(check("sitemap.lastmod", CATEGORY, UNKNOWN, "No lastmod values to check", "lastmod is optional.", url=url))
        elif invalid:
            checks.append(check("sitemap.lastmod", CATEGORY, FAIL, "Some lastmod values are not W3C dates", f"{len(invalid)} of {len(lastmods)} values do not parse.", url=url, priority="P3", evidence={"examples": invalid[:5]}, fix=["write lastmod as YYYY-MM-DD or a full timestamp with a time zone"]))
        elif len(lastmods) >= 5 and len(set(lastmods)) == 1:
            checks.append(check("sitemap.lastmod", CATEGORY, FAIL, "Every lastmod is identical", f"All {len(lastmods)} entries say {lastmods[0]}. Google ignores lastmod when it does not track real changes.", url=url, priority="P3", evidence={"value": lastmods[0]}, fix=["set lastmod from each page's real last change, or drop it"]))
        else:
            checks.append(check("sitemap.lastmod", CATEGORY, PASS, "lastmod values are valid dates", url=url, evidence={"count": len(lastmods)}))
    unique = list(dict.fromkeys(urls))
    return checks, {"files": summaries, "urls": unique, "url_count": len(unique)}


def collect_sitemaps(source: Any, start_urls: list[str], *, max_files: int = 20) -> list[dict[str, Any]]:
    """Fetch the sitemaps and one level of index children. Fetch failures are recorded, not raised."""
    from od_fetch import AuditError

    queue = [(url, 0) for url in start_urls]
    seen: set[str] = set()
    files: list[dict[str, Any]] = []
    while queue and len(files) < max_files:
        url, depth = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            page = source.fetch(url)
        except AuditError as exc:
            files.append({"url": url, "status": None, "text": None, "error": str(exc)})
            continue
        files.append({"url": url, "status": page.status, "text": page.text if page.ok else None, "content_type": page.headers.get("content-type"), "bytes": len(page.text.encode("utf-8"))})
        if page.ok and depth == 0:
            parsed = parse_sitemap_file(page.text, content_type=page.headers.get("content-type"))
            if parsed["kind"] == "sitemapindex":
                queue += [(entry["loc"], 1) for entry in parsed["entries"] if entry["loc"]]
    return files
