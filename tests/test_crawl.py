from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import _support
from _support import by_id
import od
from od_crawl import add_performance, page_titles, run_site_audit
from od_fetch import AuditError
from od_psi import psi_checks
from od_report import render_markdown
from od_report_html import render_html
from od_source import LocalSource

SITE = _support.ROOT / "examples" / "sample-multipage" / "site"
EXPECTED = _support.ROOT / "examples" / "sample-multipage" / "expected"
BASE = "https://new.example/"


def local_audit(**kwargs) -> dict:
    return run_site_audit(LocalSource(SITE, BASE), BASE, old_hosts=["old.example"], **kwargs)


def fake_site(extra: dict | None = None, robots: str = "User-agent: *\nAllow: /\nSitemap: https://site.test/sitemap.xml\n") -> _support.FakeSource:
    body = "<p>" + "word " * 200 + "</p>"
    home = f'<html lang="en"><head><title>Home page of the test site</title><link rel="canonical" href="https://site.test/"></head><body><h1>Home</h1><a href="/a">A</a><a href="/private/x">P</a><a href="https://other.test/">O</a><a href="/file.pdf">F</a>{body}</body></html>'
    inner = f'<html lang="en"><head><title>Page A of the test site</title><link rel="canonical" href="https://site.test/a"></head><body><h1>A</h1>{body}</body></html>'
    index = '<sitemapindex><sitemap><loc>https://site.test/pages.xml</loc></sitemap></sitemapindex>'
    pages = '<urlset><url><loc>https://site.test/</loc></url><url><loc>https://site.test/a</loc></url></urlset>'
    xml = {"content-type": "application/xml"}
    headers = {"content-type": "text/html", "strict-transport-security": "max-age=31536000"}
    data = {
        "https://site.test/": _support.page("https://site.test/", home, headers=headers),
        "https://site.test/a": _support.page("https://site.test/a", inner),
        "https://site.test/robots.txt": _support.page("https://site.test/robots.txt", robots, headers={"content-type": "text/plain"}),
        "https://site.test/sitemap.xml": _support.page("https://site.test/sitemap.xml", index, headers=xml),
        "https://site.test/pages.xml": _support.page("https://site.test/pages.xml", pages, headers=xml),
        "https://site.test/llms.txt": _support.page("https://site.test/llms.txt", status=404),
        "http://site.test/": _support.page("http://site.test/", final="https://site.test/", redirects=[{"from": "http://site.test/", "to": "https://site.test/", "status": 301}]),
    }
    data.update(extra or {})
    return _support.FakeSource(data)


def moved(url: str, to: str) -> tuple[str, object]:
    return url, _support.page(url, final=to, redirects=[{"from": url, "to": to, "status": 301}])


class ReviewFindingTests(unittest.TestCase):
    def old_host_rows(self, extra: dict) -> dict[str, str]:
        result = run_site_audit(fake_site(extra), "https://site.test/", old_hosts=["old.test"])
        return {row["url"]: (row["status"], row["priority"]) for row in result["checks"] if row["id"] == "hosts.old_host"}

    def test_old_host_deep_page_that_still_serves_200_is_p0(self) -> None:
        got = self.old_host_rows(dict([moved("https://old.test/", "https://site.test/"), ("https://old.test/a", _support.page("https://old.test/a", "<html>old copy</html>"))]))
        self.assertEqual(got["https://old.test/"], ("pass", None))
        self.assertEqual(got["https://old.test/a"], ("fail", "P0"), "only the old home page redirects")

    def test_old_host_that_sends_every_path_to_the_home_page_fails(self) -> None:
        got = self.old_host_rows(dict([moved("https://old.test/", "https://site.test/"), moved("https://old.test/a", "https://site.test/")]))
        self.assertEqual(got["https://old.test/a"], ("fail", "P1"))

    def test_old_www_host_is_fetched(self) -> None:
        got = self.old_host_rows({"https://www.old.test/": _support.page("https://www.old.test/", "<html>old copy</html>")})
        self.assertEqual(got["https://www.old.test/"], ("fail", "P0"))

    def test_blocked_start_page_reports_the_status_and_nothing_about_the_block_page(self) -> None:
        block = _support.page("https://site.test/", "<html><body><img src='x.png'><p>Access denied</p></body></html>", status=403)
        result = run_site_audit(fake_site({"https://site.test/": block}), "https://site.test/", check_hosts=False)
        home = [row for row in result["checks"] if row["url"] == "https://site.test/" and not row["id"].startswith(("sitemap.", "robots."))]
        self.assertEqual([row["id"] for row in home if row["status"] == "fail"], ["http.error_status"])
        self.assertFalse([row["id"] for row in home if row["status"] == "pass"], "an error body earns no passes")
        self.assertEqual(by_id(home)["images.alt_missing"]["status"], "unknown")
        self.assertIsNone(result["pages"][0]["title"])
        self.assertEqual(result["action_plan"][0]["check_id"], "http.error_status")

    def test_nothing_to_judge_is_unknown_not_a_pass(self) -> None:
        result = run_site_audit(fake_site(), "https://site.test/", check_hosts=False)
        home = by_id([row for row in result["checks"] if row["url"] == "https://site.test/"])
        for code in ("images.alt_missing", "schema.invalid_jsonld", "schema.visible_mismatch"):
            self.assertEqual(home[code]["status"], "unknown", code)  # the page has no images and no JSON-LD
        self.assertEqual(home["links.empty_anchor"]["status"], "pass", "the page has links, so this was measured")
        self.assertNotIn("claims.provenance_gap", home, "no claim on the page is not a sourced claim")
        self.assertNotIn("offer.material_fact_gap", home)


