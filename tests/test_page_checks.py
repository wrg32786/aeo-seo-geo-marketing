from __future__ import annotations

import unittest

import _support
from od_page_checks import page_checks, related

URL = "https://new.example/"
FILLER = "<p>" + "word " * 160 + "</p>"


def html(head: str = "", body: str = "") -> str:
    return f'<html lang="en"><head><title>A page title of normal length</title>{head}</head><body><h1>T</h1>{body}{FILLER}</body></html>'


OG = '<meta property="og:title" content="t"><meta property="og:description" content="d"><meta property="og:image" content="{image}"><meta property="og:url" content="{url}">'


class PageCheckTests(unittest.TestCase):
    def test_related_hosts(self) -> None:
        self.assertTrue(related("https://www.new.example/a", "https://new.example/"))
        self.assertTrue(related("https://cdn.new.example/a.png", "https://new.example/"))
        self.assertFalse(related("https://notnew.example/", "https://new.example/"))

    def test_og_url_and_image_on_old_host_fail(self) -> None:
        head = OG.format(image="https://old.example/card.png", url="https://old.example/")
        rows = _support.by_id(page_checks(html(head), URL, old_hosts=["old.example"]))
        self.assertEqual((rows["social.og_url_host"]["status"], rows["social.og_url_host"]["priority"]), ("fail", "P0"))
        self.assertEqual((rows["social.og_image_host"]["status"], rows["social.og_image_host"]["priority"]), ("fail", "P1"))
        self.assertEqual(rows["social.og_tags"]["status"], "pass")

    def test_og_image_on_unknown_cdn_is_review_and_relative_fails(self) -> None:
        rows = _support.by_id(page_checks(html(OG.format(image="https://images.cdn.test/card.png", url=URL)), URL))
        self.assertEqual(rows["social.og_image_host"]["status"], "review")
        self.assertEqual(rows["social.og_url_host"]["status"], "pass")
        rows = _support.by_id(page_checks(html(OG.format(image="/card.png", url=URL)), URL))
        self.assertEqual(rows["social.og_image_host"]["status"], "fail")
        rows = _support.by_id(page_checks(html(), URL))
        self.assertEqual(rows["social.og_tags"]["status"], "fail")
        self.assertEqual(rows["social.og_url_host"]["status"], "unknown")

    def test_cta_to_old_host_fails_and_to_provider_is_review(self) -> None:
        body = '<a href="https://old.example/subscribe">Subscribe now</a><a href="/about">About</a>'
        rows = _support.by_id(page_checks(html(body=body), URL, old_hosts=["old.example"]))
        self.assertEqual((rows["links.cta_cross_host"]["status"], rows["links.cta_cross_host"]["priority"]), ("fail", "P1"))
        self.assertEqual(rows["links.old_host"]["evidence"]["count"], 1)
        rows = _support.by_id(page_checks(html(body='<a href="https://pay.provider.test/x">Buy the course</a>'), URL))
        self.assertEqual(rows["links.cta_cross_host"]["status"], "review")
        self.assertNotIn("links.old_host", rows, "no old host given, so nothing to judge")
        rows = _support.by_id(page_checks(html(body='<a href="/join">Join</a>'), URL))
        self.assertEqual(rows["links.cta_cross_host"]["status"], "pass")

    def test_snippet_block_and_mixed_content(self) -> None:
        rows = _support.by_id(page_checks(html('<meta name="robots" content="index, max-snippet:0">', '<script src="http://new.example/a.js"></script>'), URL))
        self.assertEqual((rows["ai.snippet_blocked"]["status"], rows["ai.snippet_blocked"]["priority"]), ("fail", "P1"))
        self.assertEqual(rows["transport.mixed_content"]["status"], "fail")
        rows = _support.by_id(page_checks(html('<meta name="robots" content="max-snippet:-1, max-image-preview:large">'), URL))
        self.assertEqual(rows["ai.snippet_blocked"]["status"], "pass")

    def test_image_markup_checks(self) -> None:
        body = '<img src="a.jpg" alt="IMG_001.jpg"><img src="b.png" alt="A chart of weekly signups" width="10" height="10"><img src="c.png" alt=""><img src="d.png" alt="x y">'
        rows = _support.by_id(page_checks(html(body=body), URL))
        self.assertEqual(rows["images.dimensions"]["evidence"]["count"], 3)
        self.assertEqual(rows["images.alt_quality"]["evidence"]["examples"], [{"src": "a.jpg", "alt": "IMG_001.jpg"}])
        self.assertEqual(rows["images.lazy_loading"]["status"], "review")
        self.assertEqual(rows["images.format"]["status"], "review")
        rows = _support.by_id(page_checks(html(), URL))
        self.assertFalse([key for key in rows if key.startswith("images.")], "no images, no image checks")

    def test_home_trust_links_and_thin_page(self) -> None:
        body = '<a href="/about">About us</a><a href="/contact">Contact</a>'
        rows = _support.by_id(page_checks(html(body=body), URL, is_home=True))
        self.assertEqual(rows["eeat.trust_links"]["evidence"]["missing"], ["privacy"])
        self.assertEqual(rows["content.thin"]["status"], "pass")
        rows = _support.by_id(page_checks("<html><head><title>Short</title></head><body><p>Hi</p></body></html>", URL))
        self.assertNotIn("eeat.trust_links", rows)
        self.assertEqual(rows["content.thin"]["status"], "review")
        self.assertEqual(rows["metadata.title_length"]["status"], "review")


if __name__ == "__main__":
    unittest.main()
