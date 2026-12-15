"""Extra per-page checks that the single-page auditor does not make.

Covers social preview tags, og:url, og:image and call-to-action links that
point at another host (the leftovers of a domain move), snippet controls,
image markup, and a few on-page signals. Everything is read from the initial
HTML. Nothing is fetched here.
"""
from __future__ import annotations

import re
import urllib.parse
from html.parser import HTMLParser
from typing import Any

from od_audit import PageParser, meta_values, norm
from od_checks import FAIL, PASS, REVIEW, UNKNOWN, check
from od_source import bare_host

CTA_RE = re.compile(r"(?i)\b(subscribe|sign\s?up|join|get started|start (?:now|free|here)|try (?:it|now|free)|buy|order|book (?:a|now)|enrol+|register|download|get (?:the|your|access)|checkout)\b")
GENERIC_ALT_RE = re.compile(r"(?i)^(image|photo|picture|img|graphic|logo|icon|banner|untitled|\S+\.(?:png|jpe?g|gif|webp|avif|svg))$")
LEGACY_FORMAT_RE = re.compile(r"(?i)\.(?:jpe?g|png|gif|bmp)(?:$|\?)")
TRUST_RE = re.compile(r"(?i)\b(about|contact|privacy)\b")


class _ImageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.images: list[dict[str, Any]] = []
        self.subresources: list[str] = []
        self._picture = 0

    def handle_starttag(self, tag: str, rows: list[tuple[str, str | None]]) -> None:
        attrs = {key.lower(): (value or "") for key, value in rows}
        if tag == "picture":
            self._picture += 1
        elif tag == "img":
            self.images.append({"src": attrs.get("src", "").strip(), "alt": attrs["alt"].strip() if "alt" in attrs else None, "sized": bool(attrs.get("width") and attrs.get("height")) or "aspect-ratio" in attrs.get("style", ""), "lazy": attrs.get("loading", "").lower() == "lazy", "responsive": bool(attrs.get("srcset")) or self._picture > 0})
        if tag in {"img", "script", "iframe", "source", "video", "audio"} and attrs.get("src"):
            self.subresources.append(attrs["src"].strip())
        if tag == "link" and "stylesheet" in attrs.get("rel", "").lower() and attrs.get("href"):
            self.subresources.append(attrs["href"].strip())

    def handle_endtag(self, tag: str) -> None:
        if tag == "picture" and self._picture:
            self._picture -= 1


def related(left: str, right: str) -> bool:
    """Same host, or one is a subdomain of the other. www is ignored."""
    a, b = bare_host(left), bare_host(right)
    return bool(a and b) and (a == b or a.endswith("." + b) or b.endswith("." + a))


