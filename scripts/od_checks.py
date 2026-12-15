"""Named check records, the transparent scorecard and the action plan.

Every check is one record with an id, a category, a status and its evidence.
The scorecard is arithmetic over those records and nothing else. The method
and the reason for each weight are written down in references/scoring.md.
"""
from __future__ import annotations

from typing import Any

# status values. "review" needs a human decision. "unknown" was not measured.
PASS, FAIL, REVIEW, UNKNOWN = "pass", "fail", "review", "unknown"
P_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

# (id, label, weight). Weights are documented in references/scoring.md.
CATEGORIES: tuple[tuple[str, str, int], ...] = (
    ("crawl_index", "Crawl and index", 25),
    ("hosts", "Host consolidation", 15),
    ("on_page", "On-page", 15),
    ("structured_data", "Structured data", 10),
    ("ai_access", "AI crawler access", 10),
    ("content", "Content and E-E-A-T", 10),
    ("images", "Images", 5),
    ("security", "Transport and security headers", 5),
    ("performance", "Performance", 5),
)
WEIGHTS = {cid: weight for cid, _label, weight in CATEGORIES}
LABELS = {cid: label for cid, label, _weight in CATEGORIES}

# Auditor finding code -> (category, title used when the check passes).
# A code listed in NEEDS is unknown, not a pass, when the page has nothing for it to judge.
AUDITOR_CHECKS: dict[str, tuple[str, str]] = {
    "http.error_status": ("crawl_index", "Page returns a successful status"),
    "http.non_html": ("crawl_index", "Response is identified as HTML"),
    "robots.search_blocked": ("crawl_index", "Search crawlers may fetch the page"),
    "robots.ai_search_blocked": ("ai_access", "AI search crawlers may fetch the page"),
    "index.noindex": ("crawl_index", "No noindex directive"),
    "canonical.missing": ("crawl_index", "Canonical link is present"),
    "canonical.multiple": ("crawl_index", "Only one canonical link"),
    "canonical.cross_host": ("hosts", "Canonical stays on the fetched host"),
    "canonical.mismatch": ("crawl_index", "Canonical matches the fetched URL"),
    "rendering.javascript_only_risk": ("crawl_index", "Core content is in the initial HTML"),
    "sitemap.html_response": ("crawl_index", "Sitemap URL returns XML"),
    "sitemap.invalid": ("crawl_index", "Sitemap XML parses"),
    "sitemap.target_missing": ("crawl_index", "Page is listed in the sitemap"),
    "metadata.title_missing": ("on_page", "Title is present"),
    "metadata.description_missing": ("on_page", "Meta description is present"),
    "metadata.lang_missing": ("on_page", "Document language is declared"),
    "accessibility.viewport_missing": ("on_page", "Viewport metadata is present"),
    "headings.h1_missing": ("on_page", "One H1 is present"),
    "headings.multiple_h1": ("on_page", "Only one H1"),
    "headings.level_skip": ("on_page", "Heading levels do not skip"),
    "links.empty_anchor": ("on_page", "Links have accessible text"),
    "images.alt_missing": ("images", "Images carry an alt attribute"),
    "schema.invalid_jsonld": ("structured_data", "JSON-LD parses"),
    "schema.visible_mismatch": ("structured_data", "Schema values appear in visible text"),
    "manipulation.hidden_instruction": ("content", "No hidden machine-targeted instructions"),
    "manipulation.substantial_hidden_text": ("content", "No substantial hidden text"),
}
# Check code -> the extraction count that must be above zero before the check can pass.
NEEDS = {
    "canonical.multiple": "canonical_urls",
    "canonical.cross_host": "canonical_urls",
    "canonical.mismatch": "canonical_urls",
    "headings.multiple_h1": "heading_count",
    "headings.level_skip": "heading_count",
    "links.empty_anchor": "link_count",
    "images.alt_missing": "image_count",
    "schema.invalid_jsonld": "jsonld_types",
    "schema.visible_mismatch": "jsonld_types",
}
# Reported when they fail, never counted as a pass: absence is ambiguous.
FAIL_ONLY = {
    "article.author_missing": "content",
    "article.date_missing": "content",
    "content.query_gap": "content",
    "claims.provenance_gap": "content",  # no finding can mean no claim was made at all
    "offer.material_fact_gap": "content",  # no finding can mean the page makes no offer
    "canonical.local_fixture_mismatch": "crawl_index",
}


def check(check_id: str, category: str, status: str, title: str, detail: str = "", *, url: str | None = None, priority: str = "P2", evidence: dict[str, Any] | None = None, fix: list[str] | None = None) -> dict[str, Any]:
    if category not in WEIGHTS:
        raise ValueError(f"unknown check category: {category}")
    if status not in {PASS, FAIL, REVIEW, UNKNOWN}:
        raise ValueError(f"unknown check status: {status}")
    return {
        "id": check_id,
        "category": category,
        "status": status,
        "priority": priority if status in {FAIL, REVIEW} else None,
        "title": title,
        "detail": detail,
        "url": url,
        "evidence": evidence or {},
        "fix": fix or [],
    }


