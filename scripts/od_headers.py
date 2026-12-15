"""Transport and security header checks for one response.

These are a security and trust matter. They are not a confirmed ranking or
citation signal, and the report says so. The header list follows
scripts/transport_check.py in AgriciDaniel/claude-seo (MIT License).
"""
from __future__ import annotations

import re
from typing import Any

from od_checks import FAIL, PASS, UNKNOWN, check

ONE_YEAR = 31_536_000
CATEGORY = "security"
NAMES = ("transport.https", "headers.hsts", "headers.nosniff", "headers.frame_protection", "headers.csp", "headers.referrer_policy")


def header_checks(final_url: str, headers: dict[str, str] | None) -> list[dict[str, Any]]:
    """headers is None when the page came from a local folder: nothing was measured."""
    if headers is None:
        return [check(name, CATEGORY, UNKNOWN, "Not measured for a local file", "Response headers exist only on a deployed site.", url=final_url) for name in NAMES]
    headers = {key.lower(): value for key, value in headers.items()}
    out: list[dict[str, Any]] = []
    https = final_url.lower().startswith("https://")
    if https:
        out.append(check("transport.https", CATEGORY, PASS, "Page is served over HTTPS", url=final_url))
    else:
        out.append(check("transport.https", CATEGORY, FAIL, "Page is served over plain HTTP", "The final URL is not HTTPS.", url=final_url, priority="P1", fix=["serve the site over HTTPS and redirect http to https"]))

    hsts = headers.get("strict-transport-security")
    match = re.search(r"max-age\s*=\s*\"?(\d+)", hsts or "", re.IGNORECASE)
    max_age = int(match.group(1)) if match else None
    evidence = {"value": hsts, "max_age": max_age}
    if not https:
        out.append(check("headers.hsts", CATEGORY, UNKNOWN, "HSTS only applies to HTTPS responses", url=final_url))
    elif hsts is None:
        out.append(check("headers.hsts", CATEGORY, FAIL, "Strict-Transport-Security is missing", "Browsers are not told to stay on HTTPS.", url=final_url, priority="P2", evidence=evidence, fix=["send Strict-Transport-Security: max-age=31536000; includeSubDomains"]))
    elif not max_age or max_age < ONE_YEAR:
        out.append(check("headers.hsts", CATEGORY, FAIL, "HSTS max-age is under one year", f"max-age is {max_age}.", url=final_url, priority="P3", evidence=evidence, fix=["raise max-age to at least 31536000"]))
    else:
        out.append(check("headers.hsts", CATEGORY, PASS, "HSTS is set for at least one year", url=final_url, evidence=evidence))

    nosniff = headers.get("x-content-type-options", "")
    if nosniff.strip().lower() == "nosniff":
        out.append(check("headers.nosniff", CATEGORY, PASS, "X-Content-Type-Options is nosniff", url=final_url))
    else:
        out.append(check("headers.nosniff", CATEGORY, FAIL, "X-Content-Type-Options: nosniff is missing", url=final_url, priority="P3", evidence={"value": nosniff or None}, fix=["send X-Content-Type-Options: nosniff"]))

    csp = headers.get("content-security-policy")
    framed = "frame-ancestors" in (csp or "").lower() or headers.get("x-frame-options")
    if framed:
        out.append(check("headers.frame_protection", CATEGORY, PASS, "Framing is restricted", url=final_url, evidence={"x_frame_options": headers.get("x-frame-options")}))
    else:
        out.append(check("headers.frame_protection", CATEGORY, FAIL, "No clickjacking protection header", "Neither X-Frame-Options nor a CSP frame-ancestors directive was sent.", url=final_url, priority="P3", fix=["send Content-Security-Policy: frame-ancestors 'self' or X-Frame-Options: SAMEORIGIN"]))

    if csp:
        out.append(check("headers.csp", CATEGORY, PASS, "Content-Security-Policy is present", url=final_url, evidence={"length": len(csp)}))
    else:
        out.append(check("headers.csp", CATEGORY, FAIL, "Content-Security-Policy is missing", "A policy limits what injected script can do. Start in report-only mode.", url=final_url, priority="P3", fix=["add a Content-Security-Policy, starting with Content-Security-Policy-Report-Only"]))

    referrer = headers.get("referrer-policy")
    if referrer and "unsafe-url" not in referrer.lower():
        out.append(check("headers.referrer_policy", CATEGORY, PASS, "Referrer-Policy is set", url=final_url, evidence={"value": referrer}))
    else:
        out.append(check("headers.referrer_policy", CATEGORY, FAIL, "Referrer-Policy is missing or unsafe-url", url=final_url, priority="P3", evidence={"value": referrer}, fix=["send Referrer-Policy: strict-origin-when-cross-origin"]))
    return out
