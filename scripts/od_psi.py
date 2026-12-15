"""Core Web Vitals from the free PageSpeed Insights API (v5).

Field data (real Chrome users, 28 days, 75th percentile) is what Google uses
for Core Web Vitals. Lab data is one simulated load and is reported
separately. When a page has too little traffic for field data, the field
checks stay "unknown". They are never filled in from the lab run.

An API key is optional. Without one the API allows a small number of requests
per day. Pass --key or set PAGESPEED_API_KEY. The key is never written to
any output. The page URL is sent to Google.
"""
from __future__ import annotations

import json
import urllib.parse
from typing import Any

from od_checks import FAIL, PASS, UNKNOWN, check
from od_fetch import DEFAULT_USER_AGENT, AuditError, fetch_remote

ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
CATEGORY = "performance"
# metric key in the API -> (check id, label, good threshold, poor threshold, unit divisor, unit)
FIELD = {
    "LARGEST_CONTENTFUL_PAINT_MS": ("cwv.lcp", "Largest Contentful Paint", 2500, 4000, 1000, "s"),
    "INTERACTION_TO_NEXT_PAINT": ("cwv.inp", "Interaction to Next Paint", 200, 500, 1, "ms"),
    "CUMULATIVE_LAYOUT_SHIFT_SCORE": ("cwv.cls", "Cumulative Layout Shift", 10, 25, 100, ""),
}
LAB = {"largest-contentful-paint": "lcp_ms", "cumulative-layout-shift": "cls", "total-blocking-time": "tbt_ms", "first-contentful-paint": "fcp_ms", "speed-index": "speed_index_ms"}


def request_url(page_url: str, strategy: str = "mobile", key: str | None = None) -> str:
    if strategy not in {"mobile", "desktop"}:
        raise AuditError("--strategy must be mobile or desktop")
    query = [("url", page_url), ("strategy", strategy), ("category", "performance")]
    if key:
        query.append(("key", key))
    return ENDPOINT + "?" + urllib.parse.urlencode(query)


def fetch_psi(page_url: str, *, strategy: str = "mobile", key: str | None = None, timeout: float = 90.0) -> dict[str, Any]:
    try:
        _final, status, _headers, body, _redirects = fetch_remote(request_url(page_url, strategy, key), timeout=timeout, max_bytes=12_000_000, max_redirects=2, user_agent=DEFAULT_USER_AGENT)
    except AuditError as exc:
        # The request URL carries the key, so it must not reach an error message.
        raise AuditError(str(exc).replace(key, "<key>") if key else str(exc)) from None
    try:
        payload = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise AuditError(f"PageSpeed Insights returned non-JSON (HTTP {status})") from exc
    if not isinstance(payload, dict):
        raise AuditError(f"PageSpeed Insights returned an unexpected body (HTTP {status})")
    if status != 200:
        error = payload.get("error")
        message = error.get("message", "no message") if isinstance(error, dict) else str(error or "no message")[:200]
        hint = " Set PAGESPEED_API_KEY to raise the quota." if status == 429 and not key else ""
        raise AuditError(f"PageSpeed Insights HTTP {status}: {message}.{hint}")
    return payload


def _fmt(value: float, divisor: int, unit: str) -> str:
    return f"{value / divisor:.2f}".rstrip("0").rstrip(".") + (f" {unit}" if unit else "")


def psi_checks(payload: dict[str, Any], page_url: str, strategy: str = "mobile") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Checks from field data only, plus a summary that also carries the lab numbers."""
    url_level = payload.get("loadingExperience") or {}
    origin_level = payload.get("originLoadingExperience") or {}
    # origin_fallback means the API answered a URL query with origin-wide data.
    if url_level.get("metrics") and not url_level.get("origin_fallback"):
        metrics, scope = url_level["metrics"], "url"
    elif origin_level.get("metrics") or url_level.get("metrics"):
        metrics, scope = origin_level.get("metrics") or url_level["metrics"], "origin"
    else:
        metrics, scope = {}, None
    checks: list[dict[str, Any]] = []
    field: dict[str, Any] = {}
    for key, (check_id, label, good, poor, divisor, unit) in FIELD.items():
        row = metrics.get(key) or {}
        p75 = row.get("percentile")
        if not isinstance(p75, (int, float)):
            checks.append(check(check_id, CATEGORY, UNKNOWN, f"{label}: no field data", "Chrome has too few real visits to this page or origin to report it. Lab numbers are not a substitute.", url=page_url, evidence={"strategy": strategy}))
            continue
        field[check_id] = {"p75": p75, "scope": scope, "category": row.get("category")}
        evidence = {"p75_raw": p75, "scope": scope, "strategy": strategy, "good_at_or_below": good, "poor_above": poor, "api_category": row.get("category")}
        shown = _fmt(p75, divisor, unit)
        if p75 <= good:
            checks.append(check(check_id, CATEGORY, PASS, f"{label} is good ({shown}, {scope} field data)", url=page_url, evidence=evidence))
        else:
            checks.append(check(check_id, CATEGORY, FAIL, f"{label} is {'poor' if p75 > poor else 'not yet good'} ({shown})", f"The 75th percentile over the last 28 days is {shown}; good is {_fmt(good, divisor, unit)} or less ({scope}-level field data, {strategy}).", url=page_url, priority="P1" if p75 > poor else "P2", evidence=evidence, fix=["open the full PageSpeed Insights report for this URL and work its diagnostics for this metric"]))
    lighthouse = payload.get("lighthouseResult") or {}
    audits = lighthouse.get("audits") or {}
    lab = {name: audits[audit]["numericValue"] for audit, name in LAB.items() if isinstance((audits.get(audit) or {}).get("numericValue"), (int, float))}
    score = ((lighthouse.get("categories") or {}).get("performance") or {}).get("score")
    summary = {"url": page_url, "strategy": strategy, "field_scope": scope, "field": field, "lab": {key: round(value, 3) for key, value in lab.items()}, "lab_performance_score": score, "lab_note": "Lab values are one simulated load and are not used for any check.", "source": "PageSpeed Insights API v5"}
    return checks, summary