def from_audit(audit: dict[str, Any], url: str | None = None) -> list[dict[str, Any]]:
    """Turn one auditor result into named pass, fail and unknown records."""
    url = url or audit["target"].get("final_url") or audit["target"]["display"]
    extraction = audit["extraction"]
    failed = {row["code"]: row for row in audit["findings"]}
    robots_unknown = all(row["allowed"] is None for row in extraction["robots_controls"])
    sitemap_absent = not extraction["sitemap"]["present"]
    no_url = audit["target"].get("final_url") is None
    out: list[dict[str, Any]] = []
    for code, (category, title) in AUDITOR_CHECKS.items():
        row = failed.get(code)
        if row:
            out.append(check(code, category, FAIL, row["title"], row["detail"], url=url, priority=row["priority"], evidence=row["evidence"], fix=row["change"]))
            continue
        unknown = (
            (code.startswith("robots.") and robots_unknown)
            or (code.startswith("sitemap.") and sitemap_absent)
            or (code in {"canonical.cross_host", "canonical.mismatch"} and no_url)
        )
        reason = "not measured: no robots.txt, sitemap or deployed URL was available for this check" if unknown else ""
        if not unknown and code in NEEDS and not extraction.get(NEEDS[code]):
            unknown, reason = True, "not measured: the page has nothing for this check to judge"
        out.append(check(code, category, UNKNOWN if unknown else PASS, title, reason, url=url))
    for code, category in FAIL_ONLY.items():
        row = failed.get(code)
        if row:
            out.append(check(code, category, FAIL, row["title"], row["detail"], url=url, priority=row["priority"], evidence=row["evidence"], fix=row["change"]))
    return out


def _rate(numerator: int, denominator: int) -> dict[str, Any]:
    return {"rate": round(numerator / denominator, 4) if denominator else None, "numerator": numerator, "denominator": denominator}


def scorecard(checks: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-category pass rates plus one weighted mean over measured categories.

    pass rate = passed / (passed + failed). "review" and "unknown" records are
    counted and shown but never enter a numerator or a denominator, so missing
    data cannot raise or lower a rate.
    """
    rows = []
    weighted = 0.0
    used = 0
    excluded = []
    for cid, label, weight in CATEGORIES:
        mine = [row for row in checks if row["category"] == cid]
        counts = {status: sum(row["status"] == status for row in mine) for status in (PASS, FAIL, REVIEW, UNKNOWN)}
        rate = _rate(counts[PASS], counts[PASS] + counts[FAIL])
        rows.append({"id": cid, "label": label, "weight": weight, "passed": counts[PASS], "failed": counts[FAIL], "review": counts[REVIEW], "unknown": counts[UNKNOWN], "pass_rate": rate})
        if rate["rate"] is None:
            excluded.append(cid)
        else:
            weighted += rate["rate"] * weight
            used += weight
    return {
        "method": "references/scoring.md",
        "meaning": "Share of named deterministic checks that passed. It is not a ranking, citation or traffic prediction.",
        "categories": rows,
        "weighted_pass_rate": {
            "rate": round(weighted / used, 4) if used else None,
            "weight_measured": used,
            "weight_total": sum(WEIGHTS.values()),
            "categories_not_measured": excluded,
        },
    }


def action_plan(checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group failing records by check id and put the biggest fix first.

    Order: priority, then category weight, then how many pages are affected.
    """
    groups: dict[str, dict[str, Any]] = {}
    for row in checks:
        if row["status"] != FAIL:
            continue
        item = groups.setdefault(row["id"], {"check_id": row["id"], "category": row["category"], "priority": row["priority"], "title": row["title"], "detail": row["detail"], "fix": row["fix"], "urls": [], "evidence": row["evidence"]})
        if P_ORDER[row["priority"]] < P_ORDER[item["priority"]]:
            item["priority"] = row["priority"]
        if row["url"] and row["url"] not in item["urls"]:
            item["urls"].append(row["url"])
    plan = sorted(groups.values(), key=lambda item: (P_ORDER[item["priority"]], -WEIGHTS[item["category"]], -len(item["urls"]), item["check_id"]))
    for rank, item in enumerate(plan, 1):
        item["rank"] = rank
        item["affected_count"] = max(1, len(item["urls"]))
    return plan


def percent(rate: dict[str, Any]) -> str:
    if rate["rate"] is None:
        return "not measured"
    return f"{rate['rate'] * 100:.0f}% ({rate['numerator']}/{rate['denominator']})"
