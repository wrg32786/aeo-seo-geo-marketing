"""robots.txt policy for search crawlers, AI search crawlers and AI training.

The matcher follows RFC 9309: the most specific user-agent group wins, the
longest matching rule wins, Allow wins a tie, and * and $ are wildcards.
The crawler roles come from each vendor's own documentation. The idea of
reporting search, user-triggered and training agents separately is shared
with scripts/agentic_check.py in AgriciDaniel/claude-seo (MIT License).

Blocking a training crawler is the owner's choice and is never a failure.
"""
from __future__ import annotations

import re
from typing import Any

from od_checks import FAIL, PASS, REVIEW, UNKNOWN, check

# (token, operator, role). Roles: search, ai_search, user_fetch, training.
CRAWLERS: tuple[tuple[str, str, str], ...] = (
    ("Googlebot", "Google", "search"),
    ("bingbot", "Microsoft", "search"),
    ("OAI-SearchBot", "OpenAI", "ai_search"),
    ("Claude-SearchBot", "Anthropic", "ai_search"),
    ("PerplexityBot", "Perplexity", "ai_search"),
    ("ChatGPT-User", "OpenAI", "user_fetch"),
    ("Claude-User", "Anthropic", "user_fetch"),
    ("Perplexity-User", "Perplexity", "user_fetch"),
    ("GPTBot", "OpenAI", "training"),
    ("ClaudeBot", "Anthropic", "training"),
    ("Google-Extended", "Google", "training"),
    ("Applebot-Extended", "Apple", "training"),
    ("CCBot", "Common Crawl", "training"),
    ("meta-externalagent", "Meta", "training"),
    ("Bytespider", "ByteDance", "training"),
    ("Amazonbot", "Amazon", "training"),
)
ROLE_MEANING = {
    "search": "classic search indexing",
    "ai_search": "AI search indexing and citation",
    "user_fetch": "a fetch a person asked an assistant to make",
    "training": "model training or a training opt-out token",
}


def parse_robots(text: str) -> dict[str, Any]:
    """Return {"groups": [{"agents": [...], "rules": [(allow, pattern)]}], "sitemaps": [...]}."""
    groups: list[dict[str, Any]] = []
    sitemaps: list[str] = []
    current: dict[str, Any] | None = None
    last_was_agent = False
    for raw in text.lstrip("﻿").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if not last_was_agent or current is None:
                current = {"agents": [], "rules": []}
                groups.append(current)
            current["agents"].append(value.lower())
            last_was_agent = True
            continue
        if key == "sitemap":
            if value:
                sitemaps.append(value)
            continue
        if key in {"allow", "disallow"} and current is not None:
            if value:  # an empty Disallow allows everything
                current["rules"].append((key == "allow", value))
        if key in {"allow", "disallow"}:  # other records (Crawl-delay) do not end a group
            last_was_agent = False
    return {"groups": groups, "sitemaps": sitemaps}


def _pattern(rule: str) -> re.Pattern[str]:
    anchored = rule.endswith("$")
    body = rule[:-1] if anchored else rule
    return re.compile("".join(".*" if char == "*" else re.escape(char) for char in body) + ("$" if anchored else ""))


def rules_for(parsed: dict[str, Any], agent: str) -> tuple[list[tuple[bool, str]], str | None]:
    """Rules of the group that names this agent, else the * group."""
    token = agent.lower()
    named = [rule for group in parsed["groups"] if token in group["agents"] for rule in group["rules"]]
    if any(token in group["agents"] for group in parsed["groups"]):
        return named, token
    star = [rule for group in parsed["groups"] if "*" in group["agents"] for rule in group["rules"]]
    if any("*" in group["agents"] for group in parsed["groups"]):
        return star, "*"
    return [], None


def allowed(parsed: dict[str, Any], agent: str, path: str = "/") -> bool:
    rules, _group = rules_for(parsed, agent)
    best: tuple[int, bool] | None = None
    for allow, rule in rules:
        if _pattern(rule).match(path):
            score = (len(rule), allow)
            if best is None or score > best:
                best = score
    return True if best is None else best[1]


