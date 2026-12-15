"""JSON-LD validation against the visible page, and a fill-in generator.

Validation checks structure, required properties, dates, leftover template
placeholders, URLs on the wrong host, and whether FAQ questions are visible.
Generation fills a template in templates/jsonld/ from values you pass in and
refuses to emit a field you did not supply: no invented prices, ratings,
dates or names. That gate follows the verified-facts rule in the seo-schema
skill of AgriciDaniel/claude-seo (MIT License).
"""
from __future__ import annotations

import copy
import json
import re
import urllib.parse
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

from od_audit import PageParser, iter_json_nodes, norm, parse_json_ld
from od_checks import FAIL, PASS, REVIEW, check
from od_source import bare_host

TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates" / "jsonld"
CATEGORY = "structured_data"
# Template text: a value that is one {placeholder}, a URL with a {token} in it, or example.com.
# {search_term_string} is the one brace token that belongs in real markup.
PLACEHOLDER_RE = re.compile(r"^\s*\{[^{}]*\}\s*$|^https?://\S*\{(?!search_term_string\})[^{}]*\}|\bexample\.com\b")
ARTICLE_TYPES = {"Article", "BlogPosting", "NewsArticle", "TechArticle"}
# type -> properties a consumer needs before the node is usable.
REQUIRED: dict[str, tuple[str, ...]] = {
    "Article": ("headline",), "BlogPosting": ("headline",), "NewsArticle": ("headline",), "TechArticle": ("headline",),
    "Product": ("name",), "Offer": ("price", "priceCurrency"),
    "BreadcrumbList": ("itemListElement",), "Organization": ("name", "url"), "Person": ("name",),
    "WebSite": ("name", "url"), "FAQPage": ("mainEntity",), "Question": ("name", "acceptedAnswer"),
    "Event": ("name", "startDate", "location"), "LocalBusiness": ("name", "address"),
    "VideoObject": ("name", "thumbnailUrl", "uploadDate"), "Course": ("name", "description", "provider"),
    "SoftwareApplication": ("name",), "AggregateRating": ("ratingValue",),
}
RECOMMENDED: dict[str, tuple[str, ...]] = {
    "Article": ("author", "datePublished", "image"), "BlogPosting": ("author", "datePublished", "image"),
    "Product": ("offers", "image", "description"), "Organization": ("logo", "sameAs"),
    "LocalBusiness": ("telephone", "openingHoursSpecification"), "Event": ("endDate", "offers"),
    "VideoObject": ("description", "duration"), "SoftwareApplication": ("offers", "applicationCategory"),
}
NO_RICH_RESULT = {"HowTo": "Google removed HowTo rich results in 2023.", "FAQPage": "Google stopped showing FAQ rich results on May 7, 2026."}
ENTITY_TYPES = {"Organization", "Person", "WebSite", "LocalBusiness"}


def _types(node: dict[str, Any]) -> list[str]:
    value = node.get("@type", [])
    return [value] if isinstance(value, str) else [str(item) for item in value] if isinstance(value, list) else []


