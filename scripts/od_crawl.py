"""Site audit: crawl a bounded set of pages and run every check on them.

Page discovery reads robots.txt and the sitemap first, then follows internal
links from the start page until the page limit. The crawl is sequential,
obeys robots.txt for its own user agent, and never leaves the start host.
The bounded sitemap-then-links design follows scripts/crawl_site.py in
AgriciDaniel/claude-seo (MIT License); this one is standard library only.
"""
from __future__ import annotations

import urllib.parse
from collections import defaultdict
from typing import Any

from xml.sax.saxutils import escape

from od_audit import PageParser, audit_document
from od_checks import FAIL, PASS, UNKNOWN, action_plan, check, from_audit, scorecard
from od_fetch import AuditError
from od_headers import header_checks
from od_hosts import host_checks
from od_llms import llms_checks
from od_page_checks import page_checks
from od_robots import allowed, parse_robots, robots_checks
from od_schema import schema_checks
from od_sitemap import collect_sitemaps, sitemap_checks
from od_source import bare_host, origin_of, to_document

SCHEMA_VERSION = "organic-discovery/site-audit/1.0"
MAX_PAGES_CEILING = 200
HOST_PATHS = 3  # deep paths tested on each alternate host, next to "/"
CRAWL_AGENT = "OrganicDiscovery"
SKIP_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".zip", ".mp4", ".mp3", ".css", ".js", ".xml", ".json", ".txt", ".ico", ".woff", ".woff2")


def clean_url(url: str) -> str:
    """Normalize a URL the user typed. A malformed one is an input error."""
    try:
        return _clean(url)
    except ValueError as exc:
        raise AuditError(f"invalid URL {url!r}: {exc}") from exc


def _clean(url: str) -> str:
    parsed = urllib.parse.urlsplit(urllib.parse.urldefrag(url.strip())[0])
    # Links on real pages carry spaces and accents. Encode them so the URL policy accepts the fetch.
    path = urllib.parse.quote(parsed.path or "/", safe="/%:@!$&'()*+,;=~-._")
    query = urllib.parse.quote(parsed.query, safe="/%:@!$&'()*+,;=~-._?")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc.lower(), path, query, ""))


def _internal_links(html_text: str, base: str) -> list[str]:
    parser = PageParser(); parser.feed(html_text); parser.close()
    found = []
    for row in parser.links:
        try:
            url = _clean(urllib.parse.urljoin(base, row["href"]))
        except ValueError:  # a malformed href is skipped, not fatal
            continue
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme in {"http", "https"} and bare_host(url) == bare_host(base) and not parsed.path.lower().endswith(SKIP_EXTENSIONS):
            found.append(url)
    return list(dict.fromkeys(found))


def _fetch(source: Any, url: str, limitations: list[str], label: str) -> Any | None:
    try:
        return source.fetch(url)
    except AuditError as exc:
        limitations.append(f"{label} unavailable: {exc}")
        return None


def _duplicates(pages: list[dict[str, Any]], field: str, check_id: str, label: str) -> list[dict[str, Any]]:
    """One record per page: fail when another audited page uses the same value."""
    live = [page for page in pages if page["status"] == 200 and page.get(field)]
    groups: dict[str, list[str]] = defaultdict(list)
    for page in live:
        groups[page[field].casefold()].append(page["url"])
    out = []
    for page in live:
        twins = [url for url in groups[page[field].casefold()] if url != page["url"]]
        if len(live) < 2:
            out.append(check(check_id, "on_page", UNKNOWN, f"Duplicate {label}s need at least two pages", url=page["url"]))
        elif twins:
            out.append(check(check_id, "on_page", FAIL, f"Pages share the same {label}", f"This {label} is also used by {len(twins)} other page(s), so search results cannot tell them apart.", url=page["url"], priority="P2", evidence={"value": page[field][:160], "also_on": twins[:5]}, fix=[f"give each page its own {label} that says what that page answers"]))
        else:
            out.append(check(check_id, "on_page", PASS, f"Page has its own {label}", url=page["url"]))
    return out


