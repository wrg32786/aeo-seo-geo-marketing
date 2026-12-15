"""Self-contained HTML report for a site audit.

One file, inline CSS, no scripts, no external requests. Every value that came
from a fetched page is escaped before it is written, because page content is
untrusted.
"""
from __future__ import annotations

import html
import json
from typing import Any

from od_checks import LABELS, REVIEW, UNKNOWN, percent
from od_report import grouped

CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#111827;--muted:#6b7280;--line:#e5e7eb;--card:#f9fafb;--p0:#b91c1c;--p1:#c2410c;--p2:#a16207;--p3:#4b5563;--ok:#15803d}
@media (prefers-color-scheme:dark){:root{--bg:#0b0f19;--fg:#e5e7eb;--muted:#9ca3af;--line:#1f2937;--card:#111827;--p0:#f87171;--p1:#fb923c;--p2:#facc15;--p3:#9ca3af;--ok:#4ade80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:980px;margin:0 auto;padding:32px 20px 64px}h1{font-size:1.6rem;margin:0 0 4px;overflow-wrap:anywhere}h2{font-size:1.2rem;margin:40px 0 12px;padding-top:16px;border-top:1px solid var(--line)}
p.sub{color:var(--muted);margin:0 0 24px}.first{border:2px solid var(--p0);border-radius:10px;padding:18px 20px;background:var(--card)}.first h2{border:0;margin:0 0 6px;padding:0}
.first.clean{border-color:var(--ok)}table{width:100%;border-collapse:collapse;font-size:.92rem}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
th{color:var(--muted);font-weight:600}.wrap{overflow-x:auto}.tag{display:inline-block;padding:1px 8px;border-radius:999px;font-size:.78rem;font-weight:700;border:1px solid currentColor}
.P0{color:var(--p0)}.P1{color:var(--p1)}.P2{color:var(--p2)}.P3{color:var(--p3)}code{font:.85em ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--card);padding:1px 5px;border-radius:4px}
details{border:1px solid var(--line);border-radius:8px;margin:8px 0;padding:10px 14px;background:var(--card)}summary{cursor:pointer;font-weight:600}pre{overflow-x:auto;font-size:.8rem;margin:8px 0 0}
.bar{height:8px;border-radius:4px;background:var(--line);min-width:90px}.bar i{display:block;height:8px;border-radius:4px;background:var(--ok)}.muted{color:var(--muted)}ul{margin:6px 0;padding-left:20px}
"""


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _plan_item(item: dict[str, Any]) -> str:
    fixes = "".join(f"<li>{_e(step)}</li>" for step in item["fix"]) or "<li>Review the evidence and decide.</li>"
    urls = "".join(f"<li>{_e(url)}</li>" for url in item["urls"][:10])
    more = f"<li class=\"muted\">and {len(item['urls']) - 10} more in site-audit.json</li>" if len(item["urls"]) > 10 else ""
    evidence = _e(json.dumps(item["evidence"], indent=2, ensure_ascii=False)[:2000])
    return (f"<details><summary><span class=\"tag {_e(item['priority'])}\">{_e(item['priority'])}</span> {item['rank']}. {_e(item['title'])} "
            f"<span class=\"muted\">({item['affected_count']} page(s), {_e(LABELS[item['category']])})</span></summary>"
            f"<p>{_e(item['detail'])}</p><p><strong>Fix</strong></p><ul>{fixes}</ul><p><strong>Affected</strong></p><ul>{urls}{more}</ul>"
            f"<p class=\"muted\">Check <code>{_e(item['check_id'])}</code>. Evidence from the first affected page:</p><pre>{evidence}</pre></details>")


def render_html(result: dict[str, Any]) -> str:
    target = result["target"]["start_url"]
    plan, card, crawl = result["action_plan"], result["scorecard"], result["crawl"]
    parts = ["<!doctype html>", '<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">', '<meta name="robots" content="noindex">', f"<title>Site audit: {_e(target)}</title><style>{CSS}</style></head><body><main>"]
    parts.append(f"<h1>Site audit: {_e(target)}</h1><p class=\"sub\">{crawl['pages_audited']} page(s) audited, {len(plan)} distinct problem(s). Source: {_e(result['target']['source'])}.</p>")
    if plan:
        top = plan[0]
        fixes = "".join(f"<li>{_e(step)}</li>" for step in top["fix"])
        parts.append(f"<section class=\"first\"><h2>Fix this first</h2><p><span class=\"tag {_e(top['priority'])}\">{_e(top['priority'])}</span> <strong>{_e(top['title'])}</strong></p><p>{_e(top['detail'])}</p><ul>{fixes}</ul><p class=\"muted\">{top['affected_count']} page(s) affected. Check <code>{_e(top['check_id'])}</code>.</p></section>")
    else:
        parts.append("<section class=\"first clean\"><h2>No deterministic check failed</h2><p>That is not proof of indexing, ranking or citation.</p></section>")

    parts.append("<h2>Action plan</h2><p class=\"muted\">Ordered by priority, then category weight, then pages affected. Open a row for the fix and the evidence.</p>")
    parts += [_plan_item(item) for item in plan] or ["<p>Nothing to fix from these checks.</p>"]

    parts.append(f"<h2>Check pass rates</h2><p class=\"muted\">{_e(card['meaning'])} Method and weights are in <code>references/scoring.md</code>.</p><div class=\"wrap\"><table><tr><th>Area</th><th>Weight</th><th>Passed</th><th>Failed</th><th>Review</th><th>Not measured</th><th>Pass rate</th><th></th></tr>")
    for row in card["categories"]:
        rate = row["pass_rate"]["rate"]
        bar = f"<div class=\"bar\"><i style=\"width:{rate * 100:.0f}%\"></i></div>" if rate is not None else ""
        parts.append(f"<tr><td>{_e(row['label'])}</td><td>{row['weight']}</td><td>{row['passed']}</td><td>{row['failed']}</td><td>{row['review']}</td><td>{row['unknown']}</td><td>{_e(percent(row['pass_rate']))}</td><td>{bar}</td></tr>")
    weighted = card["weighted_pass_rate"]
    rate_text = "not measured" if weighted["rate"] is None else f"{weighted['rate'] * 100:.0f}%"
    left_out = ", ".join(LABELS[cid] for cid in weighted["categories_not_measured"])
    parts.append(f"</table></div><p>Weighted pass rate: <strong>{rate_text}</strong> over {weighted['weight_measured']} of {weighted['weight_total']} weight points." + (f" Not measured, so left out: {_e(left_out)}." if left_out else "") + (f" <strong>{sum(item['priority'] == 'P0' for item in plan)} P0 problem(s) are open, so this percentage is not a health signal.</strong>" if any(item["priority"] == "P0" for item in plan) else " Read it next to the action plan, never instead of it.") + "</p>")

    for title, status, note in (("Needs a human decision", REVIEW, "A person has to judge these. They are not counted as passes or failures."), ("Not measured", UNKNOWN, "These stay unknown. They are not counted as passes or failures.")):
        rows = grouped(result["checks"], status)
        if rows:
            parts.append(f"<h2>{title}</h2><p class=\"muted\">{note}</p><div class=\"wrap\"><table><tr><th>Check</th><th>What</th><th>Pages</th></tr>")
            parts += [f"<tr><td><code>{_e(item['id'])}</code></td><td>{_e(item['title'])}<br><span class=\"muted\">{_e(item['detail'])}</span></td><td>{max(1, len(item['urls']))}</td></tr>" for item in rows]
            parts.append("</table></div>")

    names = {"search": "classic search", "ai_search": "AI search and citation", "user_fetch": "user-requested fetch", "training": "model training"}
    parts.append(f"<h2>AI crawler policy</h2><p class=\"muted\">From {_e(result['robots']['url'])} (HTTP {_e(result['robots']['status'])}). Blocking a training crawler is your choice and does not affect AI search citation.</p><div class=\"wrap\"><table><tr><th>Crawler</th><th>Operator</th><th>Used for</th><th>Allowed</th></tr>")
    for row in result["robots"]["policy"]:
        state = "unknown" if row["allowed"] is None else "yes" if row["allowed"] else "no"
        parts.append(f"<tr><td>{_e(row['crawler'])}</td><td>{_e(row['operator'])}</td><td>{names[row['role']]}</td><td>{state}</td></tr>")
    llms = result["llms"]
    parts.append("</table></div><p>llms.txt: " + (f"present, {llms.get('link_count', 0)} link(s)." if llms["present"] else "not present. It is optional and Google Search does not use it.") + "</p>")

    if result.get("performance"):
        perf = result["performance"]
        rows = "".join(f"<tr><td>{_e(key)}</td><td>{_e(value['p75'])}</td><td>{_e(value['scope'])} field data</td></tr>" for key, value in perf["field"].items())
        rows += "".join(f"<tr><td>lab {_e(key)}</td><td>{_e(value)}</td><td>one simulated load, not used for checks</td></tr>" for key, value in perf["lab"].items())
        parts.append(f"<h2>Performance</h2><p class=\"muted\">PageSpeed Insights, {_e(perf['strategy'])}.</p><div class=\"wrap\"><table><tr><th>Metric</th><th>Value</th><th>Source</th></tr>{rows}</table></div>")

    parts.append("<h2>Pages audited</h2><div class=\"wrap\"><table><tr><th>URL</th><th>Status</th><th>Title</th><th>Findings</th></tr>")
    parts += [f"<tr><td>{_e(page['url'])}</td><td>{_e(page['status'] or 'fetch failed')}</td><td>{_e(page.get('title'))}</td><td>{len(page['finding_codes'])}</td></tr>" for page in result["pages"]]
    parts.append("</table></div><h2>Limitations</h2><ul>" + "".join(f"<li>{_e(item)}</li>" for item in result["limitations"]) + "</ul>")
    parts.append("<h2>Deliberately not done</h2><ul><li>No opaque readiness score. The pass rates are counts of named checks.</li><li>No claim that passing these checks leads to indexing, ranking, citation or traffic.</li><li>No content was generated, changed or published.</li><li>No failure for a missing llms.txt.</li></ul>")
    parts.append("</main></body></html>")
    return "\n".join(parts) + "\n"