def _strings(value: Any, path: str = "") -> Iterable[tuple[str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _strings(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _strings(child, f"{path}.{index}")
    elif isinstance(value, str):
        yield path, value


def _parse_date(value: str) -> date | None:
    short = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", value)  # ISO 8601 also allows a year or a year and month
    try:
        if short:
            return date(int(short.group(1)), int(short.group(2) or 1), 1)
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date() if "T" in value else date.fromisoformat(value)
    except ValueError:
        return None


def schema_checks(html_text: str, url: str, *, old_hosts: list[str] | None = None, is_home: bool = False, today: date | None = None) -> list[dict[str, Any]]:
    parser = PageParser(); parser.feed(html_text); parser.close()
    docs, errors = parse_json_ld(parser.jsonld)
    visible = norm(" ".join(parser.visible)).casefold()
    nodes = [node for node in iter_json_nodes(docs) if _types(node)]
    all_types = sorted({kind for node in nodes for kind in _types(node)})
    out: list[dict[str, Any]] = []
    if is_home:
        if ENTITY_TYPES & set(all_types):
            out.append(check("schema.home_entity", CATEGORY, PASS, "Home page names its entity in JSON-LD", url=url, evidence={"types": all_types}))
        else:
            out.append(check("schema.home_entity", CATEGORY, FAIL, "Home page has no Organization, Person or WebSite JSON-LD", "Nothing in the markup says who publishes the site.", url=url, priority="P2", evidence={"types": all_types}, fix=["add Organization (or Person) and WebSite JSON-LD from templates/jsonld/, with values that match the visible page"]))
    if not docs:
        return out

    tops = [doc for doc in docs if isinstance(doc, dict)] + [item for doc in docs if isinstance(doc, list) for item in doc if isinstance(item, dict)]
    no_context = [(_types(doc) or ["?"])[0] for doc in tops if "schema.org" not in str(doc.get("@context", ""))]
    if no_context:
        out.append(check("schema.context", CATEGORY, FAIL, "JSON-LD block has no schema.org @context", "Without @context the types mean nothing to a parser.", url=url, priority="P2", evidence={"blocks": no_context}, fix=['add "@context": "https://schema.org" to the top of each block']))
    else:
        out.append(check("schema.context", CATEGORY, PASS, "Every JSON-LD block declares schema.org", url=url))

    left = [{"path": path, "value": value[:80]} for path, value in _strings(docs) if PLACEHOLDER_RE.search(value)]
    if left:
        out.append(check("schema.placeholders", CATEGORY, FAIL, "Template placeholders were published", f"{len(left)} value(s) still hold template text such as {{name}} or example.com.", url=url, priority="P1", evidence={"examples": left[:5]}, fix=["replace each placeholder with the real value shown on the page, or delete the property"]))
    else:
        out.append(check("schema.placeholders", CATEGORY, PASS, "No template placeholders in JSON-LD", url=url))

    gaps, wishes = [], []
    for node in nodes:
        if list(node) == ["@type"] or set(node) <= {"@type", "@id"}:
            continue  # a reference to a node defined elsewhere
        for kind in _types(node):
            need = [prop for prop in REQUIRED.get(kind, ()) if node.get(prop) in (None, "", [], {})]
            if kind == "Offer" and "priceSpecification" in node:
                need = [prop for prop in need if prop != "price"]
            if need:
                gaps.append({"type": kind, "missing": need})
            want = [prop for prop in RECOMMENDED.get(kind, ()) if node.get(prop) in (None, "", [], {})]
            if want:
                wishes.append({"type": kind, "missing": want})
    if gaps:
        out.append(check("schema.required_properties", CATEGORY, FAIL, "JSON-LD nodes lack required properties", "; ".join(f"{gap['type']} needs {', '.join(gap['missing'])}" for gap in gaps[:6]) + ".", url=url, priority="P2", evidence={"gaps": gaps[:10]}, fix=["add each missing property from a fact shown on the page, or remove the node"]))
    else:
        out.append(check("schema.required_properties", CATEGORY, PASS, "Known types carry their required properties", url=url, evidence={"types": all_types}))
    if wishes:
        out.append(check("schema.recommended_properties", CATEGORY, REVIEW, "Some recommended properties are absent", "; ".join(f"{wish['type']}: {', '.join(wish['missing'])}" for wish in wishes[:6]) + ". Add them only where the page shows the fact.", url=url, priority="P3", evidence={"gaps": wishes[:10]}))

    today = today or date.today()
    bad_dates = []
    for node in nodes:
        published, modified = node.get("datePublished"), node.get("dateModified")
        for field, value in (("datePublished", published), ("dateModified", modified)):
            if isinstance(value, str) and not PLACEHOLDER_RE.search(value):
                parsed = _parse_date(value)
                if parsed is None:
                    bad_dates.append({"field": field, "value": value, "problem": "not ISO 8601"})
                elif parsed > today + timedelta(days=1):
                    bad_dates.append({"field": field, "value": value, "problem": "in the future"})
        if isinstance(published, str) and isinstance(modified, str) and (_parse_date(published) and _parse_date(modified)) and _parse_date(modified) < _parse_date(published):
            bad_dates.append({"field": "dateModified", "value": modified, "problem": "earlier than datePublished"})
    has_dates = any(isinstance(node.get(field), str) for node in nodes for field in ("datePublished", "dateModified"))
    if bad_dates:
        out.append(check("schema.dates", CATEGORY, FAIL, "JSON-LD dates are invalid", "; ".join(f"{row['field']} {row['value']} is {row['problem']}" for row in bad_dates[:4]) + ".", url=url, priority="P2", evidence={"dates": bad_dates[:10]}, fix=["use real ISO 8601 dates that match the visible page"]))
    elif has_dates:
        out.append(check("schema.dates", CATEGORY, PASS, "JSON-LD dates are valid ISO 8601", url=url))

    old = {bare_host(host) for host in old_hosts or []}
    foreign = []
    # The entity a page describes is a top-level node. A nested author or publisher may
    # rightly live elsewhere, so only top-level url and @id values are compared.
    top_nodes = tops + [item for doc in tops for item in (doc.get("@graph") if isinstance(doc.get("@graph"), list) else []) if isinstance(item, dict)]
    candidates = [(node, field) for node in top_nodes if (ENTITY_TYPES | ARTICLE_TYPES) & set(_types(node)) for field in ("url", "@id", "mainEntityOfPage")]
    candidates += [(node, "item") for node in nodes if "ListItem" in _types(node)]
    for node, field in candidates:
        value = node.get(field)
        if isinstance(value, str) and value.startswith("http") and not PLACEHOLDER_RE.search(value) and bare_host(value) != bare_host(url):
            foreign.append({"type": _types(node)[0], "field": field, "value": value})
    for path, value in _strings(docs):
        if old and value.startswith("http") and bare_host(value) in old and not any(row["value"] == value for row in foreign):
            foreign.append({"type": "any", "field": path, "value": value})
    if foreign:
        on_old = any(bare_host(row["value"]) in old for row in foreign)
        out.append(check("schema.url_host", "hosts", FAIL, "JSON-LD URLs point at another host", f"{len(foreign)} url or @id value(s) are not on {bare_host(url)}. The markup tells parsers the entity lives somewhere else.", url=url, priority="P0" if on_old else "P1", evidence={"examples": foreign[:5]}, fix=["rewrite url, @id, mainEntityOfPage and breadcrumb items to the canonical host"]))
    else:
        out.append(check("schema.url_host", "hosts", PASS, "JSON-LD url and @id values are on the page host", url=url))

    questions = [str(node.get("name", "")) for node in nodes if "Question" in _types(node) and node.get("name")]
    if questions:
        hidden = [question for question in questions if norm(question).casefold() not in visible]
        if hidden:
            out.append(check("schema.faq_visible", CATEGORY, FAIL, "FAQ markup has questions the page does not show", f"{len(hidden)} of {len(questions)} question(s) in FAQPage JSON-LD are not in the visible text.", url=url, priority="P1", evidence={"examples": hidden[:5]}, fix=["show every marked-up question and answer on the page, or remove it from the markup"]))
        else:
            out.append(check("schema.faq_visible", CATEGORY, PASS, "Every FAQ question in the markup is visible", url=url, evidence={"questions": len(questions)}))

    notes = {kind: NO_RICH_RESULT[kind] for kind in all_types if kind in NO_RICH_RESULT}
    if notes:
        out.append(check("schema.no_rich_result", CATEGORY, REVIEW, "Markup that no longer earns a Google rich result", " ".join(f"{kind}: {note}" for kind, note in notes.items()) + " The markup is still valid; keep it only as an accurate description of visible content.", url=url, priority="P3", evidence={"types": sorted(notes)}))
    if errors:
        out.append(check("schema.parse_errors", CATEGORY, REVIEW, "Some JSON-LD blocks did not parse and were skipped here", "The auditor reports them as schema.invalid_jsonld.", url=url, priority="P1", evidence={"errors": errors}))
    return out


# ---------------------------------------------------------------- generator

def template_names() -> list[str]:
    return sorted(path.stem for path in TEMPLATE_DIR.glob("*.json"))


def _set(doc: Any, dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    node = doc
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        key: Any = int(part) if isinstance(node, list) else part
        try:
            if last:
                node[key] = value
            else:
                node = node[key]
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            if last and isinstance(node, dict):
                node[key] = value
                return
            raise ValueError(f"template has no field {dotted!r}") from exc


def _supplied(doc: Any, given: set[str], origin: str | None) -> Any:
    """Keep only what the caller supplied: fields they set, the types around them, and,
    at the top level, a URL that is exactly their site root. Everything else in a
    template is an example, even when it is not written as a {placeholder}."""

    def walk(value: Any, path: str, top: bool) -> Any:
        if isinstance(value, dict):
            kept = {}
            for key, child in value.items():
                here = f"{path}.{key}" if path else key
                if here in given:
                    kept[key] = child
                elif isinstance(child, (dict, list)):
                    inner = walk(child, here, False)
                    if inner is not None:
                        kept[key] = inner
                elif top and origin and isinstance(child, str) and re.fullmatch(re.escape(origin) + r"/(#[\w-]+)?", child):
                    kept[key] = child
            if not kept and not top:
                return None
            structure = {key: value[key] for key in ("@context", "@type", "position") if key in value and key not in kept}
            return {**{key: structure[key] for key in ("@context", "@type") if key in structure}, **kept, **({"position": structure["position"]} if "position" in structure else {})}
        if isinstance(value, list):
            items = [inner for index, child in enumerate(value) if (inner := (child if f"{path}.{index}" in given else walk(child, f"{path}.{index}", False) if isinstance(child, (dict, list)) else None)) is not None]
            return items or None
        return None

    return walk(doc, "", True)


def _leaves(value: Any, path: str = "") -> Iterable[str]:
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _leaves(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _leaves(child, f"{path}.{index}")
    else:
        yield path


def generate(kind: str, values: dict[str, Any], *, site: str | None = None, drop_unfilled: bool = False) -> tuple[Any, list[str]]:
    """Fill templates/jsonld/<kind>.json. Returns (document, paths the caller has not supplied)."""
    path = TEMPLATE_DIR / f"{kind.lower()}.json"
    if not path.is_file():
        raise ValueError(f"unknown template {kind!r}; choose from: {', '.join(template_names())}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    origin = None
    if site:
        parsed = urllib.parse.urlsplit(site)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("--site must be an http(s) URL")
        origin = f"{parsed.scheme}://{parsed.netloc}"

        def swap(value: Any) -> Any:
            if isinstance(value, dict):
                return {key: swap(child) for key, child in value.items()}
            if isinstance(value, list):
                return [swap(child) for child in value]
            return value.replace("https://example.com", origin) if isinstance(value, str) else value

        doc = swap(doc)
    for dotted, value in values.items():
        _set(doc, dotted, value)
    kept = _supplied(copy.deepcopy(doc), set(values), origin) or {}
    if drop_unfilled:
        return kept, []
    have = set(_leaves(kept))
    unfilled = [leaf for leaf in _leaves(doc) if leaf not in have and leaf.rsplit(".", 1)[-1] not in {"@type", "@context", "position"} and not any(leaf.startswith(given + ".") for given in values)]
    return doc, unfilled


def render(doc: Any, *, html: bool = False) -> str:
    text = json.dumps(doc, indent=2, ensure_ascii=False)
    if html:  # "</" inside a script element would end it early
        return '<script type="application/ld+json">\n' + text.replace("</", "<\\/") + "\n</script>\n"
    return text + "\n"
