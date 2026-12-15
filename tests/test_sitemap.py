from __future__ import annotations

import unittest

import _support
from od_sitemap import collect_sitemaps, parse_sitemap_file, sitemap_checks


def urlset(*locs: str, lastmod: str | None = "2026-03-01") -> str:
    rows = "".join(f"<url><loc>{loc}</loc>" + (f"<lastmod>{lastmod}</lastmod>" if lastmod else "") + "</url>" for loc in locs)
    return f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'


def one(text: str, **extra) -> list[dict]:
    return [{"url": "https://new.example/sitemap.xml", "status": 200, "text": text, "content_type": "application/xml", **extra}]


class SitemapTests(unittest.TestCase):
    def test_clean_sitemap_passes_every_check(self) -> None:
        checks, info = sitemap_checks(one(urlset("https://new.example/", "https://www.new.example/about")), "https://new.example/")
        self.assertFalse([row for row in checks if row["status"] == "fail"], checks)
        self.assertEqual(info["urls"], ["https://new.example/", "https://www.new.example/about"])

    def test_cross_host_http_duplicates_and_bad_lastmod(self) -> None:
        text = urlset("https://new.example/", "https://new.example/", "https://old.example/a", "http://new.example/b", lastmod="03/01/2026")
        rows = _support.by_id(sitemap_checks(one(text), "https://new.example/", old_hosts=["old.example"])[0])
        self.assertEqual((rows["sitemap.cross_host"]["status"], rows["sitemap.cross_host"]["priority"]), ("fail", "P0"))
        self.assertEqual(rows["sitemap.cross_host"]["category"], "hosts")
        self.assertEqual(rows["sitemap.https"]["status"], "fail")
        self.assertEqual(rows["sitemap.duplicates"]["status"], "fail")
        self.assertEqual(rows["sitemap.lastmod"]["status"], "fail")

    def test_identical_lastmod_and_missing_lastmod(self) -> None:
        locs = [f"https://new.example/{n}" for n in range(6)]
        rows = _support.by_id(sitemap_checks(one(urlset(*locs)), "https://new.example/")[0])
        self.assertEqual(rows["sitemap.lastmod"]["status"], "fail")
        rows = _support.by_id(sitemap_checks(one(urlset(*locs, lastmod=None)), "https://new.example/")[0])
        self.assertEqual(rows["sitemap.lastmod"]["status"], "unknown")

    def test_html_invalid_entity_and_wrong_root_are_rejected(self) -> None:
        self.assertEqual(parse_sitemap_file("<!doctype html><html></html>")["kind"], "html")
        self.assertEqual(parse_sitemap_file("<urlset><url>", content_type="application/xml")["kind"], "invalid")
        self.assertEqual(parse_sitemap_file("<rss></rss>")["kind"], "invalid")
        bomb = '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]><urlset><url><loc>&lol;</loc></url></urlset>'
        self.assertIn("refused", parse_sitemap_file(bomb)["error"])
        rows = _support.by_id(sitemap_checks(one("<!doctype html><html></html>"), "https://new.example/")[0])
        self.assertEqual((rows["sitemap.well_formed"]["status"], rows["sitemap.well_formed"]["priority"]), ("fail", "P1"))

    def test_missing_and_unreachable_sitemaps(self) -> None:
        checks, info = sitemap_checks([], "https://new.example/")
        self.assertEqual((checks[0]["id"], checks[0]["status"]), ("sitemap.present", "fail"))
        self.assertEqual(info["urls"], [])
        checks, _info = sitemap_checks([{"url": "https://new.example/sitemap.xml", "status": 500, "text": None}], "https://new.example/")
        self.assertEqual((checks[0]["id"], checks[0]["status"]), ("sitemap.reachable", "fail"))

    def test_size_limit_uses_reported_bytes(self) -> None:
        rows = _support.by_id(sitemap_checks(one(urlset("https://new.example/"), bytes=60 * 1024 * 1024), "https://new.example/")[0])
        self.assertEqual(rows["sitemap.size_limits"]["status"], "fail")

    def test_index_children_are_fetched_one_level_deep(self) -> None:
        index = '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>https://new.example/a.xml</loc></sitemap><sitemap><loc>https://new.example/gone.xml</loc></sitemap></sitemapindex>'
        nested = '<sitemapindex><sitemap><loc>https://new.example/deeper.xml</loc></sitemap></sitemapindex>'
        source = _support.FakeSource({
            "https://new.example/sitemap.xml": _support.page("https://new.example/sitemap.xml", index, headers={"content-type": "application/xml"}),
            "https://new.example/a.xml": _support.page("https://new.example/a.xml", nested, headers={"content-type": "application/xml"}),
        })
        files = collect_sitemaps(source, ["https://new.example/sitemap.xml"])
        self.assertEqual([item["url"] for item in files], ["https://new.example/sitemap.xml", "https://new.example/a.xml", "https://new.example/gone.xml"])
        self.assertIsNone(files[2]["status"], "a failed child is recorded, not raised")
        self.assertNotIn("https://new.example/deeper.xml", source.requested)

    def test_unfetched_and_gzip_sitemaps_are_unknown_not_failed(self) -> None:
        checks, _info = sitemap_checks([{"url": "https://new.example/sitemap.xml", "status": None, "text": None, "error": "timed out"}], "https://new.example/")
        self.assertEqual([(row["id"], row["status"]) for row in checks], [("sitemap.reachable", "unknown")])
        for item in ({"url": "https://new.example/sitemap.xml.gz", "status": 200, "text": "junk"}, {"url": "https://new.example/s.xml", "status": 200, "text": "\x1f\ufffd\x08junk"}):
            checks, _info = sitemap_checks([item], "https://new.example/")
            self.assertEqual([(row["id"], row["status"]) for row in checks], [("sitemap.well_formed", "unknown")])

    def test_late_doctype_and_malformed_locations_do_not_slip_through_or_crash(self) -> None:
        padded = " " * 5000 + '<!DOCTYPE x [<!ENTITY e "https://new.example/x">]><urlset><url><loc>&e;</loc></url></urlset>'
        self.assertIn("refused", parse_sitemap_file(padded)["error"])
        rows = _support.by_id(sitemap_checks(one(urlset("https://[x/", "https://new.example/ok")), "https://new.example/")[0])
        self.assertEqual(rows["sitemap.loc_valid"]["evidence"]["examples"], ["https://[x/"])


if __name__ == "__main__":
    unittest.main()
