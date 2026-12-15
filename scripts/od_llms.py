"""Validate or generate an llms.txt file (the llmstxt.org proposal).

llms.txt is optional. Google says Google Search does not use it, so a site
without one loses nothing here and no check fails for a missing file. These
checks only run when a file exists, so a broken one is not left in place.
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Any

from od_checks import FAIL, PASS, REVIEW, check
from od_source import bare_host

LINK_RE = re.compile(r"^\s*[-*]\s+\[([^\]]*)\]\(([^)\s]+)\)(?:\s*:\s*(.*))?\s*$")
HTML_RE = re.compile(r"(?is)^\s*(?:<!doctype\s+html\b|<html\b)")
CATEGORY = "ai_access"


def parse_llms(text: str) -> dict[str, Any]:
    """Split the file into its H1, blockquote summary, H2 sections and links."""
    title = None
    h1_count = 0
    summary: list[str] = []
    sections: list[dict[str, Any]] = []
    bad_items: list[dict[str, Any]] = []
    in_fence = False
    first_content: str | None = None
    for number, raw in enumerate(text.lstrip("﻿").splitlines(), 1):
        line = raw.rstrip()
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not line.strip():
            continue
        if first_content is None:
            first_content = line
        if line.startswith("# "):
            h1_count += 1
            title = title or line[2:].strip()
        elif line.startswith("## "):
            sections.append({"title": line[3:].strip(), "links": []})
        elif line.startswith(">") and not sections:
            summary.append(line.lstrip("> ").strip())
        elif sections and re.match(r"^\s*[-*]\s+", line):
            match = LINK_RE.match(line)
            if match:
                sections[-1]["links"].append({"name": match.group(1).strip(), "url": match.group(2), "notes": (match.group(3) or "").strip(), "line": number})
            else:
                bad_items.append({"line": number, "text": line.strip()[:120]})
    return {"title": title, "h1_count": h1_count, "starts_with_h1": bool(first_content and first_content.startswith("# ")), "summary": " ".join(summary) or None, "sections": sections, "bad_items": bad_items}


def llms_checks(text: str, url: str, *, content_type: str | None = None, old_hosts: list[str] | None = None, statuses: dict[str, int | None] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Checks for a file that exists. statuses maps a linked URL to its HTTP status."""
    checks: list[dict[str, Any]] = []
    if (content_type or "").partition(";")[0].strip().lower() == "text/html" or HTML_RE.search(text[:512]):
        checks.append(check("llms.html_response", CATEGORY, FAIL, "llms.txt URL returns an HTML page", "A catch-all route answered instead of a text file. A tool that asks for llms.txt gets your app shell.", url=url, priority="P2", evidence={"content_type": content_type}, fix=["serve a real text/plain or text/markdown file at /llms.txt, or return 404"]))
        return checks, {"present": True, "valid": False, "url": url}
    checks.append(check("llms.html_response", CATEGORY, PASS, "llms.txt is served as text", url=url, evidence={"content_type": content_type}))
    parsed = parse_llms(text)
    links = [link for section in parsed["sections"] for link in section["links"]]
    if parsed["h1_count"] == 1 and parsed["starts_with_h1"]:
        checks.append(check("llms.h1", CATEGORY, PASS, "File opens with one H1 name", url=url, evidence={"title": parsed["title"]}))
    else:
        checks.append(check("llms.h1", CATEGORY, FAIL, "File does not open with exactly one H1", f"Found {parsed['h1_count']} H1 lines. The H1 with the site or project name is the only required part of the format.", url=url, priority="P2", evidence={"h1_count": parsed["h1_count"], "starts_with_h1": parsed["starts_with_h1"]}, fix=["start the file with a single line: # Site or project name"]))
    relative = [link for link in links if not re.match(r"(?i)^https?://[^/\s]", link["url"])]
    if parsed["bad_items"] or relative:
        checks.append(check("llms.link_format", CATEGORY, FAIL, "Some list items are not usable links", "Items under an H2 must be `- [name](https://absolute-url): optional notes`.", url=url, priority="P3", evidence={"not_links": parsed["bad_items"][:5], "not_absolute": [link["url"] for link in relative[:5]]}, fix=["write each item as a Markdown link with an absolute https URL"]))
    else:
        checks.append(check("llms.link_format", CATEGORY, PASS, "Every list item is an absolute Markdown link", url=url, evidence={"link_count": len(links)}))
    old = {bare_host(host) for host in old_hosts or []}
    stale = [link["url"] for link in links if bare_host(link["url"]) in old]
    if old:
        if stale:
            checks.append(check("llms.old_host_links", "hosts", FAIL, "llms.txt links to an old host", f"{len(stale)} link(s) point at a host you are moving away from.", url=url, priority="P2", evidence={"links": stale[:10]}, fix=["rewrite the links to the canonical host"]))
        else:
            checks.append(check("llms.old_host_links", "hosts", PASS, "No llms.txt link points at an old host", url=url))
    if statuses is not None:
        # A link whose fetch failed (None) was not measured. It is neither broken nor fine.
        measured = [link["url"] for link in links if statuses.get(link["url"]) is not None]
        broken = {url: statuses[url] for url in measured if statuses[url] != 200}
        if broken:
            checks.append(check("llms.links_resolve", CATEGORY, FAIL, "Some llms.txt links do not return 200", f"{len(broken)} of {len(measured)} checked links failed or redirected.", url=url, priority="P2", evidence={"statuses": broken}, fix=["point each link at the final 200 URL or remove it"]))
        elif measured:
            checks.append(check("llms.links_resolve", CATEGORY, PASS, "Checked llms.txt links return 200", url=url, evidence={"checked": len(measured)}))
    if not parsed["summary"]:
        checks.append(check("llms.summary", CATEGORY, REVIEW, "No blockquote summary", "The format suggests a one-paragraph `> summary` under the H1. It is optional.", url=url, priority="P3"))
    return checks, {"present": True, "valid": not any(row["status"] == FAIL for row in checks), "url": url, "title": parsed["title"], "summary": parsed["summary"], "sections": [{"title": section["title"], "link_count": len(section["links"])} for section in parsed["sections"]], "link_count": len(links)}


def _clean(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").replace("[", "(").replace("]", ")")).strip()


def generate_llms(name: str, summary: str | None, pages: list[dict[str, Any]]) -> str:
    """Build llms.txt from page titles and descriptions that already exist.

    pages: [{"url", "title", "description"}]. Nothing is invented: a page with
    no title is listed by its URL path and a page with no description gets no note.
    Pages are grouped by their first path segment.
    """
    groups: dict[str, list[str]] = {}
    seen: set[str] = set()
    for page in pages:
        url = page["url"]
        if url in seen:
            continue
        seen.add(url)
        path = urllib.parse.urlsplit(url).path.strip("/")
        segment = path.split("/")[0] if "/" in path else ""
        heading = segment.replace("-", " ").replace("_", " ").title() if segment else "Pages"
        title = _clean(page.get("title")) or ("/" + path if path else url)
        note = _clean(page.get("description"))
        groups.setdefault(heading, []).append(f"- [{title}]({url})" + (f": {note}" if note else ""))
    lines = [f"# {_clean(name)}", ""]
    if _clean(summary):
        lines += [f"> {_clean(summary)}", ""]
    for heading in sorted(groups, key=lambda item: (item != "Pages", item)):
        lines += [f"## {heading}", "", *groups[heading], ""]
    return "\n".join(lines)