class SiteAuditTests(unittest.TestCase):
    def test_fixture_matches_committed_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            code = od.main(["site", str(SITE), "--base-url", BASE, "--old-host", "old.example", "--output", folder])
            self.assertEqual(code, 0)
            for name in ("site-audit.json", "report.md", "report.html"):
                self.assertEqual(Path(folder, name).read_text(encoding="utf-8"), (EXPECTED / name).read_text(encoding="utf-8"), name)

    def test_half_finished_domain_move_is_the_first_fix(self) -> None:
        result = local_audit()
        plan = result["action_plan"]
        self.assertEqual((plan[0]["priority"], plan[0]["category"]), ("P0", "hosts"))
        ids = {item["check_id"] for item in plan}
        for expected in ("schema.url_host", "sitemap.cross_host", "social.og_url_host", "social.og_image_host", "links.old_host", "llms.old_host_links", "links.broken_internal", "metadata.title_duplicate", "schema.dates", "robots.ai_search.perplexitybot"):
            self.assertIn(expected, ids)
        self.assertNotIn("http.error_status", ids, "a dead link is one finding, not ten")
        self.assertFalse([row for row in result["checks"] if "gptbot" in row["id"]], "a blocked training crawler is not a failure")
        self.assertIsNone(result["opaque_score"])
        self.assertEqual(result["crawl"]["pages_audited"], 5)
        self.assertTrue(result["llms"]["present"])

    def test_every_score_point_traces_to_a_named_check(self) -> None:
        result = local_audit()
        for row in result["scorecard"]["categories"]:
            mine = [check for check in result["checks"] if check["category"] == row["id"]]
            self.assertEqual(row["passed"], sum(check["status"] == "pass" for check in mine))
            self.assertEqual(row["failed"], sum(check["status"] == "fail" for check in mine))
            self.assertEqual(row["pass_rate"]["denominator"], row["passed"] + row["failed"])
        self.assertIn("performance", result["scorecard"]["weighted_pass_rate"]["categories_not_measured"])
        unknown = {row["id"] for row in result["checks"] if row["status"] == "unknown"}
        self.assertTrue({"hosts.http_to_https", "headers.hsts"} <= unknown, "a local folder cannot measure redirects or headers")

    def test_page_limit_is_reported_as_truncation(self) -> None:
        result = local_audit(max_pages=2)
        self.assertEqual(result["crawl"]["pages_audited"], 2)
        self.assertTrue(result["crawl"]["truncated"])
        self.assertTrue(any("Page limit reached" in item for item in result["limitations"]))

    def test_local_source_cannot_read_outside_its_folder(self) -> None:
        source = LocalSource(SITE, BASE)
        for url in (BASE + "../../../README.md", BASE + "%2e%2e/%2e%2e/%2e%2e/README.md", BASE + "..%2f..%2fexpected/report.md", "https://other.example/index.html"):
            with self.subTest(url=url):
                self.assertEqual(source.fetch(url).status, 404)
        self.assertEqual(source.fetch(BASE + "about").status, 200)
        self.assertEqual(source.fetch(BASE + "robots.txt").headers["content-type"], "text/plain; charset=utf-8")
        with self.assertRaises(AuditError):
            LocalSource(SITE, "file:///x")

    def test_remote_crawl_obeys_robots_stays_on_host_and_reads_sitemap_index(self) -> None:
        source = fake_site(robots="User-agent: *\nDisallow: /private\nSitemap: https://site.test/sitemap.xml\n")
        result = run_site_audit(source, "https://site.test/")
        self.assertEqual([page["url"] for page in result["pages"]], ["https://site.test/", "https://site.test/a"])
        self.assertEqual(result["crawl"]["skipped_by_robots"], ["https://site.test/private/x"])
        for never in ("https://site.test/private/x", "https://other.test/", "https://site.test/file.pdf"):
            self.assertNotIn(never, source.requested)
        self.assertFalse([row for row in result["checks"] if row["id"] == "sitemap.target_missing" and row["status"] == "fail"], "URLs from index children count as listed")
        rows = {(row["id"], row["url"]): row for row in result["checks"]}
        self.assertEqual(rows[("hosts.http_to_https", "http://site.test/")]["status"], "pass")
        self.assertEqual(rows[("hosts.www_apex", "https://www.site.test/")]["status"], "unknown")
        self.assertEqual(rows[("headers.hsts", "https://site.test/")]["status"], "pass")
        self.assertFalse(result["llms"]["present"])
        self.assertFalse([row for row in result["checks"] if row["id"].startswith("llms.")], "a missing llms.txt is never a failure")

    def test_page_level_robots_block_is_kept_only_when_it_differs_from_root(self) -> None:
        robots = "User-agent: *\nAllow: /\n\nUser-agent: OAI-SearchBot\nDisallow: /a\n\nSitemap: https://site.test/sitemap.xml\n"
        result = run_site_audit(fake_site(robots=robots), "https://site.test/")
        blocked = [row["url"] for row in result["checks"] if row["id"] == "robots.ai_search_blocked"]
        self.assertEqual(blocked, ["https://site.test/a"])

    def test_first_fetch_failure_is_an_error_and_no_sitemap_is_one_finding(self) -> None:
        with self.assertRaises(AuditError):
            run_site_audit(_support.FakeSource({}), "https://down.test/")
        source = fake_site(robots="User-agent: *\nAllow: /\n", extra={"https://site.test/sitemap.xml": _support.page("https://site.test/sitemap.xml", status=404)})
        result = run_site_audit(source, "https://site.test/")
        sitemap_rows = [row for row in result["checks"] if row["id"].startswith("sitemap.")]
        self.assertEqual([(row["id"], row["status"]) for row in sitemap_rows if row["status"] == "fail"], [("sitemap.present", "fail")])
        self.assertEqual([(page["url"], page["status"]) for page in result["pages"]], [("https://site.test/", 200), ("https://site.test/a", 200), ("https://site.test/private/x", None)], "falls back to following links; a failed fetch stays unknown")
        self.assertEqual([row["status"] for row in result["checks"] if row["url"] == "https://site.test/private/x"], ["unknown"])

    def test_reports_escape_page_content_and_load_nothing_external(self) -> None:
        evil = '<html lang="en"><head><title>&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;&lt;img src=x onerror=alert(2)&gt;</title></head><body><h1>x</h1></body></html>'
        source = fake_site(extra={"https://site.test/": _support.page("https://site.test/", evil)})
        result = run_site_audit(source, "https://site.test/")
        html_report = render_html(result)
        self.assertNotIn("<script", html_report)
        self.assertNotIn("<img", html_report)
        self.assertIn("&lt;script&gt;alert(1)", html_report)
        for needle in (' src="', "<link", "@import", "url("):
            self.assertNotIn(needle, html_report)
        self.assertIn("Fix this first", html_report)
        markdown = render_markdown(result)
        self.assertIn("## Fix this first", markdown)
        self.assertNotIn("—", markdown + html_report)

    def test_links_with_spaces_and_accents_are_encoded_and_a_cross_host_start_is_followed(self) -> None:
        from od_crawl import _clean

        self.assertEqual(_clean("https://Site.test/my page/caf\u00e9?q=a b#frag"), "https://site.test/my%20page/caf%C3%A9?q=a%20b")
        self.assertEqual(_clean("https://site.test/a%20b"), "https://site.test/a%20b")
        moved = _support.page("https://old.test/", final="https://site.test/", redirects=[{"from": "https://old.test/", "to": "https://site.test/", "status": 301}], text=fake_site().pages["https://site.test/"].text)
        result = run_site_audit(fake_site(extra={"https://old.test/": moved}), "https://old.test/")
        self.assertEqual(result["target"]["start_url"], "https://site.test/")
        self.assertTrue(any("redirects to another host" in item for item in result["limitations"]))

    def test_redirects_off_site_aliases_and_malformed_links(self) -> None:
        body = "<p>" + "word " * 200 + "</p>"
        home = f'<html lang="en"><head><title>Home page of the test site</title></head><body><h1>H</h1><a href="/go/partner">P</a><a href="/about">A</a><a href="/about/">A2</a><a href="http://[oops">bad</a><a href="/?replytocom=5">r</a>{body}</body></html>'
        about = f'<html lang="en"><head><title>About the test site and team</title></head><body><h1>A</h1>{body}</body></html>'
        partner = '<html><head><title>Partner</title></head><body><a href="/pricing">x</a></body></html>'
        hop = lambda src, dst, status: [{"from": src, "to": dst, "status": status}]
        source = fake_site(robots="User-agent: *\nDisallow: /*?\n", extra={
            "https://site.test/": _support.page("https://site.test/", home),
            "https://site.test/go/partner": _support.page("https://site.test/go/partner", partner, final="https://partner.test/landing", redirects=hop("https://site.test/go/partner", "https://partner.test/landing", 302)),
            "https://site.test/about": _support.page("https://site.test/about", about, final="https://site.test/about/", redirects=hop("https://site.test/about", "https://site.test/about/", 301)),
            "https://site.test/about/": _support.page("https://site.test/about/", about),
            "https://site.test/sitemap.xml": _support.page("https://site.test/sitemap.xml", status=404),
        })
        result = run_site_audit(source, "https://site.test/")
        self.assertFalse([url for url in source.requested if "partner.test" in url], "the crawl never follows a redirect off the start host")
        self.assertFalse([row for row in result["checks"] if "partner.test" in (row["url"] or "")])
        statuses = {page["url"]: page["status"] for page in result["pages"]}
        self.assertEqual((statuses["https://site.test/go/partner"], statuses["https://site.test/about"], statuses["https://site.test/about/"]), (302, 301, 200))
        self.assertFalse([row for row in result["checks"] if row["id"] == "metadata.title_duplicate" and row["status"] == "fail"], "an alias and its target are one page")
        self.assertEqual(result["crawl"]["skipped_by_robots"], ["https://site.test/?replytocom=5"], "robots rules see the query string")

    def test_sitemap_membership_fetch_failures_and_catch_all_llms(self) -> None:
        pages_xml = "<urlset><url><loc>https://Site.test</loc></url><url><loc>https://site.test/a</loc></url></urlset>"
        source = fake_site(extra={"https://site.test/pages.xml": _support.page("https://site.test/pages.xml", pages_xml, headers={"content-type": "application/xml"}),
                                  "https://site.test/llms.txt": _support.page("https://site.test/llms.txt", "<!doctype html><html><body>app shell</body></html>")})
        result = run_site_audit(source, "https://site.test/")
        self.assertTrue(all(page["in_sitemap"] for page in result["pages"] if page["status"] == 200 and "private" not in page["url"]), "host case and a missing slash still match")
        self.assertFalse(result["llms"]["present"])
        self.assertFalse([row for row in result["checks"] if row["id"].startswith("llms.")], "a catch-all page at /llms.txt is a missing file, and that never fails")
        source = fake_site(robots="User-agent: *\nAllow: /\n")
        del source.pages["https://site.test/sitemap.xml"]  # the fetch itself fails
        rows = [(row["id"], row["status"]) for row in run_site_audit(source, "https://site.test/")["checks"] if row["id"].startswith("sitemap.") and row["url"].endswith("sitemap.xml")]
        self.assertEqual(rows, [("sitemap.reachable", "unknown")], "a sitemap that could not be fetched is unknown, not missing")

    def test_markdown_report_neutralizes_page_text(self) -> None:
        evil = '<html lang="en"><head><title>T</title><meta property="og:url" content="https://evil.test/&#10;&#10;# INJECTED&#10;[click](javascript:alert(1))"></head><body><h1>x</h1></body></html>'
        result = run_site_audit(fake_site(extra={"https://site.test/": _support.page("https://site.test/", evil)}), "https://site.test/")
        markdown = render_markdown(result)
        self.assertIn("INJECTED", markdown)
        self.assertNotIn("\n# INJECTED", markdown)
        self.assertNotIn("[click](javascript", markdown)

    def test_performance_step_updates_scorecard_and_llms_page_list(self) -> None:
        result = local_audit()
        payload = {"loadingExperience": {"metrics": {"LARGEST_CONTENTFUL_PAINT_MS": {"percentile": 5000}}}}
        add_performance(result, *psi_checks(payload, BASE))
        rows = {row["id"]: row for row in result["scorecard"]["categories"]}
        self.assertEqual(rows["performance"]["pass_rate"], {"rate": 0.0, "numerator": 0, "denominator": 1})
        self.assertEqual(rows["performance"]["unknown"], 2)
        self.assertIn("cwv.lcp", {item["check_id"] for item in result["action_plan"]})
        self.assertIn("## Performance", render_markdown(result))
        self.assertEqual(len(page_titles(result)), 4)
        json.dumps(result)


if __name__ == "__main__":
    unittest.main()