def policy_table(parsed: dict[str, Any] | None, path: str = "/") -> list[dict[str, Any]]:
    rows = []
    for token, operator, role in CRAWLERS:
        if parsed is None:
            rows.append({"crawler": token, "operator": operator, "role": role, "allowed": None, "matched_group": None})
            continue
        _rules, group = rules_for(parsed, token)
        rows.append({"crawler": token, "operator": operator, "role": role, "allowed": allowed(parsed, token, path), "matched_group": group})
    return rows


def robots_checks(text: str | None, status: int | None, url: str, path: str = "/") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Checks plus the full per-crawler policy table for one robots.txt."""
    checks: list[dict[str, Any]] = []
    if status is None:
        checks.append(check("robots.fetch_status", "crawl_index", UNKNOWN, "robots.txt could not be fetched", "The request failed, so crawler policy was not measured.", url=url))
        return checks, {"url": url, "status": None, "policy": policy_table(None), "sitemaps": []}
    if status >= 500:
        checks.append(check("robots.fetch_status", "crawl_index", FAIL, "robots.txt returns a server error", f"HTTP {status}. Google treats a robots.txt server error as a full disallow until it recovers.", url=url, priority="P0", evidence={"status": status}, fix=["serve robots.txt with HTTP 200, or 404 if the site has no rules"]))
        return checks, {"url": url, "status": status, "policy": policy_table(None), "sitemaps": []}
    present = 200 <= status < 300 and text is not None
    parsed = parse_robots(text or "") if present else {"groups": [], "sitemaps": []}
    table = policy_table(parsed, path)
    detail = f"HTTP {status}." if present else f"HTTP {status}. No robots.txt means every crawler is allowed."
    checks.append(check("robots.fetch_status", "crawl_index", PASS, "robots.txt answers without a server error", detail, url=url, evidence={"status": status}))
    for row in table:
        token, role = row["crawler"], row["role"]
        evidence = {"crawler": token, "operator": row["operator"], "matched_group": row["matched_group"], "path": path}
        if role == "search":
            if row["allowed"]:
                checks.append(check(f"robots.search.{token.lower()}", "crawl_index", PASS, f"{token} may fetch {path}", url=url, evidence=evidence))
            else:
                checks.append(check(f"robots.search.{token.lower()}", "crawl_index", FAIL, f"{token} is blocked from {path}", f"robots.txt disallows {token}, so {row['operator']} cannot crawl the site for search.", url=url, priority="P0", evidence=evidence, fix=[f"allow {token} unless the site is meant to stay out of search"]))
        elif role == "ai_search":
            if row["allowed"]:
                checks.append(check(f"robots.ai_search.{token.lower()}", "ai_access", PASS, f"{token} may fetch {path}", url=url, evidence=evidence))
            else:
                checks.append(check(f"robots.ai_search.{token.lower()}", "ai_access", FAIL, f"{token} is blocked from {path}", f"{token} is how {row['operator']} finds pages to cite in its search answers. This is separate from model training.", url=url, priority="P1", evidence=evidence, fix=[f"add a User-agent: {token} group with Allow: / if you want {row['operator']} search to cite the site", "leave the training crawler rules as they are"]))
    blocked_user = [row["crawler"] for row in table if row["role"] == "user_fetch" and row["allowed"] is False]
    if blocked_user:
        checks.append(check("robots.ai_user_fetch", "ai_access", REVIEW, "Assistant fetches made for a user are blocked", ", ".join(blocked_user) + " cannot open a page when a person asks an assistant to read it. Confirm that is intended.", url=url, priority="P3", evidence={"crawlers": blocked_user}))
    else:
        checks.append(check("robots.ai_user_fetch", "ai_access", PASS, "Assistant fetches made for a user are allowed", url=url))
    if present:
        if parsed["sitemaps"]:
            checks.append(check("robots.sitemap_directive", "crawl_index", PASS, "robots.txt names a sitemap", url=url, evidence={"sitemaps": parsed["sitemaps"]}))
        else:
            checks.append(check("robots.sitemap_directive", "crawl_index", FAIL, "robots.txt does not name a sitemap", "A Sitemap line lets every crawler find the sitemap without guessing its URL.", url=url, priority="P3", fix=["add a line: Sitemap: https://your-host/sitemap.xml"]))
    return checks, {"url": url, "status": status, "policy": table, "sitemaps": parsed["sitemaps"], "training_note": "Training crawlers are listed for information. Blocking them is the owner's choice and does not change AI search citation."}