def page_checks(html_text: str, url: str, *, old_hosts: list[str] | None = None, is_home: bool = False) -> list[dict[str, Any]]:
    parser = PageParser(); parser.feed(html_text); parser.close()
    extra = _ImageParser(); extra.feed(html_text); extra.close()
    old = {bare_host(host) for host in old_hosts or []}
    out: list[dict[str, Any]] = []

    def absolute(value: str) -> str:
        try:
            return urllib.parse.urljoin(url, value)
        except ValueError:  # a malformed href is not a link to anywhere
            return ""

    # Social preview tags.
    og = {key: (meta_values(parser, f"og:{key}") or [None])[0] for key in ("title", "description", "image", "url")}
    missing = [f"og:{key}" for key, value in og.items() if not value]
    if missing:
        out.append(check("social.og_tags", "on_page", FAIL, "Open Graph tags are incomplete", "Missing " + ", ".join(missing) + ". Link previews in chat apps and social feeds fall back to guesses.", url=url, priority="P3", evidence={"missing": missing}, fix=["add og:title, og:description, og:image and og:url to the page head"]))
    else:
        out.append(check("social.og_tags", "on_page", PASS, "Open Graph title, description, image and URL are present", url=url))
    if og["url"]:
        if bare_host(absolute(og["url"])) == bare_host(url):
            out.append(check("social.og_url_host", "hosts", PASS, "og:url is on the page host", url=url, evidence={"og_url": og["url"]}))
        else:
            out.append(check("social.og_url_host", "hosts", FAIL, "og:url points at another host", f"og:url is {og['url']} but the page is on {bare_host(url)}. Shares and previews credit the other host.", url=url, priority="P0" if bare_host(og["url"]) in old else "P1", evidence={"og_url": og["url"], "page_host": bare_host(url)}, fix=["set og:url to this page's canonical URL"]))
    else:
        out.append(check("social.og_url_host", "hosts", UNKNOWN, "No og:url to compare", url=url))
    if og["image"]:
        image_url = absolute(og["image"])
        if not re.match(r"(?i)^https?://", og["image"]):
            out.append(check("social.og_image_host", "hosts", FAIL, "og:image is not an absolute URL", f"og:image is {og['image']}. Preview scrapers need a full https URL.", url=url, priority="P2", evidence={"og_image": og["image"]}, fix=["write og:image as a full https URL"]))
        elif bare_host(image_url) in old:
            out.append(check("social.og_image_host", "hosts", FAIL, "og:image is served from an old host", f"og:image is {og['image']}. The preview image breaks when the old host goes away.", url=url, priority="P1", evidence={"og_image": og["image"]}, fix=["host the image on the canonical host and update og:image"]))
        elif related(image_url, url):
            out.append(check("social.og_image_host", "hosts", PASS, "og:image is on the site's own host", url=url, evidence={"og_image": og["image"]}))
        else:
            out.append(check("social.og_image_host", "hosts", REVIEW, "og:image is on another host", f"og:image is {og['image']}. Fine for a CDN you control; a problem if it is a host you left.", url=url, priority="P3", evidence={"og_image": og["image"]}))
    else:
        out.append(check("social.og_image_host", "hosts", UNKNOWN, "No og:image to compare", url=url))

    # Links that still point at a host you left, and CTAs that leave the site.
    http_links = [row for row in parser.links if absolute(row["href"]).lower().startswith(("http://", "https://"))]
    if old:
        stale = [{"href": row["href"], "text": row["text"]} for row in http_links if bare_host(absolute(row["href"])) in old]
        if stale:
            out.append(check("links.old_host", "hosts", FAIL, "Links point at an old host", f"{len(stale)} link(s) on this page still go to a host you are moving away from.", url=url, priority="P1", evidence={"count": len(stale), "examples": stale[:5]}, fix=["rewrite the links to the canonical host"]))
        else:
            out.append(check("links.old_host", "hosts", PASS, "No link points at an old host", url=url))
    ctas = [row for row in http_links if CTA_RE.search(row["text"] or row["aria_label"])]
    away = [{"href": row["href"], "text": row["text"] or row["aria_label"]} for row in ctas if not related(absolute(row["href"]), url)]
    if ctas and away:
        on_old = any(bare_host(absolute(row["href"])) in old for row in away)
        out.append(check("links.cta_cross_host", "hosts", FAIL if on_old else REVIEW, "Call-to-action links leave the site", f"{len(away)} of {len(ctas)} call-to-action link(s) go to another host. Expected for a checkout or newsletter provider; a bug if it is your old domain.", url=url, priority="P1" if on_old else "P3", evidence={"examples": away[:5]}, fix=["point each call to action at the canonical host"] if on_old else []))
    elif ctas:
        out.append(check("links.cta_cross_host", "hosts", PASS, "Call-to-action links stay on the site", url=url, evidence={"cta_count": len(ctas)}))

    # Mixed content.
    if url.startswith("https://"):
        insecure = [src for src in extra.subresources if src.lower().startswith("http://")]
        if insecure:
            out.append(check("transport.mixed_content", "security", FAIL, "HTTPS page loads http resources", f"{len(insecure)} image, script, frame or stylesheet URL(s) use http. Browsers block or warn on these.", url=url, priority="P2", evidence={"examples": insecure[:5]}, fix=["load every resource over https"]))
        else:
            out.append(check("transport.mixed_content", "security", PASS, "No http resources on the page", url=url))

    # Snippet controls. A page that forbids snippets cannot appear in AI Overviews.
    directives = " ".join(meta_values(parser, "robots") + meta_values(parser, "googlebot")).lower()
    if "nosnippet" in directives or re.search(r"max-snippet\s*:\s*0\b", directives):
        out.append(check("ai.snippet_blocked", "ai_access", FAIL, "Snippets are switched off", "The robots meta tag has nosnippet or max-snippet:0. Google needs snippet eligibility to use a page in AI Overviews and AI Mode.", url=url, priority="P1", evidence={"directives": directives}, fix=["remove nosnippet and max-snippet:0 unless hiding the text is intended"]))
    else:
        out.append(check("ai.snippet_blocked", "ai_access", PASS, "Snippets are allowed", url=url))

    # Title and description length. Display guidance only, so a human decides.
    title = norm(" ".join(parser.title))
    if title and not 10 <= len(title) <= 70:
        out.append(check("metadata.title_length", "on_page", REVIEW, "Title length is unusual", f"The title is {len(title)} characters. Search results usually show about 50 to 60.", url=url, priority="P3", evidence={"title": title, "length": len(title)}))
    elif title:
        out.append(check("metadata.title_length", "on_page", PASS, "Title length is in the usual display range", url=url, evidence={"length": len(title)}))
    description = (meta_values(parser, "description") or [""])[0]
    if description and not 50 <= len(description) <= 170:
        out.append(check("metadata.description_length", "on_page", REVIEW, "Meta description length is unusual", f"The description is {len(description)} characters. Search results usually show about 150 to 160.", url=url, priority="P3", evidence={"length": len(description)}))
    elif description:
        out.append(check("metadata.description_length", "on_page", PASS, "Meta description length is in the usual display range", url=url, evidence={"length": len(description)}))

    out += image_checks(extra.images, url)

    # Trust pages, judged once on the home page.
    if is_home:
        found = sorted({match.group(1).lower() for row in parser.links for match in [TRUST_RE.search(row["text"] + " " + row["href"])] if match})
        need = [name for name in ("about", "contact", "privacy") if name not in found]
        if need:
            out.append(check("eeat.trust_links", "content", FAIL, "Home page does not link to trust pages", "No link to " + ", ".join(need) + " was found. Readers and raters look for who runs the site and how to reach them.", url=url, priority="P3", evidence={"found": found, "missing": need}, fix=["link to real About, Contact and Privacy pages from the home page"]))
        else:
            out.append(check("eeat.trust_links", "content", PASS, "Home page links to About, Contact and Privacy", url=url))
    words = len(norm(" ".join(parser.visible)).split())
    if words < 150:
        out.append(check("content.thin", "content", REVIEW, "Page has little visible text", f"{words} visible words in the initial HTML. Fine for a contact page; thin for a page meant to answer a question.", url=url, priority="P3", evidence={"visible_words": words}))
    else:
        out.append(check("content.thin", "content", PASS, "Page has a body of visible text", url=url, evidence={"visible_words": words}))
    return out