def run_site_audit(source: Any, start_url: str, *, max_pages: int = 25, old_hosts: list[str] | None = None, queries: list[str] | None = None, check_hosts: bool = True) -> dict[str, Any]:
    """Crawl from start_url and return the full site-audit document."""
    max_pages = max(1, min(max_pages, MAX_PAGES_CEILING))
    start = clean_url(start_url)
    origin = origin_of(start)
    limitations: list[str] = []
    checks: list[dict[str, Any]] = []

    home = source.fetch(start)  # a failed first fetch is a hard error, not a finding
    if not home.ok and getattr(source, "kind", "remote") == "local":
        raise AuditError(f"no local file maps to {start}; check the folder and the deployed URL")
    if home.redirects:
        if bare_host(home.final_url) != bare_host(start):
            limitations.append(f"The start URL {start} redirects to another host. The audit covers {origin_of(home.final_url)}. Run `od.py hosts` to check the redirect itself.")
        start, origin = _clean(home.final_url), origin_of(home.final_url)

    robots_url = origin + "/robots.txt"
    robots_page = _fetch(source, robots_url, limitations, "robots.txt")
    robots_text = robots_page.text if robots_page is not None and robots_page.ok else None
    robots_rows, robots_info = robots_checks(robots_text, robots_page.status if robots_page is not None else None, robots_url)
    checks += robots_rows
    rules = parse_robots(robots_text or "")

    named = robots_info["sitemaps"]
    files = collect_sitemaps(source, named or [origin + "/sitemap.xml"])
    if not named and len(files) == 1 and 400 <= (files[0].get("status") or 0) < 500:
        files = []  # the guessed default path does not exist: there is no sitemap
    sitemap_rows, sitemap_info = sitemap_checks(files, start, old_hosts=old_hosts)
    checks += sitemap_rows
    first = next((item for item in files if item.get("status") == 200 and item.get("text")), None)
    # The page auditor reads one sitemap. Hand it every URL from all files so a
    # sitemap index does not make each page look unlisted.
    sitemap_text = first["text"] if first else None
    listed: set[str] = set()  # sitemap URLs in the same normalized form the crawl uses
    for url in sitemap_info["urls"]:
        try:
            listed.add(_clean(url))
        except ValueError:
            pass
    if listed:
        sitemap_text = "<urlset>" + "".join(f"<url><loc>{escape(url)}</loc></url>" for url in sorted(listed)) + "</urlset>"

    llms_url = origin + "/llms.txt"
    llms_page = _fetch(source, llms_url, limitations, "llms.txt")
    llms_info: dict[str, Any] = {"present": False, "url": llms_url, "note": "No llms.txt. It is optional and Google Search does not use it, so nothing fails."}
    if llms_page is not None and llms_page.ok and (llms_page.headers.get("content-type", "").lower().startswith("text/html") or llms_page.text.lstrip()[:15].lower().startswith(("<!doctype html", "<html"))):
        # A catch-all route answered. That is "no llms.txt", and a missing file never fails.
        llms_info["note"] = "The llms.txt URL answers with an HTML page (a catch-all route), so there is no llms.txt. It is optional and nothing fails."
    elif llms_page is not None and llms_page.ok and llms_page.text.strip():
        llms_rows, llms_info = llms_checks(llms_page.text, llms_url, content_type=llms_page.headers.get("content-type"), old_hosts=old_hosts)
        checks += llms_rows

    if check_hosts:
        # A move is only finished when deep URLs forward too, so test a few real paths next to "/".
        known = sorted(listed) + (_internal_links(home.text, home.final_url) if home.ok else [])
        deep = [urllib.parse.urlsplit(url).path for url in known if bare_host(url) == bare_host(start)]
        checks += host_checks(source, start, old_hosts=old_hosts, paths=["/"] + [path for path in dict.fromkeys(deep) if path not in {"", "/"}][:HOST_PATHS])
    # A block or error response carries the headers of the block page, not of the site.
    checks += header_checks(home.final_url, None if getattr(source, "kind", "remote") == "local" or not home.ok else home.headers)

    # Sitemap URLs first, then links found while crawling.
    queue = [start] + [url for url in sorted(listed) if bare_host(url) == bare_host(start) and url != start]
    seen: set[str] = set()
    linked_from: dict[str, str] = {}
    root_blocked = {row["crawler"] for row in robots_info["policy"] if row["allowed"] is False}
    pages: list[dict[str, Any]] = []
    skipped_by_robots: list[str] = []
    while queue and len(pages) < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        target = urllib.parse.urlsplit(url)
        if not allowed(rules, CRAWL_AGENT, (target.path or "/") + (f"?{target.query}" if target.query else "")):
            skipped_by_robots.append(url)
            continue
        page = home if url == start else _fetch(source, url, limitations, url)
        if page is None:
            pages.append({"url": url, "status": None, "finding_codes": []})
            checks.append(check("http.error_status", "crawl_index", UNKNOWN, "Page could not be fetched", url=url))
            continue
        final = clean_url(page.final_url) if page.redirects else url
        if url != start and final != url:
            # A redirecting URL is not a page of its own. Record it once and audit the
            # target under its own address, if that address is on this site.
            if url in listed:
                checks.append(check("sitemap.url_status", "crawl_index", FAIL, "Sitemap lists a URL that redirects", f"{url} answered {page.redirects[0]['status']} and ends at {page.final_url}. A sitemap should list only final 200 URLs.", url=url, priority="P2", evidence={"final_url": page.final_url}, fix=["list the final URL, or remove the entry"]))
            pages.append({"url": url, "final_url": page.final_url, "status": page.redirects[0]["status"], "title": None, "description": None, "in_sitemap": url in listed, "finding_codes": []})
            if bare_host(final) == bare_host(start) and final not in seen and final not in queue:
                linked_from.setdefault(final, linked_from.get(url, url))
                queue.insert(0, final)
            continue
        if not page.ok and url != start:
            # One record for a dead URL. Auditing an error page would only repeat it ten ways.
            origin_note = f"linked from {linked_from[url]}" if url in linked_from else "listed in the sitemap"
            checks.append(check("links.broken_internal", "crawl_index", FAIL, "Internal URL returns an error", f"{url} answered HTTP {page.status} ({origin_note}).", url=url, priority="P1", evidence={"status": page.status, "linked_from": linked_from.get(url), "in_sitemap": url in listed}, fix=["restore the page, redirect it, or remove the link and the sitemap entry"]))
            pages.append({"url": url, "final_url": page.final_url, "status": page.status, "title": None, "description": None, "in_sitemap": url in listed, "finding_codes": ["links.broken_internal"]})
            continue
        document = to_document(page, robots_text=robots_text, robots_source=robots_url if robots_text else None, sitemap_text=sitemap_text, sitemap_source=first["url"] if first else None)
        audit, _orders, _report = audit_document(document, queries=queries if url == start else None)
        # robots.txt is judged once for the site. Keep a page record only when
        # that page is blocked for a crawler the root path allows.
        rows = [row for row in from_audit(audit, url) if not row["id"].startswith("robots.") or (row["status"] == FAIL and not set(row["evidence"].get("crawlers", [])) <= root_blocked)]
        if not page.ok:
            # The body is an error or block page. Report the status once and judge nothing in the body.
            rows = [row if row["id"].startswith(("http.error_status", "robots.", "sitemap.")) else check(row["id"], row["category"], UNKNOWN, "Not measured: the page did not load", f"The start page answered HTTP {page.status}, so its body is not the real page.", url=url) for row in rows]
            audit["findings"] = [row for row in audit["findings"] if row["code"].startswith(("http.error_status", "robots.", "sitemap."))]
            audit["extraction"].update({"title": None, "description": None})
        checks += rows
        if page.ok:
            checks.append(check("links.broken_internal", "crawl_index", PASS, "Page returns 200", url=url))
        if page.ok:
            checks += page_checks(page.text, page.final_url, old_hosts=old_hosts, is_home=url == start)
            checks += schema_checks(page.text, page.final_url, old_hosts=old_hosts, is_home=url == start)
            for link in _internal_links(page.text, page.final_url):
                linked_from.setdefault(link, url)
                if link not in seen and link not in queue:
                    queue.append(link)
        if url in listed and not page.ok:
            checks.append(check("sitemap.url_status", "crawl_index", FAIL, "Sitemap lists a URL that errors", f"{url} answered {page.status}. A sitemap should list only final 200 URLs.", url=url, priority="P2", evidence={"status": page.status}, fix=["restore the page, or remove the entry"]))
        elif url in listed:
            checks.append(check("sitemap.url_status", "crawl_index", PASS, "Sitemap URL returns 200 without a redirect", url=url))
        if url in listed and any(row["code"] == "index.noindex" for row in audit["findings"]):
            checks.append(check("sitemap.noindex_listed", "crawl_index", FAIL, "Sitemap lists a noindex page", "The sitemap asks for this URL to be indexed and the page says not to.", url=url, priority="P1", fix=["remove the URL from the sitemap, or remove noindex"]))
        extraction = audit["extraction"]
        pages.append({"url": url, "final_url": page.final_url, "status": page.status, "title": extraction["title"], "description": extraction["description"], "visible_word_count": extraction["visible_word_count"], "jsonld_types": extraction["jsonld_types"], "canonical_urls": extraction["canonical_urls"], "in_sitemap": url in listed, "finding_codes": [row["code"] for row in audit["findings"]]})
    checks += _duplicates(pages, "title", "metadata.title_duplicate", "title")
    checks += _duplicates(pages, "description", "metadata.description_duplicate", "meta description")
    if queue:
        limitations.append(f"Page limit reached: {len(pages)} pages audited, at least {len([url for url in queue if url not in seen])} more were discovered. Site-wide counts are lower bounds.")
    if skipped_by_robots:
        limitations.append(f"{len(skipped_by_robots)} URL(s) were skipped because robots.txt disallows them for this crawler.")
    limitations += ["Initial HTML only. No browser rendering, so content added by JavaScript is not seen.", "No index, ranking, citation or traffic observation. Those need Search Console and the citation log.", "Image file weight and Core Web Vitals are not measured unless the PageSpeed step is run."]
    return {
        "schema_version": SCHEMA_VERSION,
        "target": {"start_url": start, "source": getattr(source, "kind", "remote"), "old_hosts": old_hosts or []},
        "crawl": {"pages_audited": len(pages), "max_pages": max_pages, "truncated": bool(queue), "sitemap_url_count": len(sitemap_info["urls"]), "skipped_by_robots": skipped_by_robots},
        "pages": pages,
        "robots": robots_info,
        "sitemap": {"files": sitemap_info["files"], "url_count": len(sitemap_info["urls"])},
        "llms": llms_info,
        "performance": None,
        "scorecard": scorecard(checks),
        "action_plan": action_plan(checks),
        "checks": checks,
        "limitations": limitations,
        "opaque_score": None,
    }


def add_performance(result: dict[str, Any], perf_checks: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    """Attach PageSpeed results and recompute the scorecard and plan."""
    result["checks"] += perf_checks
    result["performance"] = summary
    result["scorecard"] = scorecard(result["checks"])
    result["action_plan"] = action_plan(result["checks"])


def page_titles(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Pages in the shape od_llms.generate_llms wants."""
    return [{"url": page["final_url"], "title": page["title"], "description": page["description"]} for page in result["pages"] if page.get("status") == 200]
