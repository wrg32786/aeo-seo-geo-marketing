"""Markdown report for a site audit. The action plan comes first."""
from __future__ import annotations

from collections import Counter
from typing import Any

from od_checks import LABELS, REVIEW, UNKNOWN, percent


def _text(value: Any) -> str:
    """Flatten a value that may hold fetched page text so it cannot start a heading, a link or HTML."""
    flat = " ".join(str(value if value is not None else "").split())
    return flat.replace("<", "&lt;").replace("[", "\\[").replace("]", "\\]")


def _cell(value: Any) -> str:
    return _text(value).replace("|", "\\|")


def grouped(checks: list[dict[str, Any]], status: str) -> list[dict[str, Any]]:
    """One row per check id for records with this status."""
    rows: dict[str, dict[str, Any]] = {}
    for row in checks:
        if row["status"] != status:
            continue
        item = rows.setdefault(row["id"], {"id": row["id"], "category": row["category"], "title": row["title"], "detail": row["detail"], "urls": []})
        if row["url"] and row["url"] not in item["urls"]:
            item["urls"].append(row["url"])
    return sorted(rows.values(), key=lambda item: (item["category"], item["id"]))


def render_markdown(result: dict[str, Any]) -> str:
    target = result["target"]["start_url"]
    plan = result["action_plan"]
    card = result["scorecard"]
    crawl = result["crawl"]
    lines = [f"# Site audit: {_text(target)}", "", f"{crawl['pages_audited']} page(s) audited from a {result['target']['source']} source. {len(plan)} distinct problem(s) found across {sum(row['failed'] for row in card['categories'])} failed check(s).", ""]

    lines += ["## Fix this first", ""]
    if plan:
        top = plan[0]
        lines += [f"**{_text(top['title'])}** ({top['priority']}, {LABELS[top['category']]}, check `{top['check_id']}`)", "", _text(top["detail"]) or "See the evidence below.", ""]
        lines += [f"- {_text(step)}" for step in top["fix"]] or ["- No scripted fix. Review the evidence."]
        lines += ["", "Affected: " + ", ".join(_text(url) for url in top["urls"][:5]) + (f" and {len(top['urls']) - 5} more" if len(top["urls"]) > 5 else ""), ""]
    else:
        lines += ["No deterministic check failed. That is not proof of indexing, ranking or citation.", ""]

    lines += ["## Action plan", "", "Ordered by priority, then category weight, then pages affected.", "", "| # | Priority | Area | Problem | Pages | Check |", "|---|---|---|---|---|---|"]
    for item in plan:
        lines.append(f"| {item['rank']} | {item['priority']} | {LABELS[item['category']]} | {_cell(item['title'])} | {item['affected_count']} | `{item['check_id']}` |")
    if not plan:
        lines.append("| | | | No failed checks | | |")
    lines.append("")
    for item in plan:
        lines += [f"### {item['rank']}. {_text(item['title'])}", "", f"- Priority: {item['priority']}", f"- Check: `{item['check_id']}` ({LABELS[item['category']]})", f"- Why: {_text(item['detail']) or 'see evidence in site-audit.json'}", "- Fix:"]
        lines += [f"  - {_text(step)}" for step in item["fix"]] or ["  - review the evidence and decide"]
        lines += ["- Affected:"] + [f"  - {_text(url)}" for url in item["urls"][:10]]
        if len(item["urls"]) > 10:
            lines.append(f"  - and {len(item['urls']) - 10} more (full list in site-audit.json)")
        lines.append("")

    lines += ["## Check pass rates", "", card["meaning"] + " Method and weights: `references/scoring.md`.", "", "| Area | Weight | Passed | Failed | Review | Not measured | Pass rate |", "|---|---|---|---|---|---|---|"]
    for row in card["categories"]:
        lines.append(f"| {row['label']} | {row['weight']} | {row['passed']} | {row['failed']} | {row['review']} | {row['unknown']} | {percent(row['pass_rate'])} |")
    weighted = card["weighted_pass_rate"]
    rate = "not measured" if weighted["rate"] is None else f"{weighted['rate'] * 100:.0f}%"
    lines += ["", f"Weighted pass rate: **{rate}** over {weighted['weight_measured']} of {weighted['weight_total']} weight points."]
    if weighted["categories_not_measured"]:
        lines.append("Left out because nothing was measured: " + ", ".join(LABELS[cid] for cid in weighted["categories_not_measured"]) + ".")
    p0 = sum(item["priority"] == "P0" for item in plan)
    lines += [f"**{p0} P0 problem(s) are open, so this percentage is not a health signal.**" if p0 else "Read it next to the action plan, never instead of it.", ""]

    review = grouped(result["checks"], REVIEW)
    if review:
        lines += ["## Needs a human decision", "", "| Check | What | Pages |", "|---|---|---|"]
        lines += [f"| `{item['id']}` | {_cell(item['title'])}: {_cell(item['detail'])} | {max(1, len(item['urls']))} |" for item in review]
        lines.append("")
    unknown = grouped(result["checks"], UNKNOWN)
    if unknown:
        lines += ["## Not measured", "", "These stay unknown. They are not counted as passes or failures.", ""]
        lines += [f"- `{item['id']}`: {_text(item['title'])} ({max(1, len(item['urls']))})" for item in unknown]
        lines.append("")

    lines += ["## AI crawler policy", "", f"From {_text(result['robots']['url'])} (HTTP {result['robots']['status']}).", "", "| Crawler | Operator | Used for | Allowed |", "|---|---|---|---|"]
    names = {"search": "classic search", "ai_search": "AI search and citation", "user_fetch": "user-requested fetch", "training": "model training"}
    for row in result["robots"]["policy"]:
        state = "unknown" if row["allowed"] is None else "yes" if row["allowed"] else "no"
        lines.append(f"| {row['crawler']} | {row['operator']} | {names[row['role']]} | {state} |")
    lines += ["", "Blocking a training crawler is your choice and does not affect AI search citation.", ""]
    llms = result["llms"]
    lines += ["llms.txt: " + (f"present, {llms.get('link_count', 0)} link(s), {'valid' if llms.get('valid') else 'has problems'}." if llms["present"] else "not present. It is optional and Google Search does not use it."), ""]

    if result.get("performance"):
        perf = result["performance"]
        lines += ["## Performance", "", f"PageSpeed Insights, {perf['strategy']}, field scope: {perf['field_scope'] or 'no field data'}.", ""]
        lines += [f"- {key}: p75 {value['p75']} ({value['scope']})" for key, value in perf["field"].items()]
        lines += [f"- lab {key}: {value}" for key, value in perf["lab"].items()] + ["", perf["lab_note"], ""]

    codes = Counter(code for page in result["pages"] for code in page["finding_codes"])
    lines += ["## Pages audited", "", "| URL | Status | Title | Findings |", "|---|---|---|---|"]
    for page in result["pages"]:
        lines.append(f"| {_cell(page['url'])} | {page['status'] or 'fetch failed'} | {_cell(page.get('title'))} | {len(page['finding_codes'])} |")
    if codes:
        lines += ["", "Most common page findings: " + ", ".join(f"`{code}` x{count}" for code, count in codes.most_common(8)) + "."]
    lines += ["", "## Limitations", "", *[f"- {item}" for item in result["limitations"]], "", "## Deliberately not done", "", "- No opaque readiness score. The pass rates above are counts of named checks.", "- No claim that passing these checks leads to indexing, ranking, citation or traffic.", "- No content was generated, changed or published.", "- No failure for a missing `llms.txt`.", ""]
    return "\n".join(lines)