def image_checks(images: list[dict[str, Any]], url: str) -> list[dict[str, Any]]:
    """Markup checks only. File weight needs a fetch per image and is not measured."""
    real = [image for image in images if image["src"] and not image["src"].startswith("data:")]
    if not real:
        return []
    out: list[dict[str, Any]] = []
    unsized = [image["src"] for image in real if not image["sized"]]
    if unsized:
        out.append(check("images.dimensions", "images", FAIL, "Images have no width and height", f"{len(unsized)} of {len(real)} images reserve no space, so the page shifts as they load (CLS).", url=url, priority="P3", evidence={"count": len(unsized), "examples": unsized[:5]}, fix=["add width and height attributes that match the image's aspect ratio"]))
    else:
        out.append(check("images.dimensions", "images", PASS, "Every image declares width and height", url=url, evidence={"count": len(real)}))
    weak = [{"src": image["src"], "alt": image["alt"]} for image in real if image["alt"] and (GENERIC_ALT_RE.match(image["alt"]) or len(image["alt"]) > 150)]
    if weak:
        out.append(check("images.alt_quality", "images", FAIL, "Alt text is a filename, a generic word or very long", f"{len(weak)} image(s) have alt text that does not describe the image.", url=url, priority="P3", evidence={"examples": weak[:5]}, fix=["describe what the image shows in a short phrase, or use alt=\"\" for decoration"]))
    else:
        out.append(check("images.alt_quality", "images", PASS, "Alt text is descriptive where present", url=url))
    below = real[1:]
    if len(below) >= 3 and not any(image["lazy"] for image in below):
        out.append(check("images.lazy_loading", "images", REVIEW, "No image uses loading=lazy", f"{len(below)} images after the first load eagerly. Lazy loading the ones below the fold saves bandwidth.", url=url, priority="P3", evidence={"count": len(below)}))
    legacy = [image["src"] for image in real if LEGACY_FORMAT_RE.search(image["src"]) and not image["responsive"]]
    if legacy:
        out.append(check("images.format", "images", REVIEW, "Images are JPEG, PNG or GIF with no srcset", f"{len(legacy)} image(s) could be offered as WebP or AVIF with a fallback. File weight was not measured.", url=url, priority="P3", evidence={"count": len(legacy), "examples": legacy[:5]}))
    return out
